# MHSRS — Architectural Summary for Integration

## What This System Is

MHSRS (Mental Health Severity Routing System) is the downstream consumer of emotional analysis data. It receives a severity classification and routes users to one of three intervention paths. It does NOT perform emotion detection — it expects that from the upstream multimodal system (MIRO).

## System Architecture

```
┌──────────────────────────────────────────────────────────┐
│  UPSTREAM (MIRO v2.0 - Multimodal Analysis)              │
│  Produces: Emotional state → Severity (MILD/MODERATE/    │
│  SEVERE)                                                  │
│  THIS IS THE PLUG                                         │
└───────────────────────┬──────────────────────────────────┘
                        │ Severity level
                        ▼
┌──────────────────────────────────────────────────────────┐
│  MHSRS (This System) — THE SOCKET                        │
│                                                           │
│  Frontend (React + Vite, port 5173)                       │
│  ├── MILD    → Self-help exercises (fully client-side)    │
│  ├── MODERATE→ LLM psychologist chat (calls backend)      │
│  └── SEVERE  → Crisis resources page (fully client-side)  │
│                                                           │
│  Backend (FastAPI, port 8000)                             │
│  ├── POST /api/llm/chat    → OpenRouter LLM              │
│  ├── POST /api/voice/stt   → Whisper transcription        │
│  └── POST /api/voice/tts   → edge-tts streaming           │
└──────────────────────────────────────────────────────────┘
```

## The Three Severity Paths

### MILD → Self-Help Bot
- Pre-scripted exercises (breathing, grounding, PMR, journaling, etc.)
- Runs entirely in the frontend via letter-key menus (A=Breathing, B=Grounding, C=PMR, etc.)
- No backend calls needed

### MODERATE → Psychologist Bot (LLM-Powered)
- User chats with "Miro", an LLM psychotherapist
- Frontend sends messages to `POST /api/llm/chat`
- Backend forwards to OpenRouter (model: `stepfun/step-3.5-flash:free`)
- Crisis keywords in user input trigger instant escalation to SEVERE
- System prompt configures the LLM as a licensed psychotherapist using CBT, motivational interviewing, and reflective listening

### SEVERE → Crisis Referral
- Shows India/Kerala-specific crisis resources (iCall, DISHA, NIMHANS, Vandrevala, Snehi, AASRA)
- Email links open Gmail compose window in new tab
- Fully client-side, no backend call

## Integration Point — How MIRO Should Connect

Currently, the user manually selects their severity by clicking one of three cards on the start screen. The function signature is:

```typescript
// In App.tsx — this is the function MIRO should ultimately drive
onSelectSeverity: (severity: 'MILD' | 'MODERATE' | 'SEVERE') => Promise<void>
```

To integrate MIRO as the upstream:
1. MIRO determines the severity from its multimodal analysis
2. Instead of showing the manual selection cards, MIRO pushes the severity to the frontend
3. The frontend calls `handleSelectSeverity(severity)` which sets the app state to the appropriate mode

The app state machine in App.tsx:
```
start → (MILD selected) → self_help
start → (MODERATE selected) → psychologist
start → (SEVERE selected) → crisis
Any mode → (crisis keywords detected) → crisis
```

## Backend API Reference

Base URL: `http://127.0.0.1:8000`

### POST /api/llm/chat
```json
Request:  { "message": "string", "history": [{ "role": "user|assistant", "content": "string" }] }
Response: { "response": "string", "is_crisis": bool, "model_loaded": bool, "latency_ms": float }
```
If message contains crisis keywords → returns crisis response instantly (no LLM call, <1ms).

### GET /api/llm/status
```json
Response: { "available": bool, "model": "string", "concurrency": { "max": 5, "available": int } }
```

### POST /api/voice/stt
```
Request:  multipart/form-data with "audio" file (WAV format)
Response: { "text": "string", "success": bool, "confidence": float, "has_crisis_keywords": bool }
```

### POST /api/voice/tts
```
Request:  { "text": "string" }
Response: Streaming audio/mpeg (MP3)
```

## Crisis Keywords (Shared Safety Layer)

Both MHSRS and MIRO should be aware of these — any detection should trigger SEVERE routing:

- Suicidal: kill myself, suicide, suicidal, end my life, want to die, don't want to live, better off dead, end it all, take my life
- Self-harm: hurt myself, harm myself, self-harm, cutting myself
- Violence: kill someone, hurt someone, murder
- Psychosis: voices told me, they're watching me

## Tech Stack

- Frontend: React 18 + TypeScript 5 + Vite 5
- Backend: FastAPI + Uvicorn (Python)
- LLM: OpenRouter API (async httpx, 5 concurrent max, 15s timeout)
- STT: faster-whisper (local, tiny model, CPU)
- TTS: edge-tts (Microsoft Jenny Neural voice, streaming MP3)
- Proxy: Vite dev server proxies `/api` → `localhost:8000`

## File Structure

```
web/backend/
├── main.py           # All 7 API endpoints (root, health, llm chat/status, voice stt/tts/status)
├── llm_service.py    # Async OpenRouter client + "Miro" system prompt
├── voice_service.py  # Whisper STT + edge-tts TTS + crisis keyword scanner
└── requirements.txt  # fastapi, uvicorn, pydantic, httpx, faster-whisper, edge-tts

web/frontend/src/
├── App.tsx                       # State machine: start → self_help/psychologist/crisis
├── components/SessionStart.tsx   # Severity selection cards (MIRO replaces this)
├── components/ChatInterface.tsx  # Chat UI with voice STT/TTS support
├── components/CrisisReferral.tsx # India crisis resources with Gmail compose links
├── components/SeverityBanner.tsx  # Color-coded severity indicator pill
├── api/client.ts                 # API client functions (startSession, routeSession, etc.)
├── hooks/useSession.ts           # Session state hook
├── hooks/useBot.ts               # Bot interaction hook
└── types/index.ts                # TypeScript types (Severity, Message, BotResponse, etc.)
```

## Key Design Decisions

- Deterministic routing: No ML in the routing — severity is either manually selected or pushed from upstream
- Safety-first: Crisis keywords bypass all logic and immediately show crisis resources
- Frontend-heavy: Self-help and crisis paths require zero backend calls
- LLM concurrency limited: Semaphore caps at 5 simultaneous OpenRouter requests
- Voice is optional: App works fully without microphone; STT/TTS are enhancement layers
