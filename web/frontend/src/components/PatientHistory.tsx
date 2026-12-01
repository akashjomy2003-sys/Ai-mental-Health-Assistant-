/**
 * PatientHistory — Past sessions list with expandable detail view
 *
 * Shows all the patient's past assessment sessions with dates,
 * severity badges, dominant emotion, and analysis count.
 * Click a session to view its full EmotionReport.
 */

import React, { useState, useEffect } from 'react';
import { EmotionReport } from './EmotionReport';
import type { AnalysisResult } from '../types';

const API_BASE = 'http://127.0.0.1:8000';

const SEVERITY_COLORS: Record<string, string> = {
    MILD: '#10B981',
    MODERATE: '#F59E0B',
    SEVERE: '#EF4444',
};

const EMOTION_EMOJI: Record<string, string> = {
    happiness: '😊', sadness: '😢', anger: '😠', fear: '😰',
    surprise: '😲', disgust: '🤢', neutral: '😐',
};

interface PatientHistoryProps {
    token: string;
    onNewSession: () => void;
    onLogout: () => void;
    username: string;
}

interface SessionSummary {
    id: number;
    end_time: string | null;
    final_severity: string;
    dominant_emotion: string;
    avg_valence: number;
    avg_confidence: number;
    turn_count: number;
    analysis_count: number;
}

export const PatientHistory: React.FC<PatientHistoryProps> = ({ token, onNewSession, onLogout, username }) => {
    const [sessions, setSessions] = useState<SessionSummary[]>([]);
    const [loading, setLoading] = useState(true);
    const [selectedSession, setSelectedSession] = useState<AnalysisResult[] | null>(null);

    useEffect(() => {
        fetchSessions();
    }, []);

    const fetchSessions = async () => {
        try {
            const res = await fetch(`/api/sessions`, {
                headers: { Authorization: `Bearer ${token}` },
            });
            if (res.ok) {
                setSessions(await res.json());
            } else {
                console.error(`Failed to fetch sessions. Status: ${res.status}`);
                if (res.status === 401) {
                    onLogout(); // Invalid token
                }
            }
        } catch (e) {
            console.error('Network error fetching sessions:', e);
        } finally {
            setLoading(false);
        }
    };

    const viewSession = async (id: number) => {
        try {
            const res = await fetch(`/api/sessions/${id}`, {
                headers: { Authorization: `Bearer ${token}` },
            });
            if (res.ok) {
                const data = await res.json();
                const analyses: AnalysisResult[] = data.analyses.map((a: any) => ({
                    face: { emotion: a.face_emotion, confidence: a.face_confidence },
                    voice: { emotion: a.voice_emotion, confidence: a.voice_confidence },
                    text: { emotion: a.text_emotion, confidence: a.text_confidence },
                    fused_emotion: a.fused_emotion,
                    fused_confidence: a.fused_confidence,
                    valence: a.valence,
                    arousal: a.arousal,
                    severity: a.severity,
                    transcript: a.transcript || '',
                }));
                setSelectedSession(analyses);
            }
        } catch (e) {
            console.error('Failed to fetch session detail:', e);
        }
    };

    const formatDate = (iso: string | null) => {
        if (!iso) return '—';
        return new Date(iso).toLocaleDateString('en-US', {
            month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
        });
    };

    return (
        <div style={styles.container}>
            <div style={styles.header}>
                <div>
                    <h1 style={styles.title}>Welcome back, {username} 👋</h1>
                    <p style={styles.subtitle}>Your emotion analysis sessions</p>
                </div>
                <div style={styles.headerActions}>
                    <button onClick={onNewSession} style={styles.newBtn}>➕ New Session</button>
                    <button onClick={onLogout} style={styles.logoutBtn}>Logout</button>
                </div>
            </div>

            {loading ? (
                <div style={styles.loading}>Loading sessions...</div>
            ) : sessions.length === 0 ? (
                <div style={styles.empty}>
                    <span style={{ fontSize: '48px' }}>📹</span>
                    <h3 style={{ margin: '12px 0 8px', color: '#374151' }}>No sessions yet</h3>
                    <p style={{ color: 'var(--text-muted)', margin: 0 }}>Start your first emotion analysis session!</p>
                    <button onClick={onNewSession} style={{ ...styles.newBtn, marginTop: '20px' }}>
                        ➕ Start First Session
                    </button>
                </div>
            ) : (
                <div style={styles.grid}>
                    {sessions.map(s => (
                        <div key={s.id} style={styles.card} onClick={() => viewSession(s.id)}>
                            <div style={styles.cardTop}>
                                <span style={{
                                    ...styles.badge,
                                    backgroundColor: SEVERITY_COLORS[s.final_severity] || 'var(--text-muted)',
                                }}>
                                    {s.final_severity}
                                </span>
                                <span style={styles.date}>{formatDate(s.end_time)}</span>
                            </div>
                            <div style={styles.cardBody}>
                                <span style={styles.emotionIcon}>
                                    {EMOTION_EMOJI[s.dominant_emotion?.toLowerCase()] || '🔵'}
                                </span>
                                <span style={styles.emotionLabel}>{s.dominant_emotion}</span>
                            </div>
                            <div style={styles.cardStats}>
                                <span>📊 {s.analysis_count} analyses</span>
                                <span>🎯 {(s.avg_confidence * 100).toFixed(0)}%</span>
                                <span>{s.avg_valence >= 0 ? '🌤️' : '🌧️'} {s.avg_valence.toFixed(2)}</span>
                            </div>
                        </div>
                    ))}
                </div>
            )}

            {selectedSession && (
                <EmotionReport
                    analyses={selectedSession}
                    onClose={() => setSelectedSession(null)}
                />
            )}
        </div>
    );
};

const styles: Record<string, React.CSSProperties> = {
    container: {
        maxWidth: '900px', margin: '0 auto', padding: '24px',
        fontFamily: "'Inter', -apple-system, sans-serif",
    },
    header: {
        display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start',
        marginBottom: '28px', flexWrap: 'wrap', gap: '12px',
    },
    title: { fontSize: '24px', fontWeight: 700, color: 'var(--text-main)', margin: '0 0 4px' },
    subtitle: { fontSize: '14px', color: 'var(--text-muted)', margin: 0 },
    headerActions: { display: 'flex', gap: '8px' },
    newBtn: {
        background: 'linear-gradient(135deg, #4F46E5, #7C3AED)', color: 'var(--bg-card)',
        border: 'none', borderRadius: '10px', padding: '10px 20px', cursor: 'pointer',
        fontSize: '14px', fontWeight: 600, boxShadow: '0 4px 12px rgba(79, 70, 229, 0.3)',
    },
    logoutBtn: {
        background: 'var(--bg-card)', border: '1px solid #E5E7EB', borderRadius: '10px',
        padding: '10px 16px', cursor: 'pointer', fontSize: '14px', fontWeight: 500,
        color: 'var(--text-muted)',
    },
    loading: { textAlign: 'center', padding: '60px', color: 'var(--text-muted)', fontSize: '15px' },
    empty: {
        textAlign: 'center', padding: '60px 20px', background: 'var(--bg-card)',
        borderRadius: '20px', boxShadow: '0 4px 20px rgba(0,0,0,0.04)',
    },
    grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: '16px' },
    card: {
        background: 'var(--bg-card)', borderRadius: '16px', padding: '20px',
        boxShadow: '0 2px 12px rgba(0,0,0,0.04)', border: '1px solid #F3F4F6',
        cursor: 'pointer', transition: 'transform 0.15s, box-shadow 0.15s',
    },
    cardTop: {
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px',
    },
    badge: {
        padding: '4px 12px', borderRadius: '8px', fontSize: '11px',
        fontWeight: 800, color: 'var(--bg-card)', letterSpacing: '0.05em',
    },
    date: { fontSize: '11px', color: 'var(--text-muted)' },
    cardBody: {
        display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '12px',
    },
    emotionIcon: { fontSize: '28px' },
    emotionLabel: {
        fontSize: '16px', fontWeight: 600, color: 'var(--text-main)', textTransform: 'capitalize',
    },
    cardStats: {
        display: 'flex', gap: '12px', fontSize: '12px', color: 'var(--text-muted)',
    },
};
