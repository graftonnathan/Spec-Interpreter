"""
Spec Interpreter Models - Overhauled for Extract-First Architecture

New architecture:
1. Parse PDF with layout awareness (preserve tables)
2. Classify sections (YES/PARTIAL/NO) using profile
3. Extract structured facts (requirements, tables, definitions)
4. Normalize and index
5. Generate multi-view outputs from fact store
"""

from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, JSON, ForeignKey, Float, Boolean, Enum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import enum
import os

Base = declarative_base()

# ============== Enums ==============

class RelevanceDecision(str, enum.Enum):
    YES = "yes"
    PARTIAL = "partial"
    NO = "no"

class ProfileType(str, enum.Enum):
    SCOPE = "scope"
    OBLIGATIONS = "obligations"
    SCHEDULING = "scheduling"
    SAFETY = "safety"
    COMMERCIAL = "commercial"
    INTERFACES = "interfaces"
    SUBMITTALS = "submittals"
    TESTING = "testing"
    RISK = "risk"
    CUSTOM = "custom"

class JobStatus(str, enum.Enum):
    QUEUED = "queued"
    CLASSIFYING = "classifying"
    EXTRACTING = "extracting"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class ResponsibilityType(str, enum.Enum):
    INCLUDE = "include"      # Controls contractor responsibility
    SHARED = "shared"        # Joint/shared responsibility
    EXTERNAL = "external"    # Other trades (but may impact controls)
    UNKNOWN = "unknown"

# ============== Core Document Models ==============

class PDFDocument(Base):
    __tablename__ = "pdf_documents"
    
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    original_path = Column(String, nullable=False)
    upload_date = Column(DateTime, default=datetime.utcnow)
    total_pages = Column(Integer)
    metadata_json = Column(JSON, default=dict)
    # processing_status added in v2 - commented out for backward compatibility during migration
    # processing_status = Column(String, default="uploaded")
    
    # Relationships
    sections = relationship("DocumentSection", back_populates="document", cascade="all, delete-orphan")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    images = relationship("ExtractedImage", back_populates="document", cascade="all, delete-orphan")
    tables = relationship("ExtractedTable", back_populates="document", cascade="all, delete-orphan")
    facts = relationship("FactRecord", back_populates="document", cascade="all, delete-orphan")
    profile_runs = relationship("ProfileRun", back_populates="document", cascade="all, delete-orphan")

class DocumentSection(Base):
    """Hierarchical sections (H1/H2/H3) with classification results"""
    __tablename__ = "document_sections"
    
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    
    # Hierarchy
    parent_id = Column(Integer, ForeignKey("document_sections.id"), nullable=True)
    level = Column(Integer)  # 1=H1, 2=H2, 3=H3
    section_number = Column(String)  # e.g., "3.2.1"
    title = Column(String)
    
    # Location
    page_start = Column(Integer)
    page_end = Column(Integer)
    
    # Content
    text_content = Column(Text)
    has_tables = Column(Boolean, default=False)
    has_figures = Column(Boolean, default=False)
    
    # Classification results (per profile)
    classification_results = Column(JSON, default=dict)  # {profile_id: {"decision": "yes", "score": 0.85, "reason": "..."}}
    
    document = relationship("PDFDocument", back_populates="sections")
    parent = relationship("DocumentSection", remote_side=[id], backref="children")

class DocumentChunk(Base):
    """Document chunk model - Phase 1: All chunks created, Phase 2: All processed, Phase 3: Summary generated"""
    __tablename__ = "document_chunks"
    
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    section_id = Column(Integer, ForeignKey("document_sections.id"), nullable=True)
    
    section_title = Column(String)
    title = Column(String)
    content = Column(Text)
    page_start = Column(Integer)
    page_end = Column(Integer)
    chunk_index = Column(Integer)
    
    # Phase 1: Document Processing (Upload) - status is "ready" or "chunked"
    # Phase 2: Extraction - status becomes "processed" after extraction completes
    status = Column(String, default="ready")  # ready, processed
    
    # Phase 2: Extraction results - ALL chunks get processed, extraction stored here
    extraction = Column(Text)  # Extracted matching sentences from this chunk
    extraction_completed_at = Column(DateTime)  # When extraction completed for this chunk
    extraction_profile_id = Column(Integer, ForeignKey("processing_profiles.id"), nullable=True)
    
    # Legacy fields (kept for backward compatibility during migration)
    summary = Column(Text)
    summary_generated_at = Column(DateTime)
    summary_profile_id = Column(Integer, ForeignKey("processing_profiles.id"), nullable=True)
    is_skipped = Column(Integer, default=0)  # DEPRECATED - no longer used
    skip_reason = Column(String, default="")  # DEPRECATED - no longer used
    
    document = relationship("PDFDocument", back_populates="chunks")

class ExtractedImage(Base):
    """Images with OCR and descriptions"""
    __tablename__ = "extracted_images"
    
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    section_id = Column(Integer, ForeignKey("document_sections.id"), nullable=True)
    
    page_number = Column(Integer)
    image_path = Column(String)
    ocr_text = Column(Text)
    description = Column(Text)
    extracted_at = Column(DateTime, default=datetime.utcnow)
    
    document = relationship("PDFDocument", back_populates="images")

class ExtractedTable(Base):
    """Tables extracted as structured data"""
    __tablename__ = "extracted_tables"
    
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    section_id = Column(Integer, ForeignKey("document_sections.id"), nullable=True)
    
    page_number = Column(Integer)
    table_index = Column(Integer)  # Order on page
    
    # Structured data
    headers = Column(JSON)  # List of column headers
    rows = Column(JSON)     # List of row dictionaries
    
    # Metadata
    caption = Column(String)
    table_type = Column(String)  # compliance_matrix, parameter_table, wiring_table, etc.
    
    document = relationship("PDFDocument", back_populates="tables")

# ============== Fact Extraction Models ==============

class FactRecord(Base):
    """Core fact store - extracted requirements, definitions, etc."""
    __tablename__ = "fact_records"
    
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    section_id = Column(Integer, ForeignKey("document_sections.id"), nullable=True)
    
    # Fact type
    fact_type = Column(String)  # requirement, definition, interface, constraint, test_criteria, material_spec
    
    # Core content
    statement = Column(Text)  # The extracted text/statement
    obligation_level = Column(String)  # shall, must, will, should, may
    
    # Categorization
    topic = Column(String)  # e.g., "grounding", "network", "power"
    discipline = Column(String)  # e.g., "electrical", "controls", "mechanical"
    
    # Responsibility
    responsibility = Column(String)  # include, shared, external
    responsible_party = Column(String)  # e.g., "Controls Contractor", "Electrical Contractor"
    
    # Technical details
    conditions = Column(Text)  # "when", "if", "unless" conditions
    exceptions = Column(Text)  # "except", "provided that"
    numbers_units = Column(JSON)  # [{"value": 120, "unit": "VAC", "context": "input voltage"}]
    references = Column(JSON)  # ["IEC 61131", "Section 7.3.2"]
    
    # Source tracking (citations)
    source_page = Column(Integer)
    section_path = Column(String)  # "Division 16 / Section 16050"
    quote_snippet = Column(Text)  # Verbatim excerpt
    
    # Confidence and verification
    confidence = Column(Float)  # 0.0-1.0
    extraction_method = Column(String)  # "obligation_pass", "number_pass", "table_extraction"
    
    # Relations to other facts
    related_fact_ids = Column(JSON, default=list)  # IDs of related facts
    
    created_at = Column(DateTime, default=datetime.utcnow)
    
    document = relationship("PDFDocument", back_populates="facts")

class DefinitionEntry(Base):
    """Term definitions extracted from specs"""
    __tablename__ = "definition_entries"
    
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    
    term = Column(String, index=True)
    definition = Column(Text)
    source_section = Column(String)
    source_page = Column(Integer)

class InterfacePoint(Base):
    """Cross-trade interface points"""
    __tablename__ = "interface_points"
    
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    
    interface_name = Column(String)  # e.g., "Power Feed to Control Panel A"
    provider = Column(String)  # Who provides this
    receiver = Column(String)  # Who receives this
    description = Column(Text)
    requirements = Column(JSON)  # Technical requirements
    source_page = Column(Integer)

# ============== Profile System (Overhauled) ==============

class ProcessingProfile(Base):
    """Enhanced profile with setpoints for classification and extraction"""
    __tablename__ = "processing_profiles"
    
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text, default="")
    profile_type = Column(String, default="custom")  # scope, obligations, scheduling, etc.
    is_default = Column(Boolean, default=False)
    is_built_in = Column(Boolean, default=False)  # System profiles vs user-created
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # ========== 1. CLASSIFICATION SETPOINTS ==========
    
    # Target disciplines
    include_disciplines = Column(JSON, default=list)  # ["Process Control", "Instrumentation"]
    exclude_disciplines = Column(JSON, default=list)  # ["Civil", "Structural"]
    
    # Responsibility weighting
    responsibility_weights = Column(JSON, default=dict)  # {"include": 1.0, "shared": 0.7, "external": 0.4}
    
    # Decision thresholds
    threshold_keep = Column(Float, default=0.65)
    threshold_partial = Column(Float, default=0.40)
    threshold_discard = Column(Float, default=0.25)
    
    # ========== 2. SIGNAL DETECTION SETPOINTS ==========
    
    # Obligation tokens with weights
    obligation_weights = Column(JSON, default=dict)  # {"shall": 1.0, "must": 1.0, "will": 0.8}
    
    # Scope language signals
    scope_signals = Column(JSON, default=dict)  # {"furnished by": 1.0, "by others": -0.8}
    
    # Numbers and units
    numbers_units_enabled = Column(Boolean, default=True)
    numbers_units_weight = Column(Float, default=0.5)
    
    # ========== 3. STRUCTURAL PRIORS ==========
    
    # Section title bias
    positive_section_patterns = Column(JSON, default=list)  # ["Control", "Instrumentation"]
    negative_section_patterns = Column(JSON, default=list)  # ["Concrete", "Masonry"]
    
    # ========== 4. EXTRACTION SETTINGS ==========
    
    # What to extract
    extract_requirements = Column(Boolean, default=True)
    extract_definitions = Column(Boolean, default=False)
    extract_interfaces = Column(Boolean, default=False)
    extract_tables = Column(Boolean, default=True)
    extract_figures = Column(Boolean, default=False)
    
    # Output configuration
    output_views = Column(JSON, default=list)  # ["checklist", "interfaces", "risks"]
    citation_required = Column(Boolean, default=True)
    
    # Custom prompt templates (optional overrides)
    classification_prompt = Column(Text, default="")
    extraction_prompt = Column(Text, default="")
    output_prompt = Column(Text, default="")
    
    # Temperature for this profile's LLM calls
    temperature = Column(Float, nullable=True)
    
    # ========== LEGACY FIELDS (Backward Compatibility) ==========
    # These fields are used by the v1 /process endpoint
    filter_chunks = Column(Integer, default=0)  # 0 = no filter, 1 = filter by omit_keywords
    filter_images = Column(Integer, default=0)  # 0 = no filter, 1 = filter by omit_keywords
    emphasize_keywords = Column(Text, default="")  # Comma-separated keywords to emphasize
    omit_keywords = Column(Text, default="")  # Comma-separated keywords to omit/filter
    context_clues = Column(Text, default="")  # Additional context for summarization
    prompt_template = Column(Text, default="")  # Custom prompt template for summarization
    
    # ========== RELATIONSHIPS ==========
    profile_runs = relationship("ProfileRun", back_populates="profile")

class ProfileRun(Base):
    """Record of running a profile against a document"""
    __tablename__ = "profile_runs"
    
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    profile_id = Column(Integer, ForeignKey("processing_profiles.id"))
    
    status = Column(String, default="queued")  # queued, running, completed, failed
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    
    # Statistics
    sections_classified = Column(Integer, default=0)
    sections_kept = Column(Integer, default=0)
    facts_extracted = Column(Integer, default=0)
    
    # Generated outputs
    outputs = relationship("ProfileOutput", back_populates="profile_run", cascade="all, delete-orphan")
    
    document = relationship("PDFDocument", back_populates="profile_runs")
    profile = relationship("ProcessingProfile", back_populates="profile_runs")

class ProfileOutput(Base):
    """Multi-view outputs generated by a profile run"""
    __tablename__ = "profile_outputs"
    
    id = Column(Integer, primary_key=True)
    profile_run_id = Column(Integer, ForeignKey("profile_runs.id"))
    
    output_type = Column(String)  # executive, checklist, interfaces, risks, limits, compliance
    title = Column(String)
    content = Column(Text)  # The generated output
    content_json = Column(JSON, nullable=True)  # Structured version if applicable
    
    # Metadata
    generated_at = Column(DateTime, default=datetime.utcnow)
    facts_used = Column(JSON, default=list)  # IDs of facts that contributed
    
    profile_run = relationship("ProfileRun", back_populates="outputs")

# ============== Legacy/Transitional Models ==============

class SummarizationJob(Base):
    """Legacy job tracking - preserved for backward compatibility"""
    __tablename__ = "summarization_jobs"
    
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"), nullable=False)
    profile_id = Column(Integer, ForeignKey("processing_profiles.id"), nullable=True)
    status = Column(String, default="queued")
    phase = Column(String, default="")  # extracting, summarizing, completed
    progress = Column(Integer, default=0)
    current_chunk = Column(Integer, default=0)
    total_chunks = Column(Integer, default=0)
    current_section = Column(String, default="")
    error_message = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

class DocumentSummary(Base):
    """Legacy document summary - preserved for backward compatibility"""
    __tablename__ = "document_summaries"
    
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("pdf_documents.id"))
    profile_id = Column(Integer, ForeignKey("processing_profiles.id"), nullable=True)
    profile_name = Column(String, nullable=True)
    summary_text = Column(Text)
    chunks_summarized = Column(Integer)
    total_chunks = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)

class AppSettings(Base):
    """Application settings"""
    __tablename__ = "app_settings"
    
    id = Column(Integer, primary_key=True)
    
    # API Settings
    api_preset = Column(String, default="moonshot")
    api_url = Column(String, default="https://api.moonshot.ai/v1")
    api_key = Column(String, default="")
    api_model = Column(String, default="local-model")
    
    # Parsing Settings
    extract_images = Column(Integer, default=1)
    ocr_enabled = Column(Integer, default=1)
    ocr_language = Column(String, default="eng")
    extract_tables_structured = Column(Boolean, default=True)  # NEW
    
    # Chunking Settings (legacy)
    chunking_strategy = Column(String, default="headers")
    header_font_size_threshold = Column(Integer, default=12)
    min_chunk_size = Column(Integer, default=100)
    max_chunk_size = Column(Integer, default=4000)
    min_chunk_tokens = Column(Integer, default=500)
    
    # Extraction Settings (NEW)
    default_extraction_model = Column(String, default="")
    enable_entity_linking = Column(Boolean, default=False)
    
    # Classification Settings (NEW)
    default_scope_profile_id = Column(Integer, nullable=True)
    
    # Legacy summarization settings
    summary_prompt_template = Column(Text, default="""Please summarize the following technical document section.

Section: {section_title}

Content:
{content}

Provide a concise summary of the key points:""")
    max_summary_tokens = Column(Integer, default=2000)  # Reduced from 8000 to prevent timeouts
    max_context_tokens = Column(Integer, default=4096)
    temperature = Column(Float, default=0.3)

# ============== Database Setup ==============

def _get_db_path():
    """
    Determine the database file path.
    Checks multiple locations to handle different execution contexts:
    1. Environment variable override (SPEC_INTERPRETER_DB_PATH)
    2. Current working directory (for running from project root)
    3. Directory containing this file (for running from backend/)
    4. Parent directories (for running from bin/ or similar)
    """
    # 1. Check environment variable override
    env_path = os.environ.get("SPEC_INTERPRETER_DB_PATH")
    if env_path:
        return env_path
    
    # 2. Check current working directory
    cwd_db = os.path.join(os.getcwd(), "spec_interpreter.db")
    if os.path.exists(cwd_db) or os.path.exists(os.path.join(os.getcwd(), "backend")):
        return cwd_db
    
    # 3. Directory containing this file (traditional behavior)
    this_file_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(this_file_dir, "spec_interpreter.db")

DB_PATH = _get_db_path()

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    pool_pre_ping=True,
    pool_recycle=1800,
    connect_args={
        "timeout": 30,
        "check_same_thread": False
    }
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    """Initialize database with all tables"""
    Base.metadata.create_all(bind=engine)
    print("Database initialized")
    
    # Create built-in default profiles
    create_default_profiles()

def create_default_profiles():
    """Create the default profile library"""
    db = SessionLocal()
    try:
        # Check if profiles already exist
        existing_profiles = db.query(ProcessingProfile).filter(ProcessingProfile.is_built_in == True).all()
        if existing_profiles:
            # Update existing profiles with legacy fields if they're empty
            print("Default profiles exist - checking for missing legacy fields")
            updated_count = 0
            for profile in existing_profiles:
                needs_update = False
                if not profile.emphasize_keywords or profile.emphasize_keywords == "":
                    needs_update = True
                if not profile.omit_keywords or profile.omit_keywords == "":
                    needs_update = True
                if not profile.context_clues or profile.context_clues == "":
                    needs_update = True
                
                if needs_update:
                    # Re-apply legacy fields based on profile type
                    _update_profile_legacy_fields(profile)
                    updated_count += 1
            
            if updated_count > 0:
                db.commit()
                print(f"Updated {updated_count} profiles with legacy fields")
            return
        
        # 1. Controls Scope Filter
        scope_profile = ProcessingProfile(
            name="Controls Scope",
            description="Identifies specification content that is within or impacts the Process Control / Instrumentation scope",
            profile_type="scope",
            is_built_in=True,
            is_default=True,
            include_disciplines=["Process Control", "Instrumentation", "SCADA", "PLC", "OT Networking", "Automation"],
            exclude_disciplines=["Civil", "Structural", "Architectural", "HVAC", "Plumbing", "Roofing", "Finishes"],
            responsibility_weights={"include": 1.0, "shared": 0.8, "external": 0.6},
            threshold_keep=0.65,
            threshold_partial=0.40,
            threshold_discard=0.25,
            obligation_weights={"shall": 1.0, "must": 1.0, "will": 0.9, "should": 0.5, "may": 0.3},
            scope_signals={
                "furnished by": 1.0,
                "provided by": 1.0,
                "controls contractor": 1.2,
                "instrumentation contractor": 1.2,
                "by others": -0.8,
                "not in contract": -1.0
            },
            numbers_units_enabled=True,
            numbers_units_weight=0.5,
            positive_section_patterns=["Control", "Instrumentation", "Automation", "PLC", "SCADA", "Testing", "Commissioning"],
            negative_section_patterns=["Concrete", "Masonry", "Earthwork", "Roofing", "Finishes", "Landscaping"],
            extract_requirements=True,
            extract_interfaces=True,
            extract_tables=True,
            output_views=["scope_summary"],
            citation_required=True,
            temperature=0.3,
            # Legacy fields for backward compatibility
            emphasize_keywords="control, instrumentation, automation, PLC, SCADA, process control, OT network",
            omit_keywords="concrete, masonry, structural, architectural, roofing, finishes, landscaping",
            context_clues="Focus on controls contractor scope boundaries - what is included vs excluded from contract",
            prompt_template=""
        )
        db.add(scope_profile)
        
        # 2. Controls Obligations
        obligations_profile = ProcessingProfile(
            name="Controls Obligations",
            description="Extracts everything the controls contractor is required to do",
            profile_type="obligations",
            is_built_in=True,
            obligation_weights={"shall": 1.0, "must": 1.0, "will": 0.9, "should": 0.4},
            threshold_keep=0.70,
            scope_signals={
                "controls contractor shall": 1.2,
                "contractor shall": 1.0,
                "shall provide": 1.1,
                "shall install": 1.1,
                "shall test": 1.1,
                "shall submit": 1.0
            },
            extract_requirements=True,
            extract_definitions=False,
            extract_interfaces=False,
            output_views=["checklist", "obligations_list"],
            citation_required=True,
            temperature=0.2,
            # Legacy fields for backward compatibility
            emphasize_keywords="shall, must, controls contractor shall, contractor shall, shall provide, shall install, shall test",
            omit_keywords="",
            context_clues="Extract all mandatory obligations and requirements placed on the controls contractor",
            prompt_template=""
        )
        db.add(obligations_profile)
        
        # 3. Interfaces & Dependencies
        interfaces_profile = ProcessingProfile(
            name="Interfaces & Dependencies",
            description="Identifies cross-trade dependencies and hand-off points",
            profile_type="interfaces",
            is_built_in=True,
            responsibility_weights={"shared": 1.0, "external": 0.9, "include": 0.6},
            threshold_keep=0.50,
            scope_signals={
                "coordinate with": 1.0,
                "interface with": 1.2,
                "provided by": 0.8,
                "by others": 0.9,
                "power from": 1.0,
                "conduit by": 1.0,
                "grounding by": 1.0
            },
            positive_section_patterns=["Interface", "Coordination", "Division 16", "Power", "Grounding"],
            extract_interfaces=True,
            extract_requirements=False,
            output_views=["interface_matrix", "dependency_list"],
            citation_required=True,
            temperature=0.3,
            # Legacy fields for backward compatibility
            emphasize_keywords="interface, coordinate with, provided by, by others, power from, conduit, grounding, division 16",
            omit_keywords="",
            context_clues="Focus on cross-trade coordination points, electrical interfaces, and work provided by other contractors",
            prompt_template=""
        )
        db.add(interfaces_profile)
        
        # 4. Submittals & Deliverables
        submittals_profile = ProcessingProfile(
            name="Submittals & Deliverables",
            description="Captures required submissions (drawings, manuals, plans)",
            profile_type="submittals",
            is_built_in=True,
            scope_signals={
                "submit": 1.0,
                "shop drawing": 1.2,
                "as-built": 1.0,
                "O&M manual": 1.1,
                "operation and maintenance": 1.0,
                "submittal": 1.0,
                "technical data": 0.9
            },
            positive_section_patterns=["Submittals", "Shop Drawings", "Manuals", "Documentation"],
            threshold_keep=0.60,
            extract_requirements=True,
            output_views=["submittals_list", "deliverables_schedule"],
            citation_required=True,
            temperature=0.3,
            # Legacy fields for backward compatibility
            emphasize_keywords="submit, submittal, shop drawing, as-built, O&M manual, operation and maintenance, technical data, deliverable",
            omit_keywords="",
            context_clues="Extract all required submittals, shop drawings, manuals, and documentation deliverables",
            prompt_template=""
        )
        db.add(submittals_profile)
        
        # 5. Testing & Commissioning
        testing_profile = ProcessingProfile(
            name="Testing & Commissioning",
            description="Extracts FAT, SAT, loop checks, and acceptance requirements",
            profile_type="testing",
            is_built_in=True,
            scope_signals={
                "factory acceptance test": 1.2,
                "site acceptance test": 1.2,
                "FAT": 1.2,
                "SAT": 1.2,
                "loop check": 1.1,
                "commissioning": 1.0,
                "performance test": 1.0,
                "witness": 0.9,
                "startup": 0.9
            },
            positive_section_patterns=["Testing", "Commissioning", "Startup", "Acceptance", "FAT", "SAT"],
            threshold_keep=0.55,
            extract_requirements=True,
            output_views=["testing_checklist", "commissioning_requirements"],
            citation_required=True,
            temperature=0.3,
            # Legacy fields for backward compatibility
            emphasize_keywords="FAT, SAT, factory acceptance test, site acceptance test, loop check, commissioning, performance test, witness, startup",
            omit_keywords="",
            context_clues="Extract all testing requirements, commissioning procedures, and acceptance criteria",
            prompt_template=""
        )
        db.add(testing_profile)
        
        # 6. Scheduling & Milestones
        scheduling_profile = ProcessingProfile(
            name="Scheduling & Milestones",
            description="Extracts schedule-driven obligations and constraints",
            profile_type="scheduling",
            is_built_in=True,
            scope_signals={
                "within": 1.0,
                "no later than": 1.2,
                "prior to": 1.3,
                "after": 0.9,
                "upon completion": 1.0,
                "not sooner than": 1.0,
                "days": 0.8,
                "weeks": 0.8,
                "schedule": 0.7
            },
            positive_section_patterns=["Schedule", "Progress", "Milestones", "Sequencing"],
            threshold_keep=0.45,
            extract_requirements=True,
            output_views=["schedule_constraints", "milestone_list"],
            citation_required=True,
            temperature=0.3,
            # Legacy fields for backward compatibility
            emphasize_keywords="within, no later than, prior to, after, upon completion, days, weeks, schedule, milestone",
            omit_keywords="",
            context_clues="Extract all schedule constraints, deadlines, sequencing requirements, and time-based obligations",
            prompt_template=""
        )
        db.add(scheduling_profile)
        
        # 7. Commercial & Contractual
        commercial_profile = ProcessingProfile(
            name="Commercial & Contractual",
            description="Extracts warranty, training, spare parts, and commercial clauses",
            profile_type="commercial",
            is_built_in=True,
            scope_signals={
                "warranty": 1.0,
                "training": 1.0,
                "spare parts": 1.1,
                "liquidated damages": 1.2,
                "bond": 0.9,
                "insurance": 0.8,
                "guarantee": 1.0
            },
            positive_section_patterns=["Warranty", "Training", "Spare Parts", "Commercial", "Payment"],
            threshold_keep=0.55,
            extract_requirements=True,
            output_views=["commercial_summary", "warranty_terms", "training_requirements"],
            citation_required=True,
            temperature=0.3,
            # Legacy fields for backward compatibility
            emphasize_keywords="warranty, training, spare parts, liquidated damages, bond, insurance, guarantee",
            omit_keywords="",
            context_clues="Extract all commercial terms including warranty obligations, training requirements, spare parts, and contractual provisions",
            prompt_template=""
        )
        db.add(commercial_profile)
        
        # 8. Risk & Ambiguity Detector
        risk_profile = ProcessingProfile(
            name="Risk & Ambiguity Detector",
            description="Flags conflicts, vague language, and potential landmines",
            profile_type="risk",
            is_built_in=True,
            scope_signals={
                "as directed": 1.2,
                "as approved": 1.1,
                "contractor shall determine": 1.3,
                "to be decided": 1.2,
                "TBD": 1.2,
                "conflict": 1.0,
                "discrepancy": 1.0,
                "unclear": 1.0,
                "ambiguous": 1.0
            },
            positive_section_patterns=["Responsibility", "Conflicts", "Uncertainties"],
            threshold_keep=0.40,  # Wider net for risks
            extract_requirements=True,
            output_views=["risk_flags", "ambiguities", "conflicts"],
            citation_required=True,
            temperature=0.3,
            # Legacy fields for backward compatibility
            emphasize_keywords="as directed, as approved, contractor shall determine, TBD, to be decided, conflict, discrepancy, unclear, ambiguous",
            omit_keywords="",
            context_clues="Flag vague language, open-ended requirements, conflicts, and potential contractual risks or ambiguities",
            prompt_template=""
        )
        db.add(risk_profile)
        
        # 9. Out-of-Scope but Impacting Controls
        external_profile = ProcessingProfile(
            name="Out-of-Scope but Impacting Controls",
            description="External constraints imposed by other trades",
            profile_type="scope",
            is_built_in=True,
            responsibility_weights={"external": 1.0, "shared": 0.6, "include": 0.3},
            scope_signals={
                "environmental": 1.0,
                "temperature": 0.9,
                "humidity": 0.9,
                "enclosure": 0.8,
                "power quality": 1.1,
                "grounding electrode": 1.0,
                "conduit size": 0.9
            },
            positive_section_patterns=["Environmental", "Power Quality", "Grounding", "Enclosures"],
            threshold_keep=0.45,
            extract_requirements=True,
            extract_interfaces=True,
            output_views=["external_constraints", "environmental_limits"],
            citation_required=True,
            temperature=0.3,
            # Legacy fields for backward compatibility
            emphasize_keywords="environmental, temperature, humidity, enclosure, power quality, grounding electrode, conduit size",
            omit_keywords="",
            context_clues="Identify external constraints from other trades that impact controls work (environmental conditions, power quality, grounding, etc.)",
            prompt_template=""
        )
        db.add(external_profile)
        
        db.commit()
        print("Created 9 default profiles")
        
    except Exception as e:
        print(f"Error creating default profiles: {e}")
        db.rollback()
    finally:
        db.close()

def _update_profile_legacy_fields(profile):
    """Update a profile's legacy fields based on its type/name."""
    profile_name_lower = profile.name.lower() if profile.name else ""
    profile_type_lower = profile.profile_type.lower() if profile.profile_type else ""
    
    if "scope" in profile_name_lower and "out-of-scope" not in profile_name_lower:
        profile.emphasize_keywords = "control, instrumentation, automation, PLC, SCADA, process control, OT network"
        profile.omit_keywords = "concrete, masonry, structural, architectural, roofing, finishes, landscaping"
        profile.context_clues = "Focus on controls contractor scope boundaries - what is included vs excluded from contract"
    elif "obligation" in profile_name_lower or profile_type_lower == "obligations":
        profile.emphasize_keywords = "shall, must, controls contractor shall, contractor shall, shall provide, shall install, shall test"
        profile.omit_keywords = ""
        profile.context_clues = "Extract all mandatory obligations and requirements placed on the controls contractor"
    elif "interface" in profile_name_lower:
        profile.emphasize_keywords = "interface, coordinate with, provided by, by others, power from, conduit, grounding, division 16"
        profile.omit_keywords = ""
        profile.context_clues = "Focus on cross-trade coordination points, electrical interfaces, and work provided by other contractors"
    elif "submittal" in profile_name_lower:
        profile.emphasize_keywords = "submit, submittal, shop drawing, as-built, O&M manual, operation and maintenance, technical data, deliverable"
        profile.omit_keywords = ""
        profile.context_clues = "Extract all required submittals, shop drawings, manuals, and documentation deliverables"
    elif "testing" in profile_name_lower or "commissioning" in profile_name_lower:
        profile.emphasize_keywords = "FAT, SAT, factory acceptance test, site acceptance test, loop check, commissioning, performance test, witness, startup"
        profile.omit_keywords = ""
        profile.context_clues = "Extract all testing requirements, commissioning procedures, and acceptance criteria"
    elif "scheduling" in profile_name_lower:
        profile.emphasize_keywords = "within, no later than, prior to, after, upon completion, days, weeks, schedule, milestone"
        profile.omit_keywords = ""
        profile.context_clues = "Extract all schedule constraints, deadlines, sequencing requirements, and time-based obligations"
    elif "commercial" in profile_name_lower:
        profile.emphasize_keywords = "warranty, training, spare parts, liquidated damages, bond, insurance, guarantee"
        profile.omit_keywords = ""
        profile.context_clues = "Extract all commercial terms including warranty obligations, training requirements, spare parts, and contractual provisions"
    elif "risk" in profile_name_lower or "ambiguity" in profile_name_lower:
        profile.emphasize_keywords = "as directed, as approved, contractor shall determine, TBD, to be decided, conflict, discrepancy, unclear, ambiguous"
        profile.omit_keywords = ""
        profile.context_clues = "Flag vague language, open-ended requirements, conflicts, and potential contractual risks or ambiguities"
    elif "out-of-scope" in profile_name_lower or "external" in profile_name_lower:
        profile.emphasize_keywords = "environmental, temperature, humidity, enclosure, power quality, grounding electrode, conduit size"
        profile.omit_keywords = ""
        profile.context_clues = "Identify external constraints from other trades that impact controls work (environmental conditions, power quality, grounding, etc.)"
    else:
        # Default for custom profiles
        profile.emphasize_keywords = profile.emphasize_keywords or ""
        profile.omit_keywords = profile.omit_keywords or ""
        profile.context_clues = profile.context_clues or ""

if __name__ == "__main__":
    init_db()
