/**
 * Main App Component — Two-Phase Multimodal System
 *
 * Phase 1: Video upload → 3-modality analysis → Emotion Analyst conversation
 * Phase 2: Classification → Route to Self-Help / Psychologist / Crisis
 */

import React, { useState, useEffect, useCallback, useRef } from 'react';
import type { Message, AnalysisResult, Severity } from './types';
import { SessionStart } from './components/SessionStart';
import { ChatInterface } from './components/ChatInterface';
import { CrisisReferral } from './components/CrisisReferral';
import { EmotionReport } from './components/EmotionReport';
import { LoginPage } from './components/LoginPage';
import { PatientHistory } from './components/PatientHistory';
import { ClinicianDashboard } from './components/ClinicianDashboard';

const API_BASE = 'http://127.0.0.1:8000';

interface AuthUser {
    id: number; username: string; email: string;
    role: string; full_name: string;
}

// Phase 1: emotion analysis conversation
// Phase 2: post-classification → routed support
type AppState =
    | 'upload'          // Initial video upload
    | 'analyzing'       // Phase 1: analyzing emotions via video + conversation
    | 'classification'  // Show classification result + route options
    | 'self_help'       // Phase 2 route: MILD
    | 'psychologist'    // Phase 2 route: MODERATE
    | 'crisis';         // Phase 2 route: SEVERE / crisis detected

interface ChatHistoryItem {
    role: 'user' | 'assistant';
    content: string;
}

interface EmotionState {
    dominant_emotion: string;
    severity: string;
    confidence: number;
    valence: number;
    arousal: number;
    routing_reason: string;
}

const EMOTION_EMOJI: Record<string, string> = {
    happiness: '😊', happy: '😊', neutral: '😐', sadness: '😢', sad: '😢',
    anger: '😠', angry: '😠', fear: '😰', disgust: '🤢', surprise: '😲',
};

const SEVERITY_COLORS: Record<string, string> = {
    MILD: '#10B981', MODERATE: '#F59E0B', SEVERE: '#EF4444',
};

// ─── Self-Help Exercises ────────────────────────────────────────────────
const EXERCISES: Record<string, string> = {
    breathing: `🧘 **Box Breathing Exercise**\n\n1️⃣ BREATHE IN for 4 seconds\n2️⃣ HOLD for 4 seconds\n3️⃣ BREATHE OUT for 4 seconds\n4️⃣ HOLD for 4 seconds\n\nRepeat 3-4 times.\n\n---\nType: A (Breathing) · B (Grounding) · C (Muscle Relaxation) · E (Done!)`,
    grounding: `🌱 **5-4-3-2-1 Grounding**\n\n5️⃣ SEE - 5 things you see\n4️⃣ TOUCH - 4 things you feel\n3️⃣ HEAR - 3 sounds\n2️⃣ SMELL - 2 smells\n1️⃣ TASTE - 1 taste\n\nYou are here. You are safe. 💚\n\n---\nType: A (Breathing) · B (Grounding) · C (Muscle Relaxation) · E (Done!)`,
    muscle: `💪 **Progressive Muscle Relaxation**\n\n🤛 HANDS - Squeeze 5s, release\n💪 ARMS - Tense 5s, release\n🤷 SHOULDERS - Raise 5s, drop\n😣 FACE - Scrunch 5s, smooth\n🧍 WHOLE BODY - Tense, LET GO\n\n---\nType: A (Breathing) · B (Grounding) · C (Muscle Relaxation) · E (Done!)`,
};

function App() {
    // ─── Auth State ──────────────────────────────────────────────────
    const [authToken, setAuthToken] = useState<string | null>(() => localStorage.getItem('miro_token'));
    const [authUser, setAuthUser] = useState<AuthUser | null>(() => {
        const stored = localStorage.getItem('miro_user');
        return stored ? JSON.parse(stored) : null;
    });
    const [inSession, setInSession] = useState(false);

    // ─── Theme State ─────────────────────────────────────────────────
    const [isDarkMode, setIsDarkMode] = useState(() => {
        return localStorage.getItem('miro_theme') === 'dark';
    });

    useEffect(() => {
        if (isDarkMode) {
            document.documentElement.classList.add('dark');
            localStorage.setItem('miro_theme', 'dark');
            document.body.style.backgroundColor = '#111827';
        } else {
            document.documentElement.classList.remove('dark');
            localStorage.setItem('miro_theme', 'light');
            document.body.style.backgroundColor = '#F9FAFB';
        }
    }, [isDarkMode]);

    // ─── Session State ──────────────────────────────────────────────
    const [appState, setAppState] = useState<AppState>('upload');
    const [messages, setMessages] = useState<Message[]>([]);
    const [chatHistory, setChatHistory] = useState<ChatHistoryItem[]>([]);
    const [loading, setLoading] = useState(false);
    const [emotion, setEmotion] = useState<EmotionState | null>(null);
    const [turnCount, setTurnCount] = useState(0);
    const [classifiedSeverity, setClassifiedSeverity] = useState<Severity | null>(null);
    const [emotionHistory, setEmotionHistory] = useState<EmotionState[]>([]);
    // For Phase 2 psychologist: separate messages & history
    const [psychMessages, setPsychMessages] = useState<Message[]>([]);
    const [psychHistory, setPsychHistory] = useState<ChatHistoryItem[]>([]);
    // Fusion summary to pass as context
    const [fusionSummary, setFusionSummary] = useState('');
    // Report panel
    const [showReport, setShowReport] = useState(false);
    const [analysisHistory, setAnalysisHistory] = useState<AnalysisResult[]>([]);
    // Crisis flag (shown as banner instead of immediate redirect)
    const [crisisFlag, setCrisisFlag] = useState(false);

    // Auto-assessment
    const [autoAssess, setAutoAssess] = useState(true);
    const [autoFinishPending, setAutoFinishPending] = useState(false);

    // ─── Auth Handlers ──────────────────────────────────────────────
    const handleLogin = (token: string, user: AuthUser) => {
        setAuthToken(token);
        setAuthUser(user);
        localStorage.setItem('miro_token', token);
        localStorage.setItem('miro_user', JSON.stringify(user));
    };

    const handleLogout = () => {
        setAuthToken(null);
        setAuthUser(null);
        localStorage.removeItem('miro_token');
        localStorage.removeItem('miro_user');
        setInSession(false);
        handleBack();
    };

    const startNewSession = () => {
        // Reset session state WITHOUT setting inSession=false
        setAppState('upload');
        setMessages([]);
        setChatHistory([]);
        setEmotion(null);
        setTurnCount(0);
        setClassifiedSeverity(null);
        setEmotionHistory([]);
        setPsychMessages([]);
        setPsychHistory([]);
        setFusionSummary('');
        setShowReport(false);
        setAnalysisHistory([]);
        setCrisisFlag(false);
        // Keep inSession = true so we stay in the session flow
        setInSession(true);
        // Reset backend emotional history + fusion EMA so previous sessions don't bleed in
        fetch(`/api/session/reset`, { method: 'POST' }).catch(() => {});
    };

    const makeMsg = useCallback((sender: 'user' | 'bot' | 'system', text: string, analysis?: AnalysisResult): Message => ({
        id: `${Date.now()}-${Math.random()}`,
        sender,
        text,
        timestamp: new Date(),
        analysis,
    }), []);

    // ════════════════════════════════════════════════════════════════
    // PHASE 1: Emotion Analysis
    // ════════════════════════════════════════════════════════════════

    const handleVideoAnalyzed = (result: any) => {
        console.log('Video analysis result:', result);
        const emotionData: EmotionState = result.emotion;
        setEmotion(emotionData);
        setEmotionHistory([emotionData]);

        if (result.is_crisis) { setCrisisFlag(true); }

        setAppState('analyzing');
        setMessages([]);
        setChatHistory([]);
        setTurnCount(1);

        const analysis: AnalysisResult = buildAnalysisResult(result);
        setAnalysisHistory([analysis]);

        setMessages([makeMsg('user', '📹 Video uploaded')]);

        setTimeout(() => {
            const response = result.initial_response ||
                buildFallbackResponse(result.modalities, emotionData);
            setMessages(prev => [...prev, makeMsg('bot', response, analysis)]);
            setChatHistory([{ role: 'assistant', content: response }]);
        }, 300);
    };

    const handleVideoMessage = async (file: File) => {
        setMessages(prev => [...prev, makeMsg('user', `📹 Video: ${file.name}`)]);
        setLoading(true);
        setTurnCount(prev => prev + 1);

        try {
            const formData = new FormData();
            formData.append('video', file);
            const response = await fetch('/api/multimodal/analyze-video', { method: 'POST', body: formData });
            if (!response.ok) throw new Error(`API error: ${response.status}`);
            const data = await response.json();

            const emotionData: EmotionState = data.emotion;
            setEmotion(emotionData);
            setEmotionHistory(prev => [...prev, emotionData]);

            if (data.is_crisis) {
                setCrisisFlag(true);
            }

            const analysis = buildAnalysisResult(data);
            setAnalysisHistory(prev => [...prev, analysis]);
            let botResponse = data.initial_response?.trim() || buildFallbackResponse(data.modalities, emotionData);

            let isReady = false;
            const readyPattern = /\*{0,2}\[?READY[_ ]FOR[_ ]ASSESSMENT\]?\*{0,2}[.!]?/gi;
            const cleaned = botResponse.replace(readyPattern, '').trim();
            if (cleaned !== botResponse.trim()) {
                botResponse = cleaned;
                isReady = true;
            }

            setMessages(prev => [...prev, makeMsg('bot', botResponse, analysis)]);
            setChatHistory(prev => [
                ...prev,
                { role: 'user', content: `[Video: ${data.transcript || 'no speech'}]` },
                { role: 'assistant', content: botResponse },
            ]);

            if (isReady) setAutoFinishPending(true);
        } catch (err) {
            console.error('Video error:', err);
            setMessages(prev => [...prev, makeMsg('bot', 'I had trouble processing that video. Could you try again?')]);
        } finally {
            setLoading(false);
        }
    };

    const handleAnalystChat = async (text: string) => {
        setMessages(prev => [...prev, makeMsg('user', text)]);
        setLoading(true);
        setTurnCount(prev => prev + 1);

        const newHistory = [...chatHistory, { role: 'user' as const, content: text }];
        setChatHistory(newHistory);

        try {
            const emotionCtx = emotion
                ? `[Multimodal context: ${emotion.dominant_emotion}, valence=${emotion.valence}, arousal=${emotion.arousal}] `
                : '';
            const response = await fetch('/api/llm/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: emotionCtx + text, history: chatHistory.slice(-6) }),
            });
            if (!response.ok) throw new Error(`API: ${response.status}`);
            const data = await response.json();

            if (data.emotion) {
                let updatedEmotion = data.emotion;
                if (emotion) {
                    // Blend: 70% previous (video anchor), 30% new (text chat nudge)
                    let blendedValence = (emotion.valence * 0.7) + (data.emotion.valence * 0.3);
                    let blendedArousal = (emotion.arousal * 0.7) + (data.emotion.arousal * 0.3);
                    
                    if (data.is_crisis) {
                        blendedValence = -1.0;
                    }

                    updatedEmotion = {
                        ...data.emotion,
                        valence: Number(blendedValence.toFixed(2)),
                        arousal: Number(blendedArousal.toFixed(2))
                    };
                }
                setEmotion(updatedEmotion);
                setEmotionHistory(prev => [...prev, updatedEmotion]);

                // Also push a synthesized AnalysisResult so the Report updates visually
                const synthesizedAnalysis: AnalysisResult = {
                    timestamp: new Date().toISOString(),
                    fused_emotion: updatedEmotion.dominant_emotion,
                    fused_confidence: updatedEmotion.confidence,
                    valence: updatedEmotion.valence,
                    arousal: updatedEmotion.arousal,
                    severity: updatedEmotion.severity as Severity,
                    is_crisis: data.is_crisis || false,
                    transcript: text,
                    text: {
                        emotion: data.emotion.dominant_emotion,
                        confidence: data.emotion.confidence
                    }
                };
                setAnalysisHistory(prev => [...prev, synthesizedAnalysis]);
            }

            let botResponse = data.response?.trim() || "[⚠️ No response received from the AI assistant. Please try again.]";
            let isReady = false;

            const readyPattern2 = /\*{0,2}\[?READY[_ ]FOR[_ ]ASSESSMENT\]?\*{0,2}[.!]?/gi;
            const cleaned2 = botResponse.replace(readyPattern2, '').trim();
            if (cleaned2 !== botResponse.trim()) {
                botResponse = cleaned2;
                isReady = true;
            }

            // Strip [CRISIS_DETECTED] marker (defense-in-depth, backend should also strip it)
            botResponse = botResponse.replace(/\s*\[CRISIS_DETECTED\]\s*/gi, '').trim();

            if (data.is_crisis) {
                setCrisisFlag(true);
            }

            setMessages(prev => [...prev, makeMsg('bot', botResponse)]);
            setChatHistory([...newHistory, { role: 'assistant', content: botResponse }]);

            if (isReady) setAutoFinishPending(true);
        } catch {
            setMessages(prev => [...prev, makeMsg('bot', "[⚠️ Connection to the AI assistant failed. Please check your internet connection and try again.]")]);
        } finally {
            setLoading(false);
        }
    };

    // ─── Finish & Classify ──────────────────────────────────────────
    const handleFinishSession = () => {
        if (!emotion || emotionHistory.length === 0) return;

        const finalSeverity = emotion.severity as Severity;
        setClassifiedSeverity(finalSeverity);

        // Build fusion summary for context
        const avgValence = emotionHistory.reduce((s, e) => s + e.valence, 0) / emotionHistory.length;
        const uniqueEmotions = [...new Set(emotionHistory.map(e => e.dominant_emotion))];
        const summary = (
            `Multimodal emotion analysis summary: ${turnCount} sessions analyzed. ` +
            `Emotions detected: ${uniqueEmotions.join(', ')}. ` +
            `Average valence: ${avgValence.toFixed(2)}. ` +
            `Final severity classification: ${finalSeverity}. ` +
            `Most recent emotion: ${emotion.dominant_emotion} (confidence: ${emotion.confidence}, ` +
            `valence: ${emotion.valence}, arousal: ${emotion.arousal}). ` +
            `Routing reason: ${emotion.routing_reason}`
        );
        setFusionSummary(summary);

        // Auto-save session to database
        saveSessionToDb(crisisFlag ? 'SEVERE' : finalSeverity);

        if (crisisFlag || finalSeverity === 'SEVERE') {
            setAppState('crisis');
        } else {
            setAppState('classification');
        }
    };

    // Auto-finish effect mechanism for LLM-driven routing 
    const finishSessionRef = useRef(handleFinishSession);
    useEffect(() => { finishSessionRef.current = handleFinishSession; }, [handleFinishSession]);

    useEffect(() => {
        if (autoFinishPending && autoAssess) {
            // Give 5 seconds for user to read/listen to the bot's closing message before redirecting
            const timer = setTimeout(() => {
                finishSessionRef.current();
                setAutoFinishPending(false);
            }, 6000);
            return () => clearTimeout(timer);
        } else if (autoFinishPending && !autoAssess) {
            setAutoFinishPending(false);
        }
    }, [autoFinishPending, autoAssess]);

    // ════════════════════════════════════════════════════════════════
    // PHASE 2: Post-Classification Support
    // ════════════════════════════════════════════════════════════════

    const startSelfHelp = () => {
        setAppState('self_help');
        const ctx = buildRoutingContext();
        let intro = `Hi there! During our conversation, I noticed you were feeling ${ctx.emotionSummary}.`;
        if (ctx.conversationSnippet) {
            intro += ` You shared about "${ctx.conversationSnippet}".`;
        }
        intro += `\n\nYour emotional state seems manageable with some self-care, so I'd like to guide you through a few exercises that can help you feel better.`;
        intro += `\n\nWhich would you like to try?\n\nA - Box Breathing (2 min)\nB - 5-4-3-2-1 Grounding (3 min)\nC - Muscle Relaxation (3 min)\n\nType A, B, or C!`;
        const initialMsg = makeMsg('bot', intro);
        setPsychMessages([initialMsg]);
    };

    const startPsychologist = async () => {
        setAppState('psychologist');
        setPsychHistory([]);
        setPsychMessages([]);
        setLoading(true);

        const ctx = buildRoutingContext();
        // Hidden context prompt instructing the LLM to generate a dynamic greeting
        const initialContext = `[SYSTEM INSTRUCTION: The user has just transitioned to the Supportive Listener phase after an emotion analysis session. Analysis detected signs of ${ctx.emotionSummary}. They previously said: "${ctx.conversationSnippet || 'nothing specific'}". As Miro, generate a warm, empathetic opening message (2-3 sentences max) introducing yourself, naturally acknowledging their feelings from the earlier analysis, and asking what's on their mind right now. Do not include this system prompt in your response.]`;

        try {
            const response = await fetch('/api/llm/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    message: initialContext,
                    history: [],
                }),
            });

            if (!response.ok) throw new Error(`API: ${response.status}`);
            const data = await response.json();

            let botResponse = data.response?.trim() || `Hello, I'm Miro. I'm here to listen and support you. How are you feeling right now?`;
            
            // Strip any crisis marker just in case
            botResponse = botResponse.replace(/\s*\[CRISIS_DETECTED\]\s*/gi, '').trim();

            setPsychMessages([makeMsg('bot', botResponse)]);
            // Save only the assistant's response to history, not the initial hidden prompt, so the user's first real message is the next turn
            setPsychHistory([{ role: 'assistant', content: botResponse }]);
        } catch {
            // Fallback if API fails
            const fallback = `Hello, I'm Miro. I'm here to listen and support you. From our earlier conversation, I sensed you were feeling ${ctx.emotionSummary}. This is a safe space—how are you feeling right now?`;
            setPsychMessages([makeMsg('bot', fallback)]);
            setPsychHistory([{ role: 'assistant', content: fallback }]);
        } finally {
            setLoading(false);
        }
    };

    const handleSelfHelpMessage = async (text: string) => {
        const input = text.toLowerCase().trim();
        setPsychMessages(prev => [...prev, makeMsg('user', text)]);

        if (input.includes('suicide') || input.includes('kill myself') || input.includes('end my life')) {
            setCrisisFlag(true);
            setTimeout(() => {
                setPsychMessages(prev => [...prev, makeMsg('bot',
                    "I hear you, and I'm concerned about what you shared. Your safety matters. " +
                    "Crisis support is available — please see the banner above. " +
                    "I'm still here if you want to continue talking. 💚"
                )]);
            }, 500);
            return;
        }

        setTimeout(() => {
            let response: string;
            if (input === 'a' || input.includes('breathing')) response = EXERCISES.breathing;
            else if (input === 'b' || input.includes('grounding')) response = EXERCISES.grounding;
            else if (input === 'c' || input.includes('muscle')) response = EXERCISES.muscle;
            else if (input === 'e' || input.includes('done') || input.includes('better'))
                response = "I'm glad you're feeling better! 💚\n\nRemember, you can come back anytime. Take care!";
            else
                response = "Please choose an option:\n\n🅰️ Breathing · 🅱️ Grounding · 🅲️ Muscle Relaxation · E (Done!)";
            setPsychMessages(prev => [...prev, makeMsg('bot', response)]);
        }, 500);
    };

    const handlePsychMessage = async (text: string) => {
        setPsychMessages(prev => [...prev, makeMsg('user', text)]);
        setLoading(true);

        const newHistory = [...psychHistory, { role: 'user' as const, content: text }];
        setPsychHistory(newHistory);

        try {
            // Include fusion summary as context for the psychologist
            const contextPrefix = fusionSummary
                ? `[Background context from multimodal emotion analysis: ${fusionSummary}] `
                : '';

            const response = await fetch('/api/llm/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    message: contextPrefix + text,
                    history: psychHistory.slice(-6),
                }),
            });

            if (!response.ok) throw new Error(`API: ${response.status}`);
            const data = await response.json();

            let botResponse = data.response?.trim() || "[⚠️ No response received from the AI assistant. Please try again.]";

            // Strip [CRISIS_DETECTED] marker before displaying
            botResponse = botResponse.replace(/\s*\[CRISIS_DETECTED\]\s*/gi, '').trim();

            if (data.is_crisis) {
                setCrisisFlag(true);
            }

            setPsychMessages(prev => [...prev, makeMsg('bot', botResponse)]);
            setPsychHistory([...newHistory, { role: 'assistant', content: botResponse }]);
        } catch {
            setPsychMessages(prev => [...prev, makeMsg('bot', "[⚠️ Connection to the AI assistant failed. Please check your internet connection and try again.]")]);
        } finally {
            setLoading(false);
        }
    };

    // ─── Reset ──────────────────────────────────────────────────────
    const handleBack = () => {
        setAppState('upload');
        setMessages([]);
        setChatHistory([]);
        setEmotion(null);
        setTurnCount(0);
        setClassifiedSeverity(null);
        setEmotionHistory([]);
        setPsychMessages([]);
        setPsychHistory([]);
        setFusionSummary('');
        setShowReport(false);
        setAnalysisHistory([]);
        setCrisisFlag(false);
        setInSession(false); // Return to patient history
        // Reset backend emotional history + fusion EMA
        fetch(`/api/session/reset`, { method: 'POST' }).catch(() => {});
    };

    // Auto-save helper (used by crisis page too)
    const saveSessionToDb = (severity: string) => {
        if (!authToken) {
            console.warn('Session save skipped: no auth token');
            return;
        }

        const avgValence = emotionHistory.length > 0
            ? emotionHistory.reduce((s, e) => s + e.valence, 0) / emotionHistory.length : 0;
        const avgConfidence = emotionHistory.length > 0
            ? emotionHistory.reduce((s, e) => s + e.confidence, 0) / emotionHistory.length : 0;

        // Build analyses array — use real history if available, otherwise synthesize from emotion state
        let analyses = analysisHistory.map(a => ({
            face_emotion: a.face?.emotion || null, face_confidence: a.face?.confidence || null,
            voice_emotion: a.voice?.emotion || null, voice_confidence: a.voice?.confidence || null,
            text_emotion: a.text?.emotion || null, text_confidence: a.text?.confidence || null,
            fused_emotion: a.fused_emotion || null, fused_confidence: a.fused_confidence || null,
            valence: a.valence || null, arousal: a.arousal || null,
            severity: a.severity || null, transcript: a.transcript || null,
        }));

        // If no analyses but we have emotion data, create a minimal entry so the session still saves
        if (analyses.length === 0 && emotion) {
            analyses = [{
                face_emotion: null, face_confidence: null,
                voice_emotion: null, voice_confidence: null,
                text_emotion: emotion.dominant_emotion, text_confidence: emotion.confidence,
                fused_emotion: emotion.dominant_emotion, fused_confidence: emotion.confidence,
                valence: emotion.valence, arousal: emotion.arousal,
                severity: severity, transcript: null,
            }];
        }

        if (analyses.length === 0) {
            console.warn('Session save skipped: no analysis data and no emotion state');
            return;
        }

        console.log(`Saving session: severity=${severity}, analyses=${analyses.length}, token=${authToken?.slice(0, 10)}...`);

        fetch(`/api/sessions`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${authToken}` },
            body: JSON.stringify({
                final_severity: severity,
                dominant_emotion: emotion?.dominant_emotion || 'unknown',
                avg_valence: avgValence,
                avg_confidence: avgConfidence,
                turn_count: turnCount,
                routing_reason: (crisisFlag ? '[CRISIS FLAGGED] ' : '') + (emotion?.routing_reason || ''),
                chat_transcript: JSON.stringify(chatHistory),
                analyses,
            }),
        }).then(async r => {
            const data = await r.json();
            if (r.ok) {
                console.log('✅ Session saved:', data);
            } else {
                console.error('❌ Session save failed:', r.status, data);
            }
        }).catch(e => console.error('❌ Session save network error:', e));
    };

    // ─── Helpers ────────────────────────────────────────────────────
    const buildAnalysisResult = (result: any): AnalysisResult => ({
        face: result.modalities.face,
        voice: result.modalities.voice,
        text: result.modalities.text,
        fused_emotion: result.emotion.dominant_emotion,
        fused_confidence: result.emotion.confidence,
        valence: result.emotion.valence,
        arousal: result.emotion.arousal,
        severity: result.emotion.severity,
        transcript: result.transcript || '',
    });

    const buildFallbackResponse = (mods: any, em: EmotionState): string => {
        const parts = [];
        if (mods.face && !mods.face.error) parts.push(`your facial expression suggests **${mods.face.emotion}**`);
        if (mods.voice && !mods.voice.error) parts.push(`your voice tone conveys **${mods.voice.emotion}**`);
        if (mods.text && !mods.text.error) parts.push(`your words reflect **${mods.text.emotion}**`);
        const detail = parts.length > 0 ? parts.join(', ') : `you're feeling ${em.dominant_emotion}`;
        return `From my analysis, ${detail}. I'm here to understand. Can you tell me more?`;
    };

    /**
     * Build a context-aware routing summary from the session data.
     * Used to personalize the intro text on Self-Help, Psychologist, and Crisis pages.
     */
    const buildRoutingContext = (): { emotionSummary: string; conversationSnippet: string; routingExplanation: string } => {
        // 1. Emotion summary — plain text, no emojis or numbers
        const uniqueEmotions = [...new Set(emotionHistory.map(e => e.dominant_emotion))];
        const emotionSummary = uniqueEmotions.length > 0
            ? uniqueEmotions.join(' and ')
            : 'neutral';

        // 2. Conversation snippet — last meaningful user message
        const userMessages = chatHistory
            .filter(m => m.role === 'user' && !m.content.startsWith('📹'))
            .map(m => m.content.replace(/\[Multimodal context:.*?\]\s*/g, '').replace(/\[Video:.*?\]/g, '').trim())
            .filter(m => m.length > 0);
        const lastUserMsg = userMessages.length > 0 ? userMessages[userMessages.length - 1] : '';
        const conversationSnippet = lastUserMsg.length > 100
            ? lastUserMsg.slice(0, 100) + '...'
            : lastUserMsg;

        // 3. Routing explanation — strip technical jargon
        let routingExplanation = emotion?.routing_reason || '';
        // Clean up technical patterns like "(2 obs)" or "(v=-0.57)"
        routingExplanation = routingExplanation
            .replace(/\(\d+ obs\)\.?/g, '')
            .replace(/\(v=[-\d.]+\)\.?/g, '')
            .replace(/\(a=[-\d.]+\)\.?/g, '')
            .replace(/\s+/g, ' ')
            .trim();

        return { emotionSummary, conversationSnippet, routingExplanation };
    };

    // ════════════════════════════════════════════════════════════════
    // RENDER
    // ════════════════════════════════════════════════════════════════

    const renderContent = () => {
        switch (appState) {
            case 'upload':
                return <SessionStart onVideoAnalyzed={handleVideoAnalyzed} onBack={handleBack} loading={loading} />;

            // Phase 1: Emotion Analysis
            case 'analyzing':
                return (
                    <>
                        {crisisFlag && (
                            <div style={styles.crisisBanner}>
                                ⚠️ <strong>Crisis language detected.</strong> If you're in distress, help is available — <strong>988 Suicide & Crisis Lifeline</strong> (call/text 988).
                                This has been flagged in your session report.
                            </div>
                        )}
                        <div style={styles.header}>
                            <button onClick={handleBack} style={styles.backButton}>← Start Over</button>
                            <span style={styles.sessionInfo}>
                                {EMOTION_EMOJI[emotion?.dominant_emotion || ''] || '🔵'}{' '}
                                {turnCount} analysis{turnCount !== 1 ? 'es' : ''}
                                {crisisFlag && ' ⚠️'}
                            </span>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                                <label style={{ fontSize: '13px', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                                    <input
                                        type="checkbox"
                                        checked={autoAssess}
                                        onChange={e => setAutoAssess(e.target.checked)}
                                        style={{ accentColor: '#4F46E5', width: '16px', height: '16px' }}
                                    />
                                    Auto-Assess
                                </label>
                                <button onClick={() => setShowReport(true)} style={styles.reportButton} disabled={analysisHistory.length === 0}>
                                    📊 Report
                                </button>
                                <button onClick={handleFinishSession} style={styles.finishButton} disabled={turnCount < 1}>
                                    Finish {'→'}
                                </button>
                            </div>
                        </div>
                        <ChatInterface
                            messages={messages}
                            onSendMessage={handleAnalystChat}
                            onSendVideo={handleVideoMessage}
                            loading={loading}
                            botName="MIRO Emotion Analyst 🔍"
                            placeholder="Upload a 🎥 video or type a message..."
                        />
                    </>
                );

            // Classification Result + Route Selection
            case 'classification':
                return (
                    <div style={styles.classContainer}>
                        <div style={styles.classCard}>
                            <h2 style={styles.classTitle}>Assessment Complete</h2>
                            <div style={{
                                ...styles.severityBadge,
                                backgroundColor: SEVERITY_COLORS[classifiedSeverity || 'MILD'],
                            }}>
                                {classifiedSeverity}
                            </div>
                            <p style={styles.classDesc}>
                                {classifiedSeverity === 'MILD' && (
                                    <>During your session, we noticed feelings of {[...new Set(emotionHistory.map(e => e.dominant_emotion))].join(' and ')}.
                                    Your emotional state appears manageable. We recommend some self-care exercises to help you feel better.</>
                                )}
                                {classifiedSeverity === 'MODERATE' && (
                                    <>During your session, we noticed feelings of {[...new Set(emotionHistory.map(e => e.dominant_emotion))].join(' and ')}.
                                    It seems like you're going through some emotional challenges. We recommend talking with our supportive listener to explore your feelings.</>
                                )}
                            </p>
                            <div style={styles.classStats}>
                                <div style={styles.statItem}>
                                    <span style={styles.statValue}>{turnCount}</span>
                                    <span style={styles.statLabel}>Analyses</span>
                                </div>
                                <div style={styles.statItem}>
                                    <span style={styles.statValue}>
                                        {(emotionHistory.reduce((s, e) => s + e.valence, 0) / emotionHistory.length).toFixed(2)}
                                    </span>
                                    <span style={styles.statLabel}>Avg Valence</span>
                                </div>
                            </div>
                            <div style={styles.routeButtons}>
                                {classifiedSeverity === 'MILD' && (
                                    <button onClick={startSelfHelp} style={styles.routeBtn}>
                                        🧘 Start Self-Help Exercises
                                    </button>
                                )}
                                {classifiedSeverity === 'MODERATE' && (
                                    <button onClick={startPsychologist} style={styles.routeBtn}>
                                        💬 Talk to Supportive Listener
                                    </button>
                                )}
                            </div>
                            <button onClick={handleBack} style={{ ...styles.backButton, marginTop: '16px' }}>
                                ← New Session
                            </button>
                        </div>
                    </div>
                );

            // Phase 2: Self-Help
            case 'self_help':
                return (
                    <>
                        {crisisFlag && (
                            <div style={styles.crisisBanner}>
                                ⚠️ <strong>Crisis language detected.</strong> If you're in distress, help is available — <strong>988 Suicide & Crisis Lifeline</strong> (call/text 988).
                                <button onClick={() => { saveSessionToDb('SEVERE'); setAppState('crisis'); }} style={{ ...styles.backButton, marginLeft: '12px', fontSize: '12px', padding: '4px 10px', color: '#991B1B', borderColor: '#FECACA' }}>
                                    Go to Crisis Support →
                                </button>
                            </div>
                        )}
                        <div style={styles.header}>
                            <button onClick={handleBack} style={styles.backButton}>← New Session</button>
                            <div style={{ ...styles.severityBadge, backgroundColor: crisisFlag ? SEVERITY_COLORS.SEVERE : SEVERITY_COLORS.MILD, fontSize: '12px', padding: '4px 14px' }}>
                                {crisisFlag ? 'SEVERE' : 'MILD'}
                            </div>
                        </div>
                        <ChatInterface
                            messages={psychMessages}
                            onSendMessage={handleSelfHelpMessage}
                            loading={false}
                            botName="Self-Help Assistant 🧘"
                            placeholder="Type A, B, C or your response..."
                        />
                    </>
                );

            // Phase 2: Psychologist
            case 'psychologist':
                return (
                    <>
                        {crisisFlag && (
                            <div style={styles.crisisBanner}>
                                ⚠️ <strong>Crisis language detected.</strong> If you're in distress, help is available — <strong>988 Suicide & Crisis Lifeline</strong> (call/text 988).
                                <button onClick={() => { saveSessionToDb('SEVERE'); setAppState('crisis'); }} style={{ ...styles.backButton, marginLeft: '12px', fontSize: '12px', padding: '4px 10px', color: '#991B1B', borderColor: '#FECACA' }}>
                                    Go to Crisis Support →
                                </button>
                            </div>
                        )}
                        <div style={styles.header}>
                            <button onClick={handleBack} style={styles.backButton}>← New Session</button>
                            <div style={{ ...styles.severityBadge, backgroundColor: crisisFlag ? SEVERITY_COLORS.SEVERE : SEVERITY_COLORS.MODERATE, fontSize: '12px', padding: '4px 14px' }}>
                                {crisisFlag ? 'SEVERE' : 'MODERATE'}
                            </div>
                            <span style={styles.sessionInfo}>Supportive Listener</span>
                        </div>
                        {emotion?.routing_reason && Object.keys(psychHistory).length === 0 && (
                            <div style={styles.routingContextBox}>
                                You were directed here because our analysis noticed signs of {[...new Set(emotionHistory.map(e => e.dominant_emotion))].join(' and ')} during your conversation. The Supportive Listener has been provided this context to assist you.
                            </div>
                        )}
                        <ChatInterface
                            messages={psychMessages}
                            onSendMessage={handlePsychMessage}
                            loading={loading}
                            botName="Miro — Supportive Listener 💬"
                            placeholder="Share what's on your mind..."
                        />
                    </>
                );

            // Crisis
            case 'crisis': {
                const ctx = buildRoutingContext();
                let crisisMsg = '';
                if (ctx.conversationSnippet) {
                    crisisMsg += `During our conversation, you shared about "${ctx.conversationSnippet}". `;
                }
                if (ctx.emotionSummary && ctx.emotionSummary !== 'neutral') {
                    crisisMsg += `We noticed significant signs of ${ctx.emotionSummary} during your session. `;
                }
                crisisMsg += 'Your safety is the most important thing right now. You are not alone — please reach out to one of these helplines immediately.';

                return (
                    <CrisisReferral
                        onBack={() => {
                            saveSessionToDb('SEVERE');
                            handleBack();
                        }}
                        message={crisisMsg}
                    />
                );
            }

            default:
                return null;
        }
    };

    // ════════════════════════════════════════════════════════════════
    // TOP-LEVEL RENDER — Auth + Role Routing
    // ════════════════════════════════════════════════════════════════

    return (
        <div style={styles.app}>
            <button
                onClick={() => setIsDarkMode(!isDarkMode)}
                style={styles.themeToggle}
                title="Toggle Dark Mode"
            >
                {isDarkMode ? '☀️' : '🌙'}
            </button>
            <style>
                {`@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
                @keyframes spin { to { transform: rotate(360deg); } }
                @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
                
                :root {
                  --bg-main: #F9FAFB;
                  --text-main: #1F2937;
                  --bg-card: #FFFFFF;
                  --border-main: #E5E7EB;
                  --text-muted: #6B7280;
                  --text-strong: #111827;
                  --bg-stat: #F9FAFB;
                  --chat-bot-bg: #EEF2FF;
                  --chat-bot-text: #4338CA;
                  --chat-system-bg: #F3F4F6;
                  --chat-system-text: #6B7280;
                }
                
                .dark {
                  --bg-main: #111827;
                  --text-main: #F9FAFB;
                  --bg-card: #1F2937;
                  --border-main: #374151;
                  --text-muted: #9CA3AF;
                  --text-strong: #F9FAFB;
                  --bg-stat: #374151;
                  --chat-bot-bg: #3730A3;
                  --chat-bot-text: #E0E7FF;
                  --chat-system-bg: #374151;
                  --chat-system-text: #D1D5DB;
                }`}
            </style>

            {/* View Routing */}
            {(!authToken || !authUser) ? (
                <LoginPage onLogin={handleLogin} />
            ) : authUser.role === 'clinician' ? (
                <ClinicianDashboard token={authToken} onLogout={handleLogout} />
            ) : !inSession ? (
                <PatientHistory
                    token={authToken}
                    onNewSession={startNewSession}
                    onLogout={handleLogout}
                    username={authUser.full_name || authUser.username}
                />
            ) : (
                <>
                    {renderContent()}
                    {showReport && (
                        <EmotionReport
                            analyses={analysisHistory}
                            onClose={() => setShowReport(false)}
                        />
                    )}
                </>
            )}
        </div>
    );
}

// ═══ Styles ═════════════════════════════════════════════════════════════

const styles: Record<string, React.CSSProperties> = {
    app: {
        fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        minHeight: '100vh', backgroundColor: 'var(--bg-main)', padding: '24px',
        color: 'var(--text-main)', boxSizing: 'border-box', position: 'relative',
    },
    themeToggle: {
        position: 'absolute', top: '24px', right: '24px',
        background: 'var(--bg-card)', border: '1px solid var(--border-main)',
        borderRadius: '50%', width: '40px', height: '40px',
        cursor: 'pointer', fontSize: '20px', display: 'flex',
        alignItems: 'center', justifyContent: 'center',
        boxShadow: '0 2px 5px rgba(0,0,0,0.1)', zIndex: 100,
    },
    crisisBanner: {
        maxWidth: '900px', margin: '0 auto 12px', padding: '12px 18px',
        background: 'linear-gradient(135deg, #FEF2F2, #FFF1F2)', border: '1.5px solid #FECACA',
        borderRadius: '12px', fontSize: '13px', color: '#991B1B', lineHeight: 1.6,
    },
    header: {
        maxWidth: '900px', margin: '0 auto 16px',
        display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap',
    },
    backButton: {
        background: 'var(--bg-card)', border: '1px solid var(--border-main)', borderRadius: '8px',
        padding: '10px 16px', cursor: 'pointer', fontSize: '14px', fontWeight: 500,
        color: 'var(--text-muted)', boxShadow: '0 1px 2px rgba(0,0,0,0.05)',
    },
    sessionInfo: {
        flex: 1, fontSize: '14px', fontWeight: 500, color: 'var(--text-muted)', textAlign: 'center',
    },
    finishButton: {
        background: 'linear-gradient(135deg, #4F46E5, #7C3AED)', color: 'white',
        border: 'none', borderRadius: '10px', padding: '10px 20px', cursor: 'pointer',
        fontSize: '14px', fontWeight: 600, boxShadow: '0 4px 12px rgba(79, 70, 229, 0.3)',
    },
    reportButton: {
        background: 'var(--bg-card)', border: '2px solid #6366F1', borderRadius: '10px',
        padding: '8px 16px', cursor: 'pointer', fontSize: '14px', fontWeight: 600,
        color: '#4F46E5', boxShadow: '0 2px 6px rgba(99, 102, 241, 0.15)',
    },
    classContainer: { maxWidth: '600px', margin: '40px auto', textAlign: 'center' },
    classCard: {
        background: 'var(--bg-card)', borderRadius: '24px', padding: '40px',
        boxShadow: '0 8px 30px rgba(0,0,0,0.06)', border: '1px solid var(--border-main)',
    },
    classTitle: { fontSize: '24px', fontWeight: 700, marginBottom: '20px', color: 'var(--text-strong)' },
    severityBadge: {
        display: 'inline-block', padding: '8px 24px', borderRadius: '24px',
        fontSize: '18px', fontWeight: 800, color: 'white', letterSpacing: '0.08em', marginBottom: '20px',
    },
    classDesc: { fontSize: '16px', color: 'var(--text-muted)', lineHeight: 1.7, marginBottom: '24px' },
    classStats: {
        display: 'flex', justifyContent: 'center', gap: '24px', marginBottom: '20px',
    },
    statItem: {
        display: 'flex', flexDirection: 'column', alignItems: 'center',
        padding: '12px 20px', background: 'var(--bg-stat)', borderRadius: '12px', minWidth: '80px',
    },
    statValue: { fontSize: '20px', fontWeight: 700, color: 'var(--text-main)' },
    statLabel: { fontSize: '11px', color: 'var(--text-muted)', fontWeight: 500, marginTop: '4px' },
    routeButtons: { marginBottom: '12px' },
    routeBtn: {
        background: 'linear-gradient(135deg, #4F46E5, #7C3AED)', color: 'white',
        border: 'none', borderRadius: '12px', padding: '14px 28px', cursor: 'pointer',
        fontSize: '16px', fontWeight: 600, boxShadow: '0 4px 12px rgba(79, 70, 229, 0.3)',
    },
    botBadge: {
        fontSize: '12px',
        color: '#6B7280',
        fontWeight: 500,
        marginBottom: '4px',
        display: 'block',
    },
    routingContextBox: {
        backgroundColor: '#EFF6FF',
        borderLeft: '4px solid #3B82F6',
        padding: '12px 16px',
        margin: '16px auto',
        maxWidth: '800px',
        width: 'calc(100% - 32px)',
        borderRadius: '8px',
        fontSize: '14px',
        color: '#1E3A8A',
        lineHeight: 1.5,
        boxShadow: '0 1px 2px rgba(0,0,0,0.05)',
    }
};

export default App;
