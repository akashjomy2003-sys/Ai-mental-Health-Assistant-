/**
 * Chat Interface Component - With Voice Support (Whisper STT + Piper TTS)
 */

import React, { useState, useRef, useEffect } from 'react';
import { VideoRecorderModal } from './VideoRecorderModal';
import type { Message } from '../types';

interface Props {
    messages: Message[];
    onSendMessage: (text: string) => Promise<void>;
    onSendVideo?: (file: File) => Promise<void>;
    loading: boolean;
    placeholder?: string;
    botName: string;
}

export const ChatInterface: React.FC<Props> = ({
    messages,
    onSendMessage,
    onSendVideo,
    loading,
    placeholder = 'Type a message...',
    botName,
}) => {
    const [input, setInput] = useState('');
    const [isRecording, setIsRecording] = useState(false);
    const [isSpeaking, setIsSpeaking] = useState<string | null>(null);
    const [continuousMode, setContinuousMode] = useState(false);
    const [videoUploading, setVideoUploading] = useState(false);
    const [isRecorderOpen, setIsRecorderOpen] = useState(false);
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const videoInputRef = useRef<HTMLInputElement>(null);
    const lastSpokenMsgRef = useRef<string | null>(null);

    // Auto-play TTS in continuous mode when a new bot message arrives
    useEffect(() => {
        const lastMsg = messages[messages.length - 1];
        if (continuousMode && lastMsg && lastMsg.sender === 'bot' && lastMsg.id !== lastSpokenMsgRef.current) {
            lastSpokenMsgRef.current = lastMsg.id;
            speakMessage(lastMsg.id, lastMsg.text);
        }
    }, [messages, continuousMode]);

    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages]);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!input.trim() || loading) return;

        const text = input;
        setInput('');
        await onSendMessage(text);
    };
    // ─── Backend STT via MediaRecorder ───────────────────────────────────
    const mediaRecorderRef = useRef<MediaRecorder | null>(null);
    const audioChunksRef = useRef<Blob[]>([]);
    const [isProcessing, setIsProcessing] = useState(false);
    const silenceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const analyserRef = useRef<AnalyserNode | null>(null);
    const animFrameRef = useRef<number | null>(null);
    const streamRef = useRef<MediaStream | null>(null);

    // Convert blob to WAV in browser (avoids ffmpeg dependency on backend)
    const blobToWav = async (blob: Blob): Promise<Blob> => {
        const audioContext = new AudioContext();
        const arrayBuffer = await blob.arrayBuffer();
        const audioBuffer = await audioContext.decodeAudioData(arrayBuffer);

        const numChannels = 1;
        const sampleRate = audioBuffer.sampleRate;
        const samples = audioBuffer.getChannelData(0);
        const buffer = new ArrayBuffer(44 + samples.length * 2);
        const view = new DataView(buffer);

        // WAV header
        const writeString = (offset: number, string: string) => {
            for (let i = 0; i < string.length; i++) {
                view.setUint8(offset + i, string.charCodeAt(i));
            }
        };
        writeString(0, 'RIFF');
        view.setUint32(4, 36 + samples.length * 2, true);
        writeString(8, 'WAVE');
        writeString(12, 'fmt ');
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true);
        view.setUint16(22, numChannels, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * numChannels * 2, true);
        view.setUint16(32, numChannels * 2, true);
        view.setUint16(34, 16, true);
        writeString(36, 'data');
        view.setUint32(40, samples.length * 2, true);

        // Write samples
        let offset = 44;
        for (let i = 0; i < samples.length; i++, offset += 2) {
            const s = Math.max(-1, Math.min(1, samples[i]));
            view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
        }

        await audioContext.close();
        return new Blob([buffer], { type: 'audio/wav' });
    };

    const startRecording = async () => {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            streamRef.current = stream;
            const mediaRecorder = new MediaRecorder(stream);
            mediaRecorderRef.current = mediaRecorder;
            audioChunksRef.current = [];

            // ─── Silence detection via AnalyserNode ──────────────
            const audioCtx = new AudioContext();
            const source = audioCtx.createMediaStreamSource(stream);
            const analyser = audioCtx.createAnalyser();
            analyser.fftSize = 512;
            source.connect(analyser);
            analyserRef.current = analyser;

            const dataArray = new Uint8Array(analyser.frequencyBinCount);
            const SILENCE_THRESHOLD = 15;   // Volume below this = silence
            const SILENCE_DURATION = 2000;  // 2 seconds of silence to auto-stop
            let hasSpeech = false;

            const checkVolume = () => {
                analyser.getByteFrequencyData(dataArray);
                const avg = dataArray.reduce((a, b) => a + b, 0) / dataArray.length;

                if (avg > SILENCE_THRESHOLD) {
                    hasSpeech = true;
                    // Clear any pending silence timer
                    if (silenceTimerRef.current) {
                        clearTimeout(silenceTimerRef.current);
                        silenceTimerRef.current = null;
                    }
                } else if (hasSpeech && !silenceTimerRef.current) {
                    // User spoke then went silent — start countdown
                    silenceTimerRef.current = setTimeout(() => {
                        // Auto-stop after silence
                        if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
                            mediaRecorderRef.current.stop();
                        }
                        audioCtx.close();
                    }, SILENCE_DURATION);
                }

                animFrameRef.current = requestAnimationFrame(checkVolume);
            };
            animFrameRef.current = requestAnimationFrame(checkVolume);
            // ─────────────────────────────────────────────────────

            mediaRecorder.ondataavailable = (event) => {
                if (event.data.size > 0) {
                    audioChunksRef.current.push(event.data);
                }
            };

            mediaRecorder.onstop = async () => {
                // Clean up silence detection
                if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
                if (silenceTimerRef.current) clearTimeout(silenceTimerRef.current);
                silenceTimerRef.current = null;

                stream.getTracks().forEach(track => track.stop());
                setIsRecording(false);
                setIsProcessing(true);

                const audioBlob = new Blob(audioChunksRef.current);

                try {
                    // Convert to WAV in browser
                    const wavBlob = await blobToWav(audioBlob);

                    const formData = new FormData();
                    formData.append('audio', wavBlob, 'recording.wav');

                    // 20 second timeout
                    const controller = new AbortController();
                    const timeout = setTimeout(() => controller.abort(), 20000);

                    const response = await fetch('/api/voice/stt', {
                        method: 'POST',
                        body: formData,
                        signal: controller.signal,
                    });
                    clearTimeout(timeout);

                    if (response.ok) {
                        const data = await response.json();
                        console.log('STT response:', JSON.stringify(data));
                        if (data.text && data.success) {
                            // If continuous mode is on, we don't put it in the input box, we just send it immediately.
                            if (continuousMode) {
                                await onSendMessage(data.text);
                            } else {
                                setInput(data.text);
                            }
                        } else if (data.text) {
                            // Got text but success=false (error from backend)
                            console.warn('STT returned error:', data.text);
                        } else {
                            console.warn('STT returned empty text');
                        }
                    } else {
                        const errText = await response.text();
                        console.error('STT error:', response.status, errText);
                    }
                } catch (err: any) {
                    if (err.name === 'AbortError') {
                        console.error('STT timed out');
                    } else {
                        console.error('STT error:', err);
                    }
                } finally {
                    setIsProcessing(false);
                }
            };

            mediaRecorder.start();
            setIsRecording(true);
        } catch (err) {
            console.error('Microphone error:', err);
            alert('Microphone access denied.');
        }
    };

    const stopRecording = () => {
        if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
        if (silenceTimerRef.current) clearTimeout(silenceTimerRef.current);
        if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
            mediaRecorderRef.current.stop();
        } else {
            setIsRecording(false);
        }
    };

    // ─── Backend TTS via edge-tts ────────────────────────────────────────
    const audioRef = useRef<HTMLAudioElement | null>(null);

    const speakMessage = async (messageId: string, text: string) => {
        if (isSpeaking === messageId) {
            // Stop current playback
            if (audioRef.current) {
                audioRef.current.pause();
                audioRef.current = null;
            }
            setIsSpeaking(null);
            return;
        }

        setIsSpeaking(messageId);

        try {
            const response = await fetch('/api/voice/tts', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text }),
            });

            if (!response.ok || !response.body) {
                console.error('TTS error:', response.status);
                setIsSpeaking(null);
                return;
            }

            // Try streaming playback via MediaSource (starts playing immediately)
            if (typeof MediaSource !== 'undefined' && MediaSource.isTypeSupported('audio/mpeg')) {
                const mediaSource = new MediaSource();
                const audio = new Audio();
                audioRef.current = audio;
                audio.src = URL.createObjectURL(mediaSource);

                mediaSource.addEventListener('sourceopen', async () => {
                    const sourceBuffer = mediaSource.addSourceBuffer('audio/mpeg');
                    const reader = response.body!.getReader();

                    const readChunk = async () => {
                        const { done, value } = await reader.read();
                        if (done) {
                            if (!sourceBuffer.updating && mediaSource.readyState === 'open') {
                                mediaSource.endOfStream();
                            }
                            return;
                        }
                        if (!sourceBuffer.updating) {
                            sourceBuffer.appendBuffer(value);
                        } else {
                            // wait for update end
                            await new Promise(r => {
                                sourceBuffer.addEventListener('updateend', r, { once: true });
                            });
                            sourceBuffer.appendBuffer(value);
                        }
                        await readChunk();
                    };
                    readChunk();
                });

                audio.onended = () => {
                    setIsSpeaking(null);
                    audioRef.current = null;
                    if (continuousMode) {
                        // Restart the microphone once the bot finishes talking for hands-free loop
                        startRecording();
                    }
                };
                audio.onerror = () => {
                    setIsSpeaking(null);
                    audioRef.current = null;
                    if (continuousMode) startRecording();
                };

                audio.play().catch(e => console.error('Audio playback failed (interaction required?):', e));
            } else {
                // Fallback: buffer entire response then play
                const audioBlob = await response.blob();
                const audioUrl = URL.createObjectURL(audioBlob);
                const audio = new Audio(audioUrl);
                audioRef.current = audio;

                audio.onended = () => {
                    setIsSpeaking(null);
                    audioRef.current = null;
                    URL.revokeObjectURL(audioUrl);
                    if (continuousMode) startRecording();
                };
                audio.onerror = () => {
                    setIsSpeaking(null);
                    audioRef.current = null;
                    URL.revokeObjectURL(audioUrl);
                    if (continuousMode) startRecording();
                };

                audio.play().catch(e => console.error('Audio playback failed:', e));
            }
        } catch (err) {
            console.error('TTS error:', err);
            setIsSpeaking(null);
        }
    };

    const toggleContinuousMode = () => {
        if (continuousMode) {
            setContinuousMode(false);
            stopRecording();
            if (audioRef.current) {
                audioRef.current.pause();
                audioRef.current = null;
                setIsSpeaking(null);
            }
        } else {
            setContinuousMode(true);
            startRecording();
        }
    };

    return (
        <div style={styles.container}>
            <div style={styles.header}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <span style={styles.botName}>{botName}</span>
                    <span style={styles.status}>● Online</span>
                </div>
                <button
                    onClick={toggleContinuousMode}
                    style={{
                        background: continuousMode ? '#10B981' : 'var(--bg-card)',
                        color: continuousMode ? '#fff' : 'var(--text-main)',
                        border: `1px solid ${continuousMode ? '#10B981' : 'var(--border-main)'}`,
                        borderRadius: '20px', padding: '6px 12px', fontSize: '13px',
                        cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px',
                        fontWeight: 600, transition: 'all 0.2s',
                        boxShadow: continuousMode ? '0 0 10px rgba(16, 185, 129, 0.4)' : 'none'
                    }}
                    title="Toggle Hands-Free Voice Mode"
                >
                    {continuousMode ? '🎙️ Hands-Free ON' : '📞 Start Voice Call'}
                </button>
            </div>

            <div style={styles.messages}>
                {messages.map((msg) => (
                    <div
                        key={msg.id}
                        style={{
                            ...styles.messageBubble,
                            ...(msg.sender === 'user' ? styles.userMessage :
                                msg.sender === 'system' ? styles.systemMessage :
                                    styles.botMessage),
                        }}
                    >
                        {/* Analysis card — shown above bot text when present */}
                        {msg.analysis && (
                            <div style={analysisStyles.card}>
                                <div style={analysisStyles.title}>🔍 Multimodal Analysis</div>
                                <div style={analysisStyles.grid}>
                                    <div style={analysisStyles.modality}>
                                        <span style={analysisStyles.icon}>😊</span>
                                        <span style={analysisStyles.modName}>Face</span>
                                        {msg.analysis.face.error ? (
                                            <span style={analysisStyles.na}>N/A</span>
                                        ) : (
                                            <>
                                                <span style={analysisStyles.emotion}>{msg.analysis.face.emotion}</span>
                                                <span style={analysisStyles.conf}>{(msg.analysis.face.confidence * 100).toFixed(0)}%</span>
                                            </>
                                        )}
                                    </div>
                                    <div style={analysisStyles.modality}>
                                        <span style={analysisStyles.icon}>🎤</span>
                                        <span style={analysisStyles.modName}>Voice</span>
                                        {msg.analysis.voice.error ? (
                                            <span style={analysisStyles.na}>N/A</span>
                                        ) : (
                                            <>
                                                <span style={analysisStyles.emotion}>{msg.analysis.voice.emotion}</span>
                                                <span style={analysisStyles.conf}>{(msg.analysis.voice.confidence * 100).toFixed(0)}%</span>
                                            </>
                                        )}
                                    </div>
                                    <div style={analysisStyles.modality}>
                                        <span style={analysisStyles.icon}>📝</span>
                                        <span style={analysisStyles.modName}>Text</span>
                                        {msg.analysis.text.error ? (
                                            <span style={analysisStyles.na}>N/A</span>
                                        ) : (
                                            <>
                                                <span style={analysisStyles.emotion}>{msg.analysis.text.emotion}</span>
                                                <span style={analysisStyles.conf}>{(msg.analysis.text.confidence * 100).toFixed(0)}%</span>
                                            </>
                                        )}
                                    </div>
                                </div>
                                <div style={analysisStyles.fused}>
                                    <strong>Fused:</strong> {msg.analysis.fused_emotion}
                                    {' · '}{(msg.analysis.fused_confidence * 100).toFixed(0)}% confidence
                                    {' · '}Valence: {msg.analysis.valence.toFixed(2)}
                                </div>
                                {msg.analysis.transcript && (
                                    <div style={analysisStyles.transcript}>
                                        <em>"{msg.analysis.transcript}"</em>
                                    </div>
                                )}
                            </div>
                        )}
                        <div style={styles.messageText}>{msg.text}</div>
                        <div style={styles.messageFooter}>
                            <span style={styles.timestamp}>
                                {msg.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                            </span>
                            {msg.sender === 'bot' && (
                                <button
                                    onClick={() => speakMessage(msg.id, msg.text)}
                                    style={{
                                        ...styles.speakerButton,
                                        ...(isSpeaking === msg.id ? styles.speakerActive : {}),
                                    }}
                                    title="Listen to response"
                                >
                                    {isSpeaking === msg.id ? '🔊' : '🔈'}
                                </button>
                            )}
                        </div>
                    </div>
                ))}
                {loading && (
                    <div style={{ ...styles.messageBubble, ...styles.botMessage }}>
                        <span style={styles.typing}>Analyzing...</span>
                    </div>
                )}
                <div ref={messagesEndRef} />
            </div>

            <form onSubmit={handleSubmit} style={styles.inputContainer}>
                {onSendVideo && (
                    <>
                        <button
                            type="button"
                            onClick={() => setIsRecorderOpen(true)}
                            disabled={loading || videoUploading || isProcessing || isRecording}
                            style={{
                                ...styles.micButton,
                                ...(videoUploading ? { backgroundColor: '#EEF2FF', borderColor: '#4F46E5' } : {}),
                            }}
                            title="Record a live video response"
                        >
                            {videoUploading ? '⏳' : '🎥'}
                        </button>
                        <button
                            type="button"
                            onClick={() => videoInputRef.current?.click()}
                            disabled={loading || videoUploading || isProcessing || isRecording}
                            style={{
                                ...styles.micButton,
                                ...(videoUploading ? { backgroundColor: '#EEF2FF', borderColor: '#4F46E5' } : {}),
                            }}
                            title="Upload a pre-recorded video"
                        >
                            📤
                        </button>
                        <input
                            ref={videoInputRef}
                            type="file"
                            accept="video/*"
                            style={{ display: 'none' }}
                            onChange={async (e) => {
                                const file = e.target.files?.[0];
                                if (file && onSendVideo) {
                                    setVideoUploading(true);
                                    try {
                                        await onSendVideo(file);
                                    } finally {
                                        setVideoUploading(false);
                                        e.target.value = '';
                                    }
                                }
                            }}
                        />
                        <VideoRecorderModal
                            isOpen={isRecorderOpen}
                            onClose={() => setIsRecorderOpen(false)}
                            onRecordComplete={async (file) => {
                                setIsRecorderOpen(false);
                                setVideoUploading(true);
                                try {
                                    await onSendVideo(file);
                                } finally {
                                    setVideoUploading(false);
                                }
                            }}
                        />
                    </>
                )}
                <button
                    type="button"
                    onClick={isRecording ? stopRecording : startRecording}
                    disabled={isProcessing || videoUploading}
                    style={{
                        ...styles.micButton,
                        ...(isRecording ? styles.micRecording : {}),
                    }}
                    title={isRecording ? 'Stop recording' : 'Start voice input'}
                >
                    {isProcessing ? '⏳' : isRecording ? '⏹️' : '🎤'}
                </button>
                <input
                    type="text"
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    placeholder={videoUploading ? 'Analyzing video...' : isProcessing ? 'Processing speech...' : isRecording ? 'Recording... click ⏹️ to stop' : placeholder}
                    disabled={loading || isRecording || isProcessing || videoUploading}
                    style={styles.input}
                />
                <button type="submit" disabled={loading || !input.trim() || isProcessing || videoUploading} style={styles.sendButton}>
                    Send
                </button>
            </form>
        </div>
    );
};

const styles: Record<string, React.CSSProperties> = {
    container: {
        display: 'flex',
        flexDirection: 'column',
        height: '75vh',
        maxWidth: '900px',
        margin: '20px auto',
        borderRadius: '24px',
        overflow: 'hidden',
        backgroundColor: '#fff',
        boxShadow: '0 8px 30px rgba(0, 0, 0, 0.04)',
        border: '1px solid rgba(0,0,0,0.03)',
    },
    header: {
        padding: '24px 32px',
        background: '#fff',
        borderBottom: '1px solid #F3F4F6',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
    },
    botName: {
        fontWeight: 700,
        fontSize: '18px',
        color: 'var(--text-strong)',
        display: 'flex',
        alignItems: 'center',
        gap: '10px',
    },
    status: {
        fontSize: '13px',
        color: '#10B981',
        background: '#ECFDF5',
        padding: '4px 12px',
        borderRadius: '20px',
        fontWeight: 600,
        display: 'flex',
        alignItems: 'center',
        gap: '6px',
    },
    messages: {
        flex: 1,
        overflowY: 'auto',
        padding: '32px',
        backgroundColor: 'var(--bg-main)',
        display: 'flex',
        flexDirection: 'column',
        gap: '20px',
    },
    messageBubble: {
        maxWidth: '70%',
        padding: '20px',
        borderRadius: '20px',
        marginBottom: '4px',
        position: 'relative',
        fontSize: '16px',
        lineHeight: '1.6',
        boxShadow: '0 2px 4px rgba(0,0,0,0.02)',
    },
    userMessage: {
        backgroundColor: '#4F46E5',
        color: 'var(--bg-card)',
        marginLeft: 'auto',
        borderBottomRightRadius: '4px',
    },
    botMessage: {
        backgroundColor: 'var(--chat-bot-bg)',
        color: 'var(--text-main)',
        marginRight: 'auto',
        borderBottomLeftRadius: '4px',
        border: '1px solid var(--border-main)',
    },
    systemMessage: {
        backgroundColor: 'var(--chat-system-bg)',
        color: 'var(--chat-system-text)',
        margin: '0 auto',
        borderRadius: '12px',
        border: '1px dashed var(--border-main)',
        fontSize: '14px',
        maxWidth: '90%',
        textAlign: 'center' as const,
    },
    messageText: {
        whiteSpace: 'pre-wrap',
    },
    messageFooter: {
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginTop: '8px',
    },
    timestamp: {
        fontSize: '12px',
        opacity: 0.6,
    },
    speakerButton: {
        background: 'none',
        border: 'none',
        cursor: 'pointer',
        fontSize: '16px',
        padding: '4px 8px',
        borderRadius: '8px',
        transition: 'background 0.2s',
    },
    speakerActive: {
        backgroundColor: 'var(--chat-system-bg)',
    },
    typing: {
        fontStyle: 'italic',
        color: 'var(--text-muted)',
        fontSize: '14px',
        marginLeft: '12px',
    },
    inputContainer: {
        display: 'flex',
        padding: '24px 32px',
        borderTop: '1px solid var(--border-main)',
        backgroundColor: 'var(--bg-card)',
        gap: '16px',
        alignItems: 'center',
    },
    micButton: {
        width: '48px',
        height: '48px',
        borderRadius: '50%',
        border: '1px solid var(--border-main)',
        backgroundColor: 'var(--bg-main)',
        cursor: 'pointer',
        fontSize: '20px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        transition: 'all 0.2s',
    },
    micRecording: {
        backgroundColor: '#FEE2E2',
        borderColor: '#EF4444',
        animation: 'pulse 1s infinite',
    },
    input: {
        flex: 1,
        padding: '16px 24px',
        border: '1px solid var(--border-main)',
        borderRadius: '16px',
        fontSize: '16px',
        outline: 'none',
        backgroundColor: 'var(--bg-main)',
        transition: 'all 0.2s',
        color: 'var(--text-main)',
        boxShadow: '0 2px 4px rgba(0,0,0,0.02)',
    },
    sendButton: {
        padding: '16px 32px',
        backgroundColor: '#4F46E5',
        color: 'var(--bg-card)',
        border: 'none',
        borderRadius: '16px',
        fontWeight: 600,
        fontSize: '15px',
        cursor: 'pointer',
        transition: 'all 0.2s',
        boxShadow: '0 4px 6px rgba(79, 70, 229, 0.2)',
    },
};

const analysisStyles: Record<string, React.CSSProperties> = {
    card: {
        background: 'linear-gradient(135deg, #F0F4FF 0%, #E8ECFF 100%)',
        borderRadius: '14px',
        padding: '14px 16px',
        marginBottom: '12px',
        border: '1px solid #C7D2FE',
    },
    title: {
        fontSize: '13px',
        fontWeight: 700,
        color: '#4338CA',
        marginBottom: '10px',
        letterSpacing: '0.02em',
    },
    grid: {
        display: 'flex',
        gap: '8px',
        marginBottom: '10px',
    },
    modality: {
        flex: 1,
        display: 'flex',
        flexDirection: 'column' as const,
        alignItems: 'center',
        gap: '3px',
        padding: '8px 6px',
        borderRadius: '10px',
        background: 'rgba(255,255,255,0.8)',
        border: '1px solid #E0E7FF',
    },
    icon: { fontSize: '18px' },
    modName: { fontSize: '11px', fontWeight: 700, color: '#374151' },
    emotion: { fontSize: '12px', color: 'var(--text-muted)', textTransform: 'capitalize' as const },
    conf: { fontSize: '10px', color: 'var(--text-muted)', fontWeight: 600 },
    na: { fontSize: '11px', color: '#D1D5DB' },
    fused: {
        fontSize: '12px',
        color: 'var(--text-muted)',
        padding: '6px 10px',
        background: 'rgba(255,255,255,0.6)',
        borderRadius: '8px',
        marginBottom: '6px',
    },
    transcript: {
        fontSize: '12px',
        color: 'var(--text-muted)',
        padding: '4px 10px',
    },
};
