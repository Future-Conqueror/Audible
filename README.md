# Audible

A full-stack AI podcast generator that turns articles, PDFs, YouTube links, RSS feeds, and topics into two-host audio podcasts, transcripts, videos, and interactive Q&A.

## Features
- **Multi-Source Input**: Paste URLs, upload PDF/TXT files, add YouTube links, or scan RSS feeds.
- **Fact Checking & Citations**: Extracts claims from your sources and links every transcript line back to the original paragraph.
- **Two-Host Podcasts**: Generates natural back-and-forth scripts in English, Hindi, or Gujarati with real neural voices (`edge-tts` / Windows SAPI) and MP3/WAV download.
- **Interactive Q&A Chat**: Ask follow-up questions while listening, simplify terms, or compare episodes.
- **Video, Social Posts & Knowledge Graph**: Export `.mp4` videos, `.srt` subtitles, blog/social drafts, and explore connected topics.

## Project Structure
```text
audible/
├── backend/         # FastAPI server, LangGraph workflow, SQLite/Postgres DB, tests
├── frontend/        # React + TypeScript + Tailwind web app
├── docs/            # Architecture, database, API, and roadmap notes
├── PROJECT_VIVA_GUIDE.md  # Student walkthrough, file map & viva Q&A
├── docker-compose.yml
├── start.bat        # Double-click on Windows to start backend + frontend
└── README.md
```

## How to Run on Windows

### Option 1: One-Click Start
Double-click `start.bat` in the project folder, then open `http://localhost:5173`.

### Option 2: Manual Terminals
**Backend:**
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```powershell
cd frontend
npm run dev
```

You can register a new account from **Sign In / Profile** anytime.

## Running Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v

cd ..\frontend
npm test
npm run build
```
