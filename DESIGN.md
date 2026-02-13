# Spec Interpreter - Master Design Document

**Project:** PDF Specification Digestion & Summarization  
**Type:** Full-Stack Application (Python Backend + React Frontend)  
**Platform:** Web  
**Last Updated:** 2026-02-13

---

## CORE CONCEPT

Intelligent PDF processing system for technical specifications. Extracts, analyzes, and summarizes complex engineering documents into actionable insights.

---

## KEY FEATURES (DO NOT REMOVE)

### 1. PDF Ingestion
- **Multi-format support:** PDF, scanned PDFs (OCR), Word docs
- **Batch processing:** Upload multiple documents
- **Size handling:** Large files (up to 100MB)
- **Progress tracking:** Real-time upload/processing status

### 2. Content Extraction
- **Text extraction:** Native PDF text layers
- **OCR fallback:** Tesseract for scanned documents
- **Structure parsing:** Headers, lists, tables
- **Image detection:** Diagrams, charts, screenshots

### 3. AI Summarization
- **Section summaries:** Each major section summarized
- **Key findings:** Extract critical requirements
- **Action items:** TODOs and deliverables identified
- **Technical terms:** Glossary of specialized vocabulary

### 4. Comparison Engine
- **Version diff:** Compare document versions
- **Change highlighting:** What changed between revisions
- **Impact analysis:** Which sections affected

### 5. Search & Query
- **Semantic search:** Natural language queries
- **Full-text search:** Keyword matching
- **Filtered search:** By section, date, document type

### 6. Model Selector (NEW - 2026-02-13)
- **Combobox input:** Type custom model names or select from presets
- **Preset models:** OpenAI (GPT-4, GPT-3.5), Anthropic (Claude 3), Local/Ollama (Llama, Mistral)
- **API integration:** Fetches and merges available models from connected API
- **Component:** `ModelSelector.tsx` in `frontend/src/components/Settings/`

---

## UI/UX DESIGN

### Layout Structure
```
┌─────────────────────────────────────────────────────┐
│  HEADER: Spec Interpreter     [Upload] [Search]     │
├──────────────┬──────────────────────────────────────┤
│              │                                      │
│  DOCUMENT    │     CONTENT VIEW                     │
│  LIBRARY     │                                      │
│  (sidebar)   │     ┌─────────────────────────────┐  │
│              │     │  Summary Panel              │  │
│  [Doc 1]     │     │  - Overview                 │  │
│  [Doc 2]     │     │  - Key Findings             │  │
│  [Doc 3]     │     │  - Action Items             │  │
│              │     └─────────────────────────────┘  │
│              │                                      │
│              │     [Original PDF View | Text View]  │
│              │                                      │
└──────────────┴──────────────────────────────────────┘
```

### Color Palette
```css
/* Theme */
--bg-primary: #0f172a;        /* Dark slate background */
--bg-secondary: #1e293b;      /* Panel/card background */
--bg-tertiary: #334155;       /* Elevated surfaces */
--border-default: #475569;    /* Borders */

/* Accents */
--accent-primary: #3b82f6;    /* Blue - primary actions */
--accent-success: #22c55e;    /* Green - success/processing done */
--accent-warning: #f59e0b;    /* Amber - processing/warnings */
--accent-error: #ef4444;      /* Red - errors */
--accent-info: #06b6d4;       /* Cyan - info/highlights */

/* Text */
--text-primary: #f8fafc;      /* White - headings */
--text-secondary: #cbd5e1;    /* Light gray - body */
--text-muted: #94a3b8;        /* Gray - captions */

/* Document-specific */
--highlight-yellow: rgba(253, 224, 71, 0.3);   /* Selections */
--highlight-blue: rgba(59, 130, 246, 0.3);     /* Search matches */
--highlight-green: rgba(34, 197, 94, 0.3);     /* Changes added */
--highlight-red: rgba(239, 68, 68, 0.3);       /* Changes removed */
```

### Typography
```css
font-family: 'Inter', system-ui, -apple-system, sans-serif;
--text-xs: 0.75rem;     /* 12px - captions */
--text-sm: 0.875rem;    /* 14px - body small */
--text-base: 1rem;      /* 16px - body */
--text-lg: 1.125rem;    /* 18px - section headers */
--text-xl: 1.25rem;     /* 20px - page titles */
--text-2xl: 1.5rem;     /* 24px - major headers */
```

---

## COMPONENT SPECIFICATIONS

### Document Library (Sidebar)
- **Item height:** 64px
- **Thumbnail:** 48x48px document icon
- **Info:** Filename, page count, processing status
- **Status indicators:**
  - 🟡 Processing (spinner)
  - 🟢 Complete (checkmark)
  - 🔴 Error (warning icon)

### Upload Interface
```
┌─────────────────────────────────────────┐
│                                         │
│     [Upload Icon]                       │
│                                         │
│     Drop PDFs here or click to browse   │
│                                         │
│     Max file size: 100MB                │
│                                         │
└─────────────────────────────────────────┘
```

### Summary Panel
- **Sections:**
  1. **Overview** - 2-3 sentence document summary
  2. **Key Findings** - Bullet list of important points
  3. **Action Items** - Checklist of TODOs
  4. **Technical Terms** - Glossary of jargon
- **Collapsible:** Each section can expand/collapse
- **Copy button:** Copy summary to clipboard

### PDF Viewer
- **Dual mode:** Original PDF | Extracted Text
- **Page navigation:** Previous/Next, page counter
- **Zoom:** In/Out/Fit width/Fit page
- **Search:** Find in document (with highlighting)
- **Text selection:** Copy extracted text

---

## PROCESSING WORKFLOW

### Upload Flow
```
User Upload → File Validation → Virus Scan → 
Storage → Queue for Processing → 
Text Extraction → OCR (if needed) → 
Structure Parsing → AI Analysis → 
Summary Generation → Save Results → 
Notify User Complete
```

### Processing Status
1. **Uploaded** - File stored, waiting in queue
2. **Extracting** - Pulling text from PDF
3. **Analyzing** - AI processing content
4. **Summarizing** - Generating insights
5. **Complete** - Ready for viewing
6. **Error** - Processing failed (retry available)

---

## CODE STRUCTURE

### Backend (Python/FastAPI)
- `main.py` - FastAPI application entry
- `routers/documents.py` - Upload, list, delete
- `routers/processing.py` - Processing pipeline
- `routers/summaries.py` - Summary retrieval
- `services/pdf_extractor.py` - PDF text extraction
- `services/ocr_service.py` - Tesseract OCR wrapper
- `services/ai_summarizer.py` - LLM integration
- `services/comparison.py` - Version diff engine
- `models/document.py` - Database models

### Frontend (React)
- `App.jsx` - Main layout
- `components/Upload/` - File upload interface
- `components/DocumentList/` - Sidebar document library
- `components/PDFViewer/` - Document viewer
- `components/SummaryPanel/` - AI summaries display
- `components/Search/` - Search interface
- `components/Comparison/` - Version comparison view

### AI Integration
- **Provider:** OpenAI GPT-4 / Local LLM (configurable)
- **Prompts:** Optimized for technical spec extraction
- **Chunking:** Large documents processed in sections
- **Rate limiting:** Respect API quotas

---

## IMPORTANT NOTES FOR DEVELOPERS

### DO NOT REMOVE:
1. **PDF text extraction** - Core functionality
2. **OCR fallback** - Required for scanned docs
3. **Processing queue** - Prevents API overload
4. **Progress indicators** - Users need feedback
5. **Original PDF view** - Users verify extracted text

### PDF HANDLING:
1. **Always verify extraction** - PDFs vary wildly
2. **Handle scanned PDFs** - OCR is essential
3. **Preserve structure** - Headers, lists, tables
4. **Large file support** - Stream, don't load all to memory
5. **Error gracefully** - Corrupt PDFs happen

### AI PROMPTING:
1. **Chunk large docs** - Stay within token limits
2. **Retry on failure** - LLMs can timeout
3. **Validate output** - Check for hallucinations
4. **Cache results** - Don't re-process same doc
5. **Respect rate limits** - Don't hammer API

### COMMON BUGS TO AVOID:
1. **Text extraction empty** - Check PDF structure
2. **OCR timeout** - Set reasonable limits
3. **Summary wrong** - Validate AI output
4. **Comparison broken** - Handle moved sections
5. **Search slow** - Index extracted text

---

## WHEN WORKING ON THIS PROJECT

**ALWAYS:**
1. Test with various PDF types (text, scanned, mixed)
2. Verify OCR quality on scanned documents
3. Check AI summaries for accuracy
4. Test large file handling (50MB+)
5. Ensure processing status updates in real-time

**NEVER:**
1. Remove original PDF viewing capability
2. Skip OCR for image-based PDFs
3. Remove processing queue (will overwhelm API)
4. Trust AI output without validation
5. Remove progress indicators

---

## PERFORMANCE CONSIDERATIONS

- **File storage:** Use object storage (S3/minio) not local disk
- **Processing:** Queue-based with Celery/RQ
- **Text extraction:** Use pdfplumber (fast) + OCR (fallback)
- **Search:** Elasticsearch/OpenSearch for large document sets
- **Caching:** Redis for processed document cache

---

## REFERENCE

- pdfplumber: https://github.com/jsvine/pdfplumber
- Tesseract OCR: https://github.com/tesseract-ocr/tesseract
- PyMuPDF: https://pymupdf.readthedocs.io/
- FastAPI: https://fastapi.tiangolo.com/

---

*This processes critical engineering documents. Accuracy is paramount.*
