# Spec Interpreter

A sophisticated PDF digestion and summarization framework for technical specifications.

![Version](https://img.shields.io/badge/version-1.0.0-blue)
![Python](https://img.shields.io/badge/python-3.8+-blue)
![React](https://img.shields.io/badge/react-18+-61DAFB?logo=react)

## Features

- **PDF Upload & Storage** — Local file persistence with metadata tracking
- **Intelligent Chunking** — Section-header-based document segmentation
- **Image Extraction** — Extract and OCR electrical/mechanical drawings
- **AI Summarization** — Multi-provider support (OpenAI, Anthropic, LMStudio)
- **Persistent Settings** — Configurable parsing, chunking, and API parameters
- **Modern UI** — React + Tailwind CSS with collapsible chunk viewer

## Architecture

```
spec-interpreter/
├── backend/           # FastAPI Python server
│   ├── main.py       # API endpoints
│   ├── models.py     # Database models (SQLite)
│   ├── pdf_processor.py  # PyMuPDF + OCR
│   └── ai_client.py  # OpenAI-compatible API client
├── frontend/         # React SPA
│   ├── src/
│   │   ├── components/  # UI components
│   │   └── pages/       # Route pages
│   └── package.json
└── start.sh          # Quick start script
```

## Prerequisites

- Python 3.8+
- Node.js 18+
- Tesseract OCR (for image text extraction)

### Install Tesseract

```bash
# Ubuntu/Debian
sudo apt-get install tesseract-ocr

# macOS
brew install tesseract

# Windows
# Download from: https://github.com/UB-Mannheim/tesseract/wiki
```

## Quick Start

```bash
cd spec-interpreter
./start.sh
```

Or manually:

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Backend runs on `http://localhost:8000`

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend runs on `http://localhost:5173`

## Usage

1. **Upload PDF** — Click "Upload PDF" in the sidebar
2. **Process** — Select a document and click "Process Document"
3. **Review Chunks** — Expand sections to view extracted content
4. **Generate Summaries** — Click "Summarize All" or individual chunks
5. **Configure** — Go to Settings to adjust API, parsing, and chunking options

## Settings

### API Configuration
- **Presets**: OpenAI, Anthropic, LMStudio, or Custom
- **URL**: API endpoint (e.g., `http://localhost:1234/v1` for LMStudio)
- **Key**: API key (not needed for LMStudio)
- **Model**: Model identifier

### Parsing Options
- **Extract Images**: Enable/disable image extraction
- **OCR**: Run Tesseract on extracted images
- **Language**: OCR language selection

### Chunking Options
- **Strategy**: Headers (recommended), Pages, or Fixed
- **Header Threshold**: Font size for header detection
- **Min/Max Size**: Chunk size constraints

### Summarization Options
- **Prompt Template**: Customizable with `{content}` and `{section_title}` placeholders
- **Max Tokens**: Summary length limit
- **Temperature**: Creativity vs precision

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/documents` | GET | List all documents |
| `/api/documents/upload` | POST | Upload new PDF |
| `/api/documents/{id}` | GET | Get document with chunks/images |
| `/api/documents/{id}/process` | POST | Extract chunks and images |
| `/api/documents/{id}/summarize-all` | POST | Summarize all chunks |
| `/api/chunks/{id}/summarize` | POST | Summarize single chunk |
| `/api/settings` | GET/PUT | Get/update settings |
| `/api/settings/test-api` | POST | Test AI API connection |
| `/api/presets` | GET | List API presets |

## Database Schema

SQLite database (`spec_interpreter.db`) with tables:
- `pdf_documents` — Document metadata
- `document_chunks` — Extracted text sections
- `extracted_images` — Image paths and OCR text
- `app_settings` — Persistent configuration

## Development

### Backend Development

```bash
cd backend
source venv/bin/activate
uvicorn main:app --reload
```

### Frontend Development

```bash
cd frontend
npm run dev
```

## License

MIT
