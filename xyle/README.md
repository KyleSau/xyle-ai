# Xyle 1.0

Local frontier-style AI assistant. **Full documentation, architecture diagrams, and setup guide are in the [repository root README](../README.md).**

Quick run:

```powershell
cd xyle
copy .env.example .env
cd backend && python -m venv .venv && .\.venv\Scripts\Activate.ps1 && pip install -r requirements.txt
cd ..\frontend && npm install && copy ..\.env.example .env.local
```

```powershell
# Terminal 1
cd backend && $env:XYLE_DATA_DIR = "..\data" && uvicorn app.main:app --reload --port 8000

# Terminal 2
cd frontend && npm run dev
```

Open http://localhost:3000
