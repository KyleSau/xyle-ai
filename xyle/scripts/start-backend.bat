@echo off
cd /d "%~dp0..\backend"
call .venv\Scripts\activate.bat
set XYLE_DATA_DIR=..\data
REM Only watch the app source. Without --reload-dir, uvicorn watches .venv too
REM (hundreds of packages) and reload-storms, briefly 500-ing live requests.
uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000
