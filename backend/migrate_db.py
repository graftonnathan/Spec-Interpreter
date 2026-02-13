"""
Database Migration Script for Spec Interpreter

Migrates from old schema to new overhauled schema with:
- New ProcessingProfile columns (profile_type, is_built_in, JSON weights, etc.)
- Ensures all new tables exist
- Migrates existing data gracefully
"""

import sqlite3
import json
import os
from pathlib import Path
from datetime import datetime

def migrate_database(db_path: str = None):
    """Run all migrations on the database."""
    
    if db_path is None:
        db_path = Path(__file__).parent / "spec_interpreter.db"
    
    print(f"Migrating database: {db_path}")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # ===== MIGRATION 1: Add new columns to processing_profiles =====
        print("\n[1/3] Checking processing_profiles columns...")
        
        cursor.execute("PRAGMA table_info(processing_profiles)")
        existing_columns = {col[1] for col in cursor.fetchall()}
        
        new_columns = [
            # Profile metadata
            ("profile_type", "VARCHAR", "'custom'"),
            ("is_default", "BOOLEAN", "0"),
            ("is_built_in", "BOOLEAN", "0"),
            
            # Classification setpoints (JSON columns)
            ("include_disciplines", "TEXT", "'[]'"),
            ("exclude_disciplines", "TEXT", "'[]'"),
            ("responsibility_weights", "TEXT", "'{}'"),
            ("threshold_keep", "FLOAT", "0.65"),
            ("threshold_partial", "FLOAT", "0.40"),
            ("threshold_discard", "FLOAT", "0.25"),
            
            # Signal detection
            ("obligation_weights", "TEXT", "'{}'"),
            ("scope_signals", "TEXT", "'{}'"),
            ("numbers_units_enabled", "BOOLEAN", "1"),
            ("numbers_units_weight", "FLOAT", "0.5"),
            
            # Structural priors
            ("positive_section_patterns", "TEXT", "'[]'"),
            ("negative_section_patterns", "TEXT", "'[]'"),
            
            # Extraction settings
            ("extract_requirements", "BOOLEAN", "1"),
            ("extract_definitions", "BOOLEAN", "0"),
            ("extract_interfaces", "BOOLEAN", "0"),
            ("extract_tables", "BOOLEAN", "1"),
            ("extract_figures", "BOOLEAN", "0"),
            
            # Output configuration
            ("output_views", "TEXT", "'[\"checklist\"]'"),
            ("citation_required", "BOOLEAN", "1"),
            
            # Custom prompts
            ("classification_prompt", "TEXT", "''"),
            ("extraction_prompt", "TEXT", "''"),
            ("output_prompt", "TEXT", "''"),
        ]
        
        added_count = 0
        for col_name, col_type, default_val in new_columns:
            if col_name not in existing_columns:
                try:
                    cursor.execute(f"ALTER TABLE processing_profiles ADD COLUMN {col_name} {col_type} DEFAULT {default_val}")
                    added_count += 1
                    print(f"  ✓ Added column: {col_name}")
                except sqlite3.Error as e:
                    print(f"  ✗ Error adding {col_name}: {e}")
        
        if added_count == 0:
            print("  → All columns already exist")
        else:
            print(f"  → Added {added_count} new columns")
        
        # ===== MIGRATION 2: Create new tables if they don't exist =====
        print("\n[2/3] Checking new tables...")
        
        # DocumentSection table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS document_sections (
                id INTEGER PRIMARY KEY,
                document_id INTEGER,
                parent_id INTEGER,
                level INTEGER,
                section_number VARCHAR,
                title VARCHAR,
                page_start INTEGER,
                page_end INTEGER,
                text_content TEXT,
                has_tables BOOLEAN DEFAULT 0,
                has_figures BOOLEAN DEFAULT 0,
                classification_results TEXT DEFAULT '{}',
                FOREIGN KEY (document_id) REFERENCES pdf_documents(id),
                FOREIGN KEY (parent_id) REFERENCES document_sections(id)
            )
        """)
        print("  ✓ document_sections table exists/created")
        
        # ExtractedTable table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS extracted_tables (
                id INTEGER PRIMARY KEY,
                document_id INTEGER,
                section_id INTEGER,
                page_number INTEGER,
                table_index INTEGER,
                headers TEXT,
                rows TEXT,
                caption VARCHAR,
                table_type VARCHAR,
                FOREIGN KEY (document_id) REFERENCES pdf_documents(id),
                FOREIGN KEY (section_id) REFERENCES document_sections(id)
            )
        """)
        print("  ✓ extracted_tables table exists/created")
        
        # FactRecord table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fact_records (
                id INTEGER PRIMARY KEY,
                document_id INTEGER,
                section_id INTEGER,
                fact_type VARCHAR,
                statement TEXT,
                obligation_level VARCHAR,
                topic VARCHAR,
                discipline VARCHAR,
                responsibility VARCHAR,
                responsible_party VARCHAR,
                conditions TEXT,
                exceptions TEXT,
                numbers_units TEXT,
                "references" TEXT,
                source_page INTEGER,
                section_path VARCHAR,
                quote_snippet TEXT,
                confidence FLOAT,
                extraction_method VARCHAR,
                related_fact_ids TEXT DEFAULT '[]',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (document_id) REFERENCES pdf_documents(id),
                FOREIGN KEY (section_id) REFERENCES document_sections(id)
            )
        """)
        print("  ✓ fact_records table exists/created")
        
        # DefinitionEntry table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS definition_entries (
                id INTEGER PRIMARY KEY,
                document_id INTEGER,
                term VARCHAR,
                definition TEXT,
                source_section VARCHAR,
                source_page INTEGER,
                FOREIGN KEY (document_id) REFERENCES pdf_documents(id)
            )
        """)
        print("  ✓ definition_entries table exists/created")
        
        # InterfacePoint table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS interface_points (
                id INTEGER PRIMARY KEY,
                document_id INTEGER,
                interface_name VARCHAR,
                provider VARCHAR,
                receiver VARCHAR,
                description TEXT,
                requirements TEXT,
                source_page INTEGER,
                FOREIGN KEY (document_id) REFERENCES pdf_documents(id)
            )
        """)
        print("  ✓ interface_points table exists/created")
        
        # ProfileRun table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS profile_runs (
                id INTEGER PRIMARY KEY,
                document_id INTEGER,
                profile_id INTEGER,
                status VARCHAR DEFAULT 'queued',
                started_at DATETIME,
                completed_at DATETIME,
                sections_classified INTEGER DEFAULT 0,
                sections_kept INTEGER DEFAULT 0,
                facts_extracted INTEGER DEFAULT 0,
                FOREIGN KEY (document_id) REFERENCES pdf_documents(id),
                FOREIGN KEY (profile_id) REFERENCES processing_profiles(id)
            )
        """)
        print("  ✓ profile_runs table exists/created")
        
        # ProfileOutput table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS profile_outputs (
                id INTEGER PRIMARY KEY,
                profile_run_id INTEGER,
                output_type VARCHAR,
                title VARCHAR,
                content TEXT,
                content_json TEXT,
                generated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                facts_used TEXT DEFAULT '[]',
                FOREIGN KEY (profile_run_id) REFERENCES profile_runs(id)
            )
        """)
        print("  ✓ profile_outputs table exists/created")
        
        # ===== MIGRATION 3: Update app_settings with new columns =====
        print("\n[3/3] Checking app_settings columns...")
        
        cursor.execute("PRAGMA table_info(app_settings)")
        settings_columns = {col[1] for col in cursor.fetchall()}
        
        new_settings_cols = [
            ("extract_tables_structured", "BOOLEAN", "1"),
            ("default_extraction_model", "VARCHAR", "''"),
            ("enable_entity_linking", "BOOLEAN", "0"),
            ("default_scope_profile_id", "INTEGER", "NULL"),
        ]
        
        for col_name, col_type, default_val in new_settings_cols:
            if col_name not in settings_columns:
                try:
                    cursor.execute(f"ALTER TABLE app_settings ADD COLUMN {col_name} {col_type} DEFAULT {default_val}")
                    print(f"  ✓ Added settings column: {col_name}")
                except sqlite3.Error as e:
                    print(f"  ✗ Error adding {col_name}: {e}")
        
        # ===== MIGRATION 4: Migrate existing profiles =====
        print("\n[4/4] Migrating existing profiles...")
        
        # Get existing profiles that need migration
        cursor.execute("SELECT id, name, emphasize_keywords, omit_keywords FROM processing_profiles WHERE is_built_in = 0 OR is_built_in IS NULL")
        profiles = cursor.fetchall()
        
        migrated_count = 0
        for profile in profiles:
            pid, name, emphasize, omit = profile
            
            # Convert old emphasize/omit keywords to new format
            positive_patterns = []
            if emphasize:
                positive_patterns = [k.strip() for k in emphasize.split(",") if k.strip()]
            
            negative_patterns = []
            if omit:
                negative_patterns = [k.strip() for k in omit.split(",") if k.strip()]
            
            # Determine profile type based on keywords
            profile_type = "custom"
            if name:
                name_lower = name.lower()
                if "scope" in name_lower:
                    profile_type = "scope"
                elif "interface" in name_lower:
                    profile_type = "interfaces"
                elif "submittal" in name_lower:
                    profile_type = "submittals"
                elif "test" in name_lower or "commissioning" in name_lower:
                    profile_type = "testing"
                elif "schedule" in name_lower:
                    profile_type = "scheduling"
                elif "commercial" in name_lower:
                    profile_type = "commercial"
                elif "risk" in name_lower:
                    profile_type = "risk"
            
            # Update the profile
            try:
                cursor.execute("""
                    UPDATE processing_profiles SET
                        profile_type = ?,
                        positive_section_patterns = ?,
                        negative_section_patterns = ?,
                        extract_requirements = 1,
                        extract_tables = 1,
                        output_views = ?
                    WHERE id = ?
                """, (
                    profile_type,
                    json.dumps(positive_patterns),
                    json.dumps(negative_patterns),
                    json.dumps(["checklist"]),
                    pid
                ))
                migrated_count += 1
            except sqlite3.Error as e:
                print(f"  ✗ Error migrating profile {pid}: {e}")
        
        if migrated_count > 0:
            print(f"  → Migrated {migrated_count} existing profiles")
        else:
            print("  → No profiles needed migration")
        
        # Create default profiles if none exist
        cursor.execute("SELECT COUNT(*) FROM processing_profiles WHERE is_built_in = 1")
        built_in_count = cursor.fetchone()[0]
        
        if built_in_count == 0:
            print("\n[5/5] Creating built-in default profiles...")
            create_default_profiles(cursor)
        
        conn.commit()
        print("\n✅ Migration completed successfully!")
        
    except Exception as e:
        conn.rollback()
        print(f"\n❌ Migration failed: {e}")
        raise
    finally:
        conn.close()

def create_default_profiles(cursor):
    """Create the default built-in profiles."""
    
    default_profiles = [
        # 1. Controls Scope Filter
        {
            "name": "Controls Scope",
            "description": "Identifies specification content that is within or impacts the Process Control / Instrumentation scope",
            "profile_type": "scope",
            "is_built_in": 1,
            "is_default": 1,
            "include_disciplines": ["Process Control", "Instrumentation", "SCADA", "PLC", "OT Networking", "Automation"],
            "exclude_disciplines": ["Civil", "Structural", "Architectural", "HVAC", "Plumbing", "Roofing", "Finishes"],
            "responsibility_weights": {"include": 1.0, "shared": 0.8, "external": 0.6},
            "threshold_keep": 0.65,
            "threshold_partial": 0.40,
            "threshold_discard": 0.25,
            "obligation_weights": {"shall": 1.0, "must": 1.0, "will": 0.9, "should": 0.5, "may": 0.3},
            "scope_signals": {
                "furnished by": 1.0,
                "provided by": 1.0,
                "controls contractor": 1.2,
                "instrumentation contractor": 1.2,
                "by others": -0.8,
                "not in contract": -1.0
            },
            "numbers_units_enabled": 1,
            "numbers_units_weight": 0.5,
            "positive_section_patterns": ["Control", "Instrumentation", "Automation", "PLC", "SCADA", "Testing", "Commissioning"],
            "negative_section_patterns": ["Concrete", "Masonry", "Earthwork", "Roofing", "Finishes", "Landscaping"],
            "extract_requirements": 1,
            "extract_interfaces": 1,
            "extract_tables": 1,
            "output_views": ["scope_summary", "relevance_map"],
            "citation_required": 1,
            "temperature": 0.3
        },
        # 2. Controls Obligations
        {
            "name": "Controls Obligations",
            "description": "Extracts everything the controls contractor is required to do",
            "profile_type": "obligations",
            "is_built_in": 1,
            "obligation_weights": {"shall": 1.0, "must": 1.0, "will": 0.9, "should": 0.4},
            "threshold_keep": 0.70,
            "scope_signals": {
                "controls contractor shall": 1.2,
                "contractor shall": 1.0,
                "shall provide": 1.1,
                "shall install": 1.1,
                "shall test": 1.1,
                "shall submit": 1.0
            },
            "extract_requirements": 1,
            "extract_definitions": 0,
            "extract_interfaces": 0,
            "output_views": ["checklist", "obligations_list"],
            "citation_required": 1,
            "temperature": 0.2
        },
        # 3. Interfaces & Dependencies
        {
            "name": "Interfaces & Dependencies",
            "description": "Identifies cross-trade dependencies and hand-off points",
            "profile_type": "interfaces",
            "is_built_in": 1,
            "responsibility_weights": {"shared": 1.0, "external": 0.9, "include": 0.6},
            "threshold_keep": 0.50,
            "scope_signals": {
                "coordinate with": 1.0,
                "interface with": 1.2,
                "provided by": 0.8,
                "by others": 0.9,
                "power from": 1.0,
                "conduit by": 1.0,
                "grounding by": 1.0
            },
            "positive_section_patterns": ["Interface", "Coordination", "Division 16", "Power", "Grounding"],
            "extract_interfaces": 1,
            "extract_requirements": 0,
            "output_views": ["interface_matrix", "dependency_list"],
            "citation_required": 1,
            "temperature": 0.3
        },
        # 4. Submittals & Deliverables
        {
            "name": "Submittals & Deliverables",
            "description": "Captures required submissions (drawings, manuals, plans)",
            "profile_type": "submittals",
            "is_built_in": 1,
            "scope_signals": {
                "submit": 1.0,
                "shop drawing": 1.2,
                "as-built": 1.0,
                "O&M manual": 1.1,
                "operation and maintenance": 1.0,
                "submittal": 1.0,
                "technical data": 0.9
            },
            "positive_section_patterns": ["Submittals", "Shop Drawings", "Manuals", "Documentation"],
            "threshold_keep": 0.60,
            "extract_requirements": 1,
            "output_views": ["submittals_list", "deliverables_schedule"],
            "citation_required": 1,
            "temperature": 0.3
        },
        # 5. Testing & Commissioning
        {
            "name": "Testing & Commissioning",
            "description": "Extracts FAT, SAT, loop checks, and acceptance requirements",
            "profile_type": "testing",
            "is_built_in": 1,
            "scope_signals": {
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
            "positive_section_patterns": ["Testing", "Commissioning", "Startup", "Acceptance", "FAT", "SAT"],
            "threshold_keep": 0.55,
            "extract_requirements": 1,
            "output_views": ["testing_checklist", "commissioning_requirements"],
            "citation_required": 1,
            "temperature": 0.3
        },
        # 6. Scheduling & Milestones
        {
            "name": "Scheduling & Milestones",
            "description": "Extracts schedule-driven obligations and constraints",
            "profile_type": "scheduling",
            "is_built_in": 1,
            "scope_signals": {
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
            "positive_section_patterns": ["Schedule", "Progress", "Milestones", "Sequencing"],
            "threshold_keep": 0.45,
            "extract_requirements": 1,
            "output_views": ["schedule_constraints", "milestone_list"],
            "citation_required": 1,
            "temperature": 0.3
        },
        # 7. Commercial & Contractual
        {
            "name": "Commercial & Contractual",
            "description": "Extracts warranty, training, spare parts, and commercial clauses",
            "profile_type": "commercial",
            "is_built_in": 1,
            "scope_signals": {
                "warranty": 1.0,
                "training": 1.0,
                "spare parts": 1.1,
                "liquidated damages": 1.2,
                "bond": 0.9,
                "insurance": 0.8,
                "guarantee": 1.0
            },
            "positive_section_patterns": ["Warranty", "Training", "Spare Parts", "Commercial", "Payment"],
            "threshold_keep": 0.55,
            "extract_requirements": 1,
            "output_views": ["commercial_summary", "warranty_terms", "training_requirements"],
            "citation_required": 1,
            "temperature": 0.3
        },
        # 8. Risk & Ambiguity Detector
        {
            "name": "Risk & Ambiguity Detector",
            "description": "Flags conflicts, vague language, and potential landmines",
            "profile_type": "risk",
            "is_built_in": 1,
            "scope_signals": {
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
            "positive_section_patterns": ["Responsibility", "Conflicts", "Uncertainties"],
            "threshold_keep": 0.40,
            "extract_requirements": 1,
            "output_views": ["risk_flags", "ambiguities", "conflicts"],
            "citation_required": 1,
            "temperature": 0.3
        },
        # 9. Out-of-Scope but Impacting Controls
        {
            "name": "Out-of-Scope but Impacting Controls",
            "description": "External constraints imposed by other trades",
            "profile_type": "scope",
            "is_built_in": 1,
            "responsibility_weights": {"external": 1.0, "shared": 0.6, "include": 0.3},
            "scope_signals": {
                "environmental": 1.0,
                "temperature": 0.9,
                "humidity": 0.9,
                "enclosure": 0.8,
                "power quality": 1.1,
                "grounding electrode": 1.0,
                "conduit size": 0.9
            },
            "positive_section_patterns": ["Environmental", "Power Quality", "Grounding", "Enclosures"],
            "threshold_keep": 0.45,
            "extract_requirements": 1,
            "extract_interfaces": 1,
            "output_views": ["external_constraints", "environmental_limits"],
            "citation_required": 1,
            "temperature": 0.3
        }
    ]
    
    now = datetime.utcnow().isoformat()
    
    for profile in default_profiles:
        # Convert lists/dicts to JSON strings
        for key in ["include_disciplines", "exclude_disciplines", "responsibility_weights",
                    "obligation_weights", "scope_signals", "positive_section_patterns",
                    "negative_section_patterns", "output_views"]:
            if key in profile and isinstance(profile[key], (list, dict)):
                profile[key] = json.dumps(profile[key])
        
        # Set defaults for missing fields
        profile.setdefault("extract_definitions", 0)
        profile.setdefault("extract_figures", 0)
        profile.setdefault("numbers_units_enabled", 1)
        profile.setdefault("numbers_units_weight", 0.5)
        profile.setdefault("citation_required", 1)
        profile.setdefault("classification_prompt", "")
        profile.setdefault("extraction_prompt", "")
        profile.setdefault("output_prompt", "")
        
        columns = ", ".join(profile.keys()) + ", created_at, updated_at"
        placeholders = ", ".join(["?"] * (len(profile) + 2))
        values = list(profile.values()) + [now, now]
        
        cursor.execute(f"INSERT INTO processing_profiles ({columns}) VALUES ({placeholders})", values)
    
    print(f"  → Created {len(default_profiles)} built-in profiles")

if __name__ == "__main__":
    migrate_database()
