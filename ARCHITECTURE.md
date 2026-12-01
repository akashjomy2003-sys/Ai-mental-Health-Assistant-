# MIRO — Architecture Document

## Mental Health Severity Routing System (MHSRS) v2.0

> **MIRO** is a real-time, multimodal emotion analysis and mental health support system. It captures facial expressions, vocal tone, and spoken words from user-uploaded videos, fuses them into a unified emotional state, classifies severity (MILD / MODERATE / SEVERE), and routes users to the appropriate level of support — from self-help exercises to AI-therapist conversations to crisis referral.

---

## Table of Contents

1. [High-Level Architecture](#1-high-level-architecture)
2. [System Overview Diagram](#2-system-overview-diagram)
3. [Directory Structure](#3-directory-structure)
4. [Module Breakdown](#4-module-breakdown)
   - 4.1 [Multimodal Emotion Engine](#41-multimodal-emotion-engine)
   - 4.2 [Backend API Server](#42-backend-api-server)
   - 4.3 [Frontend Web Application](#43-frontend-web-application)
   - 4.4 [Database Layer](#44-database-layer)
5. [Data Flow & Workflow](#5-data-flow--workflow)
6. [ML Model Inventory](#6-ml-model-inventory)
7. [API Endpoint Reference](#7-api-endpoint-reference)
8. [UI Screens & Navigation](#8-ui-screens--navigation)
9. [Security & Safety Architecture](#9-security--safety-architecture)
10. [Technology Stack](#10-technology-stack)

---

## 1. High-Level Architecture

MIRO follows a **three-tier architecture** with a dedicated multimodal AI engine:

```
┌─────────────────────────────────────────────────────────────────┐
│                     FRONTEND (React + TypeScript)               │
│   LoginPage → SessionStart → ChatInterface → EmotionReport     │
│   ClinicianDashboard │ PatientHistory │ CrisisReferral          │
└───────────────────────────┬─────────────────────────────────────┘
                            │ HTTP / REST (port 5173 → 8000)
┌───────────────────────────▼─────────────────────────────────────┐
│                   BACKEND API (FastAPI + Uvicorn)                │
│   Auth │ Sessions │ LLM Chat │ STT │ TTS │ Video Analysis      │
│   Clinician Endpoints │ Model Status │ Health                   │
└───────────┬───────────────────────────────────┬─────────────────┘
            │                                   │
┌───────────▼───────────────┐     ┌─────────────▼─────────────────┐
│   MULTIMODAL ENGINE       │     │      DATA LAYER               │
│   Face │ Voice │ Text     │     │   SQLite (miro.db)            │
│   STT │ Fusion │ Trends   │     │   Users │ Sessions │ Analyses │
│   History │ Routing       │     │   In-Memory Emotion History   │
└───────────────────────────┘     └───────────────────────────────┘
```

---

## 2. System Overview Diagram

```mermaid
graph TB
    subgraph Frontend["Frontend — React + Vite"]
        LP["LoginPage"]
        SS["SessionStart"]
        CI["ChatInterface"]
        ER["EmotionReport"]
        CD["ClinicianDashboard"]
        PH["PatientHistory"]
        CR["CrisisReferral"]
        SB["SeverityBanner"]
    end

    subgraph Backend["Backend — FastAPI"]
        AUTH["Auth Module<br>(JWT + bcrypt)"]
        MAIN["Main API Router"]
        LLM["LLM Service<br>(OpenRouter)"]
        VS["Voice Service<br>(Whisper + edge-tts)"]
        VP["Video Processor<br>(OpenCV + moviepy)"]
    end

    subgraph Multimodal["Multimodal Engine"]
        ORCH["Orchestrator"]
        STT["STT Engine<br>(faster-whisper)"]
        FACE["Face Emotion<br>(MTCNN + ViT)"]
        VOICE["Vocal Emotion<br>(wav2vec2)"]
        TEXT["Text Emotion<br>(DistilRoBERTa)"]
        FUS["Fusion Engine"]
        TB["Trend Bridge"]
        HM["History Manager"]
    end

    subgraph Data["Data Layer"]
        DB[(SQLite — miro.db)]
        MEM["In-Memory<br>Emotion History"]
    end

    LP --> AUTH
    SS --> MAIN
    CI --> MAIN
    CI --> LLM
    CI --> VS
    CI --> VP
    ER --> MAIN
    CD --> MAIN
    PH --> MAIN

    MAIN --> ORCH
    ORCH --> STT
    ORCH --> FACE
    ORCH --> VOICE
    ORCH --> TEXT
    ORCH --> FUS
    FUS --> TB
    TB --> HM
    HM --> MEM

    AUTH --> DB
    MAIN --> DB
```

---

## 3. Directory Structure

```
Trend analyisn Miro/
├── web/
│   ├── backend/                    # Python FastAPI server
│   │   ├── main.py                 # 994 lines — All API routes
│   │   ├── auth.py                 # JWT authentication + user routes
│   │   ├── database.py             # SQLAlchemy ORM models + init
│   │   ├── llm_service.py          # Async OpenRouter LLM client
│   │   ├── voice_service.py        # Whisper STT + edge-tts TTS
│   │   ├── video_processor.py      # Video → frames + audio extraction
│   │   ├── miro.db                 # SQLite database file
│   │   └── requirements.txt        # Python dependencies
│   │
│   └── frontend/                   # React + TypeScript app
│       ├── src/
│       │   ├── App.tsx             # 710 lines — Main app + state machine
│       │   ├── main.tsx            # React entry point
│       │   ├── components/
│       │   │   ├── LoginPage.tsx        # Auth UI (login + register)
│       │   │   ├── SessionStart.tsx     # Video upload + model status
│       │   │   ├── ChatInterface.tsx    # Real-time conversation UI
│       │   │   ├── EmotionReport.tsx    # Post-session emotion report
│       │   │   ├── ClinicianDashboard.tsx  # Clinician patient list
│       │   │   ├── PatientHistory.tsx   # Patient session history
│       │   │   ├── CrisisReferral.tsx   # Crisis resources page
│       │   │   └── SeverityBanner.tsx   # Severity indicator bar
│       │   ├── api/
│       │   │   └── client.ts       # HTTP API client wrapper
│       │   ├── hooks/
│       │   │   ├── useBot.ts       # Bot conversation hook
│       │   │   └── useSession.ts   # Session state hook
│       │   └── types/
│       │       └── index.ts        # TypeScript type definitions
│       ├── index.html
│       ├── vite.config.ts
│       └── package.json
│
├── multimodal/                     # AI emotion analysis engine
│   ├── __init__.py
│   ├── orchestrator.py             # Pipeline coordinator
│   ├── schemas.py                  # Shared data schemas
│   ├── stt/
│   │   └── stt_engine.py          # Speech-to-text (faster-whisper)
│   ├── face/
│   │   └── face_emotion.py        # Facial emotion (MTCNN + ViT)
│   ├── voice/
│   │   └── vocal_emotion.py       # Vocal emotion (wav2vec2)
│   ├── text/
│   │   └── text_emotion.py        # Text emotion (DistilRoBERTa)
│   ├── fusion/
│   │   └── fusion_engine.py       # Multimodal emotion fusion
│   ├── integration/
│   │   ├── trend_bridge.py        # Trend analysis + MHSRS routing
│   │   └── history_manager.py     # Per-user emotional history
│   └── capture/
│       ├── audio_capture.py       # Audio capture utilities
│       └── video_capture.py       # Video frame capture utilities
│
├── docs/
│   ├── ARCHITECTURE_SUMMARY.md
│   └── USAGE_GUIDE.md
├── start_mhsrs.bat                # Windows startup script
└── README.md
```

---

## 4. Module Breakdown

### 4.1 Multimodal Emotion Engine

The multimodal engine is the AI core of MIRO. It processes user input across **three sensory modalities** (face, voice, text), fuses them, and routes the user to the appropriate level of care.

#### 4.1.1 Schemas (`multimodal/schemas.py`)

Defines the **standardized data contracts** shared by all modules:

| Schema | Purpose | Key Fields |
|---|---|---|
| `ModalityResult` | Output from one emotion modality | `source`, `dominant_emotion`, `emotion_probabilities`, `valence`, `arousal`, `confidence`, `error`, `metadata` |
| `FusionResult` | Combined output from all modalities | `valence`, `arousal`, `dominant_emotion`, `confidence`, `source_used`, `safety_override_triggered`, `disagreement_score`, `all_modalities` |
| `TurnResult` | Complete turn output from orchestrator | `turn_id`, `timestamp`, `transcript`, `fusion`, `severity`, `latency_ms` |

**Emotion Standard:** All modalities normalize to the **7 Ekman Emotions** — `anger`, `disgust`, `fear`, `happiness`, `sadness`, `surprise`, `neutral`. Each maps to a `(valence, arousal)` pair in a 2D emotional space.

---

#### 4.1.2 STT Engine (`multimodal/stt/stt_engine.py`)

| Property | Value |
|---|---|
| **Model** | faster-whisper (`tiny` model) |
| **Device** | Auto-detect CUDA → CPU fallback |
| **Compute Type** | float16 (GPU) / int8 (CPU) |
| **Target Latency** | < 1.5s per utterance |
| **Pattern** | Singleton — model loaded once |

**Pipeline:** Audio bytes → temp WAV file → Whisper transcribe (beam=1, VAD filter, English) → `(transcript, confidence)` tuple.

---

#### 4.1.3 Face Emotion Detector (`multimodal/face/face_emotion.py`)

| Property | Value |
|---|---|
| **Face Detection** | MTCNN (facenet-pytorch) |
| **Emotion Model** | ViT (Vision Transformer) from HuggingFace |
| **Device** | Auto-detect CUDA → CPU |
| **Target Latency** | ~100ms GPU / ~300ms CPU |
| **Pattern** | Singleton with GPU warm-up |

**Pipeline:**
1. MTCNN face detection → bounding boxes + detection confidence
2. Select primary face (largest bounding box)
3. Blurriness check (Laplacian variance)
4. Crop + preprocess face region
5. ViT inference → 7-class softmax probabilities
6. Map to `ModalityResult` with valence/arousal + metadata (bbox, raw scores)

---

#### 4.1.4 Vocal Emotion Detector (`multimodal/voice/vocal_emotion.py`)

| Property | Value |
|---|---|
| **Model** | wav2vec2-large-xlsr (HuggingFace) |
| **Device** | Auto-detect CUDA → CPU |
| **Target Latency** | < 600ms total per turn |
| **Audio Quality** | SNR check, silence detection, clipping detection |
| **Features** | MFCC, pitch, energy, spectral centroid, ZCR (for metadata only) |

**Pipeline:**
1. Decode WAV bytes → float32 waveform
2. Audio quality checks (SNR, duration, silence, clipping)
3. Resample to 16kHz if needed
4. wav2vec2 inference → 7-class emotion classification
5. Acoustic feature extraction (for explainability metadata, not classification)
6. Map to `ModalityResult`

---

#### 4.1.5 Text Emotion Analyzer (`multimodal/text/text_emotion.py`)

| Property | Value |
|---|---|
| **Model** | DistilRoBERTa (j-hartmann/emotion-english-distilroberta-base) |
| **Safety Layer** | 2-layer crisis detection |
| **Target Latency** | ~100ms |
| **Pattern** | Singleton, local-only (no cloud API) |

**Safety-First Pipeline:**
1. **Layer 1 — Deterministic Crisis Keywords:** Regex scan for suicidal ideation, self-harm, violence, and psychosis keywords. Runs **before** any model inference.
2. **Model Inference:** 7-class emotion classification with probability distribution.
3. **Layer 2 — Model-Based Distress Detection:** Flags raised when sadness > 0.7, fear > 0.6, or combined negative emotions > 0.85.
4. Short-text handling for minimal responses ("ok", "fine", "yeah" → neutral with reduced confidence).

---

#### 4.1.6 Fusion Engine (`multimodal/fusion/fusion_engine.py`)

The fusion engine combines outputs from all three modalities into a single unified emotion output.

**Decision Architecture (Safety-First):**

```
┌─────────────────────────────────────────────┐
│ 1. SAFETY OVERRIDE CHECK                    │
│    Text has suicidal/self-harm flags?        │
│    → YES: Force SEVERE, skip all else       │
├─────────────────────────────────────────────┤
│ 2. OR-DOMINANCE FUSION (Phase 1 — current)  │
│    Filter valid modalities (no errors)       │
│    Select highest-confidence modality        │
│    Use its valence, arousal, emotion         │
├─────────────────────────────────────────────┤
│ 3. DISAGREEMENT SCORING                     │
│    Std dev of valence across modalities      │
│    High (>0.3) = conflicting signals         │
├─────────────────────────────────────────────┤
│ 4. NEUTRAL FALLBACK                         │
│    All modalities failed → neutral, low      │
│    confidence                                │
└─────────────────────────────────────────────┘
```

**Future Upgrade Hooks (Pluggable):**
- Phase 2: `_fuse_weighted_average()` — confidence-weighted average of all modalities
- Phase 3: `_fuse_bayesian()` — Bayesian probabilistic fusion

**Severity Mapping:**
| Condition | Severity |
|---|---|
| Safety override triggered | `SEVERE` |
| valence < -0.5 AND arousal > 0.7 | `SEVERE` |
| valence < -0.3 | `MODERATE` |
| Otherwise | `MILD` |

---

#### 4.1.7 Orchestrator (`multimodal/orchestrator.py`)

The orchestrator coordinates the entire per-turn pipeline:

```
Audio + Video Frame
       │
       ▼
  ┌─────────┐
  │  STT    │  (sequential — needs transcript for text analysis)
  └────┬────┘
       │ transcript
       ▼
  ┌─────────────────────────────────────┐
  │     PARALLEL EXECUTION              │
  │  ┌──────┐  ┌───────┐  ┌──────┐    │
  │  │ Face │  │ Voice │  │ Text │    │
  │  └──┬───┘  └───┬───┘  └──┬───┘    │
  └─────┼──────────┼─────────┼────────┘
        │          │         │
        └──────────┼─────────┘
                   ▼
            ┌──────────┐
            │  Fusion  │
            └────┬─────┘
                 │
                 ▼
           ┌──────────┐
           │ Severity │
           └──────────┘
```

Uses `ThreadPoolExecutor(max_workers=3)` for GPU-safe parallel emotion inference. Also supports `process_turn_text_only()` for typed-chat mode.

---

#### 4.1.8 Trend Bridge & Router (`multimodal/integration/trend_bridge.py`)

Converts raw per-turn fusion results into **longitudinal emotional trends** and routes to the appropriate care level.

**Trend Metrics Computed:**
| Metric | Description |
|---|---|
| `slope_24hour` | Linear regression slope of valence over 24 hours |
| `slope_3day` | Slope over 3-day window |
| `slope_7day` | Slope over 7-day window |
| `volatility_7day` | Std dev of valence (emotional instability) |
| `user_baseline_valence` | Exponential moving average of valence (α=0.1) |
| `deviation_from_baseline_sd` | Current valence deviation in standard deviations |
| `days_in_current_state` | Duration of the current dominant emotion state |

**MHSRS Routing Decision Tree:**
1. **SAFETY FLAGS** → Immediate `SEVERE` (suicidal keywords, self-harm)
2. **TREND-BASED** — Steep negative slope + low valence → `SEVERE`
3. **DEVIATION-BASED** — Large negative deviation from baseline → `MODERATE`
4. **CURRENT MOOD** — Simple valence/arousal classification → `MILD`

---

#### 4.1.9 History Manager (`multimodal/integration/history_manager.py`)

Per-user emotional state storage with an abstract interface for swappable backends.

| Feature | Detail |
|---|---|
| **Current Backend** | `InMemoryHistoryStore` (dict of deques) |
| **Future Backend** | `PostgresHistoryStore` (Phase 2) |
| **Max Entries** | 10,000 per user |
| **Auto-Prune** | Entries older than 7 days |
| **Query Windows** | `get_24h()`, `get_3d()`, `get_7d()`, `get_all()` |

---

### 4.2 Backend API Server

Built on **FastAPI** with **Uvicorn**, the backend serves as the HTTP interface between the frontend and the multimodal engine.

#### 4.2.1 Authentication (`web/backend/auth.py`)

| Feature | Implementation |
|---|---|
| **Password Hashing** | bcrypt |
| **Token Format** | JWT (HS256, 24-hour expiry) |
| **Roles** | `patient`, `clinician` |
| **Dependencies** | `get_current_user` (JWT extraction), `require_clinician` (role guard) |

**Endpoints:**
| Method | Path | Description |
|---|---|---|
| `POST` | `/api/auth/register` | Create user (patient or clinician) |
| `POST` | `/api/auth/login` | Returns JWT token |
| `GET` | `/api/auth/me` | Current user info (requires token) |

---

#### 4.2.2 Main API Router (`web/backend/main.py`)

This is the central nerve of the backend, containing all API routes and orchestration logic.

**Startup Behavior:**
- On server start, all 4 ML models (Face, Voice, Text, STT) are loaded sequentially in a background thread.
- Sequential loading is required because CUDA context initialization deadlocks in multi-threaded scenarios.
- The server accepts requests immediately; model status is exposed via `/api/models/status`.

**Crisis Detection:**
- Regex pattern matching for `suicide`, `kill myself`, `end my life`, `want to die`, `harm myself`, `self-harm`, `hurting myself`.
- Crisis response includes Kerala-specific helpline numbers (DISHA 1056, iCall 9152987821).

---

#### 4.2.3 LLM Service (`web/backend/llm_service.py`)

| Feature | Implementation |
|---|---|
| **Provider** | OpenRouter API |
| **Model** | stepfun/step-3.5-flash:free |
| **HTTP Client** | httpx (async, non-blocking) |
| **Concurrency** | Semaphore (max 5 concurrent) |
| **Timeout** | Graceful fallback on timeout |
| **Pattern** | Singleton |

**Two System Prompts:**
1. **Analyst Prompt** (Phase 1): MIRO as an empathetic AI emotion analyst — references multimodal detected emotions (face, voice, words), asks open-ended questions.
2. **Psychologist Prompt** (Phase 2): MIRO as a licensed psychotherapist — uses CBT, motivational interviewing, reflective listening; escalates on crisis.

---

#### 4.2.4 Voice Service (`web/backend/voice_service.py`)

Unified service integrating local STT and TTS:

| Component | Technology | Details |
|---|---|---|
| **STT** | faster-whisper (`tiny`) | Local, offline, ~1.5s latency |
| **TTS** | edge-tts (`en-US-JennyNeural`) | Streaming MP3, Microsoft Azure edge |
| **Crisis Scan** | Regex patterns | Suicidal, self-harm, violence, psychosis keywords |

---

#### 4.2.5 Video Processor (`web/backend/video_processor.py`)

| Feature | Implementation |
|---|---|
| **Supported Formats** | `.mp4`, `.webm`, `.avi`, `.mov`, `.mkv` |
| **Frame Extraction** | OpenCV — up to 10 evenly-spaced frames |
| **Audio Extraction** | moviepy → pydub fallback → silence fallback |
| **Audio Format** | 16kHz mono WAV (PCM 16-bit) |
| **STT Integration** | Runs STT on extracted audio inline |

---

### 4.3 Frontend Web Application

Built with **React + TypeScript + Vite**, the frontend implements a two-phase interaction model.

#### 4.3.1 App State Machine (`web/frontend/src/App.tsx`)

The app operates as an **explicit state machine** with the following states:

```mermaid
stateDiagram-v2
    [*] --> login
    login --> session_start : Login/Register Success
    session_start --> phase1_analysis : Upload Video
    phase1_analysis --> phase1_chat : Analysis Complete
    phase1_chat --> phase1_analysis : Upload Another Video
    phase1_chat --> classification : Finish Session
    classification --> self_help : Severity = MILD
    classification --> psychologist : Severity = MODERATE
    classification --> crisis_referral : Severity = SEVERE
    self_help --> session_start : New Session
    psychologist --> session_start : New Session
    crisis_referral --> session_start : New Session
    session_start --> history : View History
    history --> session_start : Back
    session_start --> clinician_dashboard : Clinician Role
```

**Phase 1 — Emotion Analysis:**
1. User uploads a short video
2. System analyzes face + voice + text emotions in parallel
3. MIRO (Emotion Analyst) converses with the user, referencing detected emotions
4. User can upload more videos during the conversation
5. User clicks "Finish & Get Assessment"

**Phase 2 — Classification & Routing:**
6. System computes final severity (MILD / MODERATE / SEVERE)
7. User is routed to the corresponding support pathway

---

#### 4.3.2 Components

| Component | File | Purpose |
|---|---|---|
| **LoginPage** | `LoginPage.tsx` | Login + registration form, role selection (patient/clinician) |
| **SessionStart** | `SessionStart.tsx` | Video upload area, model loading status, session initiation |
| **ChatInterface** | `ChatInterface.tsx` | Real-time conversation with emotion display, video upload mid-chat, severity banner |
| **EmotionReport** | `EmotionReport.tsx` | Post-session report: per-modality breakdown (face/voice/text), fused emotion, valence-arousal chart, severity badge |
| **ClinicianDashboard** | `ClinicianDashboard.tsx` | Patient list with session counts, clinician-only access |
| **PatientHistory** | `PatientHistory.tsx` | Browse past sessions with emotion trends |
| **CrisisReferral** | `CrisisReferral.tsx` | Emergency crisis resources, helpline numbers, auto-save session |
| **SeverityBanner** | `SeverityBanner.tsx` | Color-coded severity indicator bar (green/amber/red) |

---

#### 4.3.3 API Client (`web/frontend/src/api/client.ts`)

Centralized HTTP client that:
- Attaches JWT bearer tokens to all authenticated requests
- Points to `http://127.0.0.1:8000`
- Handles auth token storage in localStorage

---

#### 4.3.4 Custom Hooks

| Hook | Purpose |
|---|---|
| `useBot` | Manages bot conversation state (messages, loading, send/receive) |
| `useSession` | Manages session lifecycle (create, save, restore, clear) |

---

#### 4.3.5 Type Definitions (`web/frontend/src/types/index.ts`)

| Type | Key Fields |
|---|---|
| `Severity` | `'MILD' \| 'MODERATE' \| 'SEVERE'` |
| `SessionStatus` | `'awaiting_routing' \| 'active' \| 'escalated' \| 'completed'` |
| `RouteType` | `'self_help' \| 'psychologist' \| 'crisis_referral'` |
| `AnalysisResult` | Per-modality emotion details + fused emotion + severity |
| `Message` | Chat message with optional analysis attachment |
| `CrisisResource` | Helpline contact information |

---

### 4.4 Database Layer

#### 4.4.1 Database Configuration

| Property | Value |
|---|---|
| **Engine** | SQLite |
| **ORM** | SQLAlchemy |
| **File** | `web/backend/miro.db` |
| **Auto-create** | `init_db()` on startup |
| **Thread Safety** | `check_same_thread=False` |

---

#### 4.4.2 Schema Diagram

```mermaid
erDiagram
    users ||--o{ sessions : "has many"
    sessions ||--o{ session_analyses : "has many"

    users {
        int id PK
        string username UK
        string email UK
        string password_hash
        string role "patient | clinician"
        string full_name
        datetime created_at
    }

    sessions {
        int id PK
        int user_id FK
        datetime start_time
        datetime end_time
        string final_severity "MILD | MODERATE | SEVERE"
        string dominant_emotion
        float avg_valence
        float avg_confidence
        int turn_count
        text routing_reason
    }

    session_analyses {
        int id PK
        int session_id FK
        datetime timestamp
        string face_emotion
        float face_confidence
        string voice_emotion
        float voice_confidence
        string text_emotion
        float text_confidence
        string fused_emotion
        float fused_confidence
        float valence
        float arousal
        string severity
        text transcript
    }
```

---

## 5. Data Flow & Workflow

### 5.1 Complete Video Analysis Pipeline

```
User uploads video
       │
       ▼
┌──────────────────┐
│  Video Processor  │ Extract frames (OpenCV) + audio (moviepy)
└────┬────────┬────┘
     │        │
     │   ┌────▼─────┐
     │   │   STT    │ Audio → transcript (faster-whisper)
     │   └────┬─────┘
     │        │
     ▼        ▼
┌─────────────────────────────────────────┐
│          PARALLEL ANALYSIS              │
│                                         │
│  Face (MTCNN+ViT)  ──► ModalityResult  │
│  Voice (wav2vec2)   ──► ModalityResult  │
│  Text (DistilRoBERTa)──►ModalityResult  │
└───────────────┬─────────────────────────┘
                │
                ▼
        ┌──────────────┐
        │ Fusion Engine │ Safety check → OR-dominance → disagreement
        └──────┬───────┘
               │
               ▼
        ┌──────────────┐
        │ Trend Bridge  │ Compute slopes, baseline, deviation
        └──────┬───────┘
               │
               ▼
        ┌──────────────┐
        │   Router     │ → MILD / MODERATE / SEVERE
        └──────┬───────┘
               │
               ▼
        ┌──────────────┐
        │ LLM (MIRO)  │ Generate empathetic response
        └──────┬───────┘
               │
               ▼
          JSON Response → Frontend
```

### 5.2 User Journey

```
1. REGISTER / LOGIN  ──────────────────────────  Auth (JWT)
        │
2. START SESSION  ─────────────────────────────  Model status check
        │
3. UPLOAD VIDEO  ──────────────────────────────  Video → 3-modal analysis
        │
4. EMOTION ANALYST CHAT (Phase 1)  ────────────  MIRO references face/voice/text
        │                                         User can upload more videos
        │
5. FINISH & CLASSIFY  ─────────────────────────  Aggregate emotions → severity
        │
        ├── MILD → Self-Help Bot  ──────────────  Guided exercises, breathing
        ├── MODERATE → Psychologist Bot  ────────  CBT, reflective listening
        └── SEVERE → Crisis Referral  ──────────  Helpline numbers, auto-save
        │
6. SESSION SAVED TO DB  ───────────────────────  All analyses persisted
        │
7. VIEW HISTORY  ──────────────────────────────  Past sessions + emotion reports
```

---

## 6. ML Model Inventory

| Model | Purpose | Source | Size | Device | Load Time |
|---|---|---|---|---|---|
| **MTCNN** | Face detection | facenet-pytorch | ~2MB | GPU/CPU | ~2s |
| **ViT** | Face emotion classification | HuggingFace | ~340MB | GPU/CPU | ~5s |
| **wav2vec2-large-xlsr** | Voice emotion classification | HuggingFace | ~1.2GB | GPU/CPU | ~8s |
| **DistilRoBERTa** | Text emotion classification | j-hartmann/emotion-english-distilroberta-base | ~330MB | GPU/CPU | ~3s |
| **faster-whisper (tiny)** | Speech-to-text | OpenAI Whisper | ~75MB | GPU/CPU | ~2s |

**Total cold-start time:** ~20–30s (sequential loading required)

---

## 7. API Endpoint Reference

### Authentication
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/auth/register` | — | Register new user |
| `POST` | `/api/auth/login` | — | Login, get JWT |
| `GET` | `/api/auth/me` | JWT | Current user info |

### Core Analysis
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/multimodal/analyze-video` | — | Full video → 3-modal analysis + LLM response |
| `POST` | `/api/multimodal/turn` | — | Audio + optional video frame → emotion turn |
| `POST` | `/api/multimodal/turn-text` | — | Text-only emotion analysis turn |

### LLM Chat
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/llm/chat` | — | Chat with psychologist + emotion pipeline |
| `GET` | `/api/llm/status` | — | LLM service status + concurrency |

### Voice
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/voice/stt` | — | Speech-to-text (Whisper) |
| `POST` | `/api/voice/tts` | — | Text-to-speech (streaming MP3) |
| `GET` | `/api/voice/status` | — | STT/TTS availability |

### Sessions
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/sessions` | JWT | Save completed session |
| `GET` | `/api/sessions` | JWT | List user's sessions |
| `GET` | `/api/sessions/{id}` | JWT | Get session detail with analyses |

### Clinician
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/clinician/patients` | Clinician | List all patients |
| `GET` | `/api/clinician/patients/{id}/sessions` | Clinician | Patient's session history |

### System
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/` | — | API info |
| `GET` | `/health` | — | Health check |
| `GET` | `/api/models/status` | — | ML model loading status |

---

## 8. UI Screens & Navigation

### 8.1 Login & Registration Screen

```
┌──────────────────────────────────────────────┐
│                    MIRO                       │
│        Mental Health Support System           │
│                                               │
│  ┌──────────────────────────────────────────┐ │
│  │  Username: [___________________________] │ │
│  │  Password: [___________________________] │ │
│  │                                          │ │
│  │  [LOGIN]              [REGISTER]         │ │
│  │                                          │ │
│  │  Role: ○ Patient  ○ Clinician            │ │
│  │  Email: [______________________________] │ │
│  │  Full Name: [__________________________] │ │
│  └──────────────────────────────────────────┘ │
└──────────────────────────────────────────────┘
```

### 8.2 Session Start Screen

```
┌──────────────────────────────────────────────┐
│  Welcome, {username}           [Logout]       │
│                                               │
│  ┌──── Model Status ────────────────────────┐ │
│  │ Face: ✅ Ready   Voice: ✅ Ready          │ │
│  │ Text: ✅ Ready   STT:   ✅ Ready          │ │
│  │ All models loaded in 24.3s                │ │
│  └──────────────────────────────────────────┘ │
│                                               │
│  ┌──── Upload Video ────────────────────────┐ │
│  │                                          │ │
│  │      📹 Drag & drop or click to          │ │
│  │         select a video file              │ │
│  │                                          │ │
│  │         (.mp4, .webm, .avi, .mov)        │ │
│  └──────────────────────────────────────────┘ │
│                                               │
│  [View History]   [Clinician Dashboard]        │
└──────────────────────────────────────────────┘
```

### 8.3 Chat Interface (Phase 1)

```
┌──────────────────────────────────────────────┐
│  Session Active    [Upload Video] [Finish ▶] │
│─────────────────────────────────────────────│
│  ┌─── Severity: MILD ─── 🟢 ──────────────┐ │
│  └──────────────────────────────────────────┘ │
│                                               │
│  ┌─── Emotion Panel ────────────────────────┐ │
│  │ 😊 happiness (78%)  v=0.72  a=0.6        │ │
│  │ Face: happiness  Voice: neutral  Text: joy│ │
│  └──────────────────────────────────────────┘ │
│                                               │
│  ┌─── Chat ─────────────────────────────────┐ │
│  │ [MIRO] I noticed you seem to be feeling  │ │
│  │   happy from your expression, but there's│ │
│  │   a heaviness in your voice. Can you tell│ │
│  │   me more?                               │ │
│  │                                          │ │
│  │ [You] I'm trying to stay positive but... │ │
│  │                                          │ │
│  │ [MIRO] That takes real strength. What's  │ │
│  │   been weighing on you beneath that      │ │
│  │   positive exterior?                     │ │
│  └──────────────────────────────────────────┘ │
│  ┌──────────────────────────────┐             │
│  │  Type a message...    [Send] │             │
│  └──────────────────────────────┘             │
└──────────────────────────────────────────────┘
```

### 8.4 Classification & Routing (Phase 2)

```
┌──────────────────────────────────────────────┐
│           Session Assessment                  │
│                                               │
│   Final Severity: ████ MODERATE ████          │
│                                               │
│   Dominant Emotion: 😢 sadness               │
│   Avg. Valence: -0.42                         │
│   Confidence: 0.76                            │
│   Turns Analyzed: 4                           │
│                                               │
│   Routing Reason: "Negative trend detected    │
│   over session. Valence below threshold."     │
│                                               │
│   ┌────────────────────────────────────────┐  │
│   │ [Talk to Psychologist]  [View Report]  │  │
│   └────────────────────────────────────────┘  │
└──────────────────────────────────────────────┘
```

### 8.5 Emotion Report

```
┌──────────────────────────────────────────────┐
│              Emotion Report                   │
│                                               │
│  ┌──── Per-Modality Breakdown ──────────────┐ │
│  │  🎭 Face:  sadness  (82% conf)          │ │
│  │  🎤 Voice: neutral  (64% conf)          │ │
│  │  📝 Text:  sadness  (91% conf)          │ │
│  │                                          │ │
│  │  🔗 Fused: sadness  (87% conf)          │ │
│  │  Valence: -0.65   Arousal: 0.38          │ │
│  └──────────────────────────────────────────┘ │
│                                               │
│  ┌──── Analysis History ────────────────────┐ │
│  │  Turn 1: happiness → Turn 2: neutral →   │ │
│  │  Turn 3: sadness   → Turn 4: sadness     │ │
│  └──────────────────────────────────────────┘ │
│                                               │
│  [Back to Session]  [Start New Session]       │
└──────────────────────────────────────────────┘
```

### 8.6 Navigation Flow

```mermaid
flowchart LR
    A["Login/Register"] --> B["Session Start"]
    B --> C["Video Upload + Analysis"]
    C --> D["Emotion Analyst Chat"]
    D --> C
    D --> E["Finish & Classify"]
    E --> F{"Severity?"}
    F -->|MILD| G["Self-Help"]
    F -->|MODERATE| H["Psychologist"]
    F -->|SEVERE| I["Crisis Referral"]
    G --> B
    H --> B
    I --> B
    B --> J["View History"]
    B --> K["Clinician Dashboard"]
    K --> L["Patient Sessions"]
```

---

## 9. Security & Safety Architecture

### 9.1 Authentication Security
- **Passwords** hashed with **bcrypt** (auto-salted)
- **JWT tokens** with HS256, 24-hour expiry
- Role-based access control (`patient` / `clinician`)

### 9.2 Mental Health Safety Layers

MIRO implements a **three-layer safety architecture**:

| Layer | Location | Method | Response Time |
|---|---|---|---|
| **L1: Crisis Keywords** | `text_emotion.py` | Deterministic regex | < 1ms |
| **L2: Model Distress** | `text_emotion.py` | Model probability thresholds | ~100ms |
| **L3: Fusion Override** | `fusion_engine.py` | Safety flag propagation | < 1ms |

When any safety layer triggers:
1. Severity is forced to `SEVERE`
2. All fusion strategy logic is bypassed
3. User receives crisis response with helpline numbers
4. Session is auto-saved to database

### 9.3 Crisis Resources
- **DISHA (Kerala):** 1056 (24/7)
- **iCall:** 9152987821

---

## 10. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | React 18 + TypeScript | UI framework |
| **Build Tool** | Vite | Dev server + HMR |
| **Backend** | FastAPI + Uvicorn | HTTP API server |
| **Database** | SQLite + SQLAlchemy | Persistent storage |
| **Face Detection** | MTCNN (facenet-pytorch) | Face bounding boxes |
| **Face Emotion** | ViT (HuggingFace transformers) | 7-class emotion |
| **Voice Emotion** | wav2vec2-large-xlsr | 7-class audio emotion |
| **Text Emotion** | DistilRoBERTa | 7-class text emotion |
| **STT** | faster-whisper | Speech to text |
| **TTS** | edge-tts | Text to speech (streaming) |
| **LLM** | OpenRouter (stepfun/step-3.5-flash) | Conversational AI |
| **GPU Framework** | PyTorch + CUDA | ML inference |
| **Auth** | JWT + bcrypt | Authentication |
| **HTTP Client** | httpx (async) | LLM API calls |
| **Video Processing** | OpenCV + moviepy | Frame/audio extraction |

---

> **Document Version:** 2.0.0  
> **Last Updated:** March 2026  
> **Project:** MIRO — Mental Health Severity Routing System
