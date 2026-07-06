# Xyle 1.0 Frontend

ChatGPT-style local assistant UI built with Next.js, TypeScript, Tailwind CSS, and shadcn/ui-style components.

## Run

```powershell
cd "c:\Users\integ\Desktop\Exile AI\xyle\frontend"
npm install
npm run dev
```

Open **http://localhost:3000**

Production build:

```powershell
npm run build
npm start
```

## Backend endpoint

The frontend sends chat requests to:

```
POST {API_URL}/api/chat
```

Default API URL: `http://127.0.0.1:8000`

Request body:

```json
{
  "sessionId": "uuid",
  "messages": [{ "id": "...", "role": "user", "content": "...", "createdAt": "..." }],
  "model": "xyle-local",
  "provider": "exile-ai",
  "reasoningEffort": "low | medium | high",
  "temperature": 0.7,
  "ragEnabled": true,
  "toolsEnabled": true
}
```

The client supports:

1. **Streaming** plain text chunks (`ReadableStream`)
2. **SSE** (`text/event-stream`) with `data: {"content":"..."}` tokens
3. **JSON fallback** `{ "content": "..." }`

## Change API URL

Set in `.env.local`:

```
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

Restart `npm run dev` after changing env vars.

## Session storage

Chat sessions persist in the browser via `localStorage`:

| Key | Purpose |
|-----|---------|
| `xyle.chat.sessions` | All chat sessions (messages + settings) |
| `xyle.chat.activeSessionId` | Currently selected session |

Clear site data in your browser to reset all chats.

## Features

- Multi-session sidebar with search, rename, delete
- Streaming responses with stop button
- Markdown + GFM (tables, lists, code blocks with copy)
- Edit user messages and retry from a message
- Model / provider / reasoning effort / temperature / RAG / tools controls
- Responsive mobile layout with collapsible sidebar

## Voice / Speech Setup

Phase 1 adds local speech-to-text (STT) and text-to-speech (TTS) via the backend at `/api/speech/*`.

### Backend dependencies

From `xyle/backend`:

```powershell
cd "c:\Users\integ\Desktop\Exile AI\xyle\backend"
.\.venv\Scripts\activate
pip install faster-whisper kokoro soundfile
```

Also install **ffmpeg** and ensure it is on your PATH.

| OS | Install |
|----|---------|
| Windows | `winget install Gyan.FFmpeg` or download from [ffmpeg.org](https://ffmpeg.org/download.html) |
| macOS | `brew install ffmpeg` |
| Linux | `sudo apt install ffmpeg` (Debian/Ubuntu) |

### Recommended models

| Role | Default | Notes |
|------|---------|-------|
| STT | `faster-whisper` + `base.en` or `small.en` | Good speed/quality on CPU |
| TTS | Kokoro-82M (`kokoro` package) | Voice default: `af_heart` |

### Backend env vars (prefix `XYLE_`)

```env
XYLE_STT_PROVIDER=faster-whisper
XYLE_STT_MODEL_SIZE=base.en
XYLE_STT_DEVICE=auto
XYLE_STT_COMPUTE_TYPE=auto
XYLE_TTS_PROVIDER=kokoro
XYLE_TTS_VOICE=af_heart
```

Models load lazily on first request. Check status:

```
GET http://127.0.0.1:8000/api/speech/health
```

### Frontend usage

1. Click the **mic** in the composer to record (tap again to stop).
2. Transcript fills the input, or auto-submits if enabled in settings.
3. Toggle **Voice** for conversation mode (auto-submit + auto-read replies).
4. Click the **speaker** icon on any assistant message to read aloud.

Voice settings persist in `localStorage` under `xyle.voice.settings`.

### Troubleshooting

| Issue | Fix |
|-------|-----|
| Microphone permission denied | Allow mic in browser site settings; use HTTPS or localhost |
| `ffmpeg not found` | Install ffmpeg and restart the backend shell |
| CUDA unavailable | Set `XYLE_STT_DEVICE=cpu` — first transcription downloads the Whisper model |
| Slow CPU inference | Use `XYLE_STT_MODEL_SIZE=base.en` or `tiny.en` |
| No audio playback | Click the page once (browser autoplay policy); check `/api/speech/synthesize` returns `audio/wav` |
| TTS 503 | Install `kokoro` and `soundfile` in the backend venv |
