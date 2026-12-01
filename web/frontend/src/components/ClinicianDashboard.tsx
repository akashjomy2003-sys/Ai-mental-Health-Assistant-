/**
 * ClinicianDashboard — Patient list + session viewer (clinician role only)
 *
 * Left: List of all patients with search
 * Right: Selected patient's sessions → click to view EmotionReport
 */

import React, { useState, useEffect } from 'react';
import { EmotionReport } from './EmotionReport';
import type { AnalysisResult } from '../types';

const API_BASE = 'http://127.0.0.1:8000';

const SEVERITY_COLORS: Record<string, string> = {
    MILD: '#10B981', MODERATE: '#F59E0B', SEVERE: '#EF4444',
};

const EMOTION_EMOJI: Record<string, string> = {
    happiness: '😊', sadness: '😢', anger: '😠', fear: '😰',
    surprise: '😲', disgust: '🤢', neutral: '😐',
};

interface ClinicianDashboardProps {
    token: string;
    onLogout: () => void;
}

interface Patient {
    id: number; username: string; full_name: string;
    email: string; created_at: string; session_count: number;
}

interface SessionItem {
    id: number; end_time: string | null; final_severity: string;
    dominant_emotion: string; avg_valence: number; turn_count: number;
    analysis_count: number;
}

export const ClinicianDashboard: React.FC<ClinicianDashboardProps> = ({ token, onLogout }) => {
    const [patients, setPatients] = useState<Patient[]>([]);
    const [search, setSearch] = useState('');
    const [selectedPatient, setSelectedPatient] = useState<Patient | null>(null);
    const [sessions, setSessions] = useState<SessionItem[]>([]);
    const [viewingReport, setViewingReport] = useState<AnalysisResult[] | null>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        fetchPatients();
    }, []);

    const fetchPatients = async () => {
        try {
            const res = await fetch(`${API_BASE}/api/clinician/patients`, {
                headers: { Authorization: `Bearer ${token}` },
            });
            if (res.ok) setPatients(await res.json());
        } catch (e) { console.error(e); }
        finally { setLoading(false); }
    };

    const selectPatient = async (patient: Patient) => {
        setSelectedPatient(patient);
        setSessions([]);
        try {
            const res = await fetch(`${API_BASE}/api/clinician/patients/${patient.id}/sessions`, {
                headers: { Authorization: `Bearer ${token}` },
            });
            if (res.ok) {
                const data = await res.json();
                setSessions(data.sessions || []);
            }
        } catch (e) { console.error(e); }
    };

    const viewSession = async (sessionId: number) => {
        try {
            const res = await fetch(`${API_BASE}/api/sessions/${sessionId}`, {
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
                setViewingReport(analyses);
            }
        } catch (e) { console.error(e); }
    };

    const filtered = patients.filter(p =>
        p.username.toLowerCase().includes(search.toLowerCase()) ||
        p.full_name.toLowerCase().includes(search.toLowerCase())
    );

    const formatDate = (iso: string | null) => {
        if (!iso) return '—';
        return new Date(iso).toLocaleDateString('en-US', {
            month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
        });
    };

    return (
        <div style={styles.layout}>
            {/* ─── Sidebar: Patient List ─── */}
            <div style={styles.sidebar}>
                <div style={styles.sidebarHeader}>
                    <h2 style={styles.sidebarTitle}>👨‍⚕️ Clinician Dashboard</h2>
                    <button onClick={onLogout} style={styles.logoutBtn}>Logout</button>
                </div>
                <input
                    type="text"
                    placeholder="🔍 Search patients..."
                    value={search}
                    onChange={e => setSearch(e.target.value)}
                    style={styles.searchInput}
                />
                <div style={styles.patientList}>
                    {loading ? (
                        <div style={styles.emptyMsg}>Loading patients...</div>
                    ) : filtered.length === 0 ? (
                        <div style={styles.emptyMsg}>No patients found</div>
                    ) : (
                        filtered.map(p => (
                            <div
                                key={p.id}
                                onClick={() => selectPatient(p)}
                                style={{
                                    ...styles.patientCard,
                                    ...(selectedPatient?.id === p.id ? styles.patientCardActive : {}),
                                }}
                            >
                                <div style={styles.avatar}>
                                    {p.full_name ? p.full_name.charAt(0).toUpperCase() : p.username.charAt(0).toUpperCase()}
                                </div>
                                <div style={styles.patientInfo}>
                                    <span style={styles.patientName}>{p.full_name || p.username}</span>
                                    <span style={styles.patientMeta}>
                                        @{p.username} · {p.session_count} session{p.session_count !== 1 ? 's' : ''}
                                    </span>
                                </div>
                            </div>
                        ))
                    )}
                </div>
            </div>

            {/* ─── Main: Sessions ─── */}
            <div style={styles.main}>
                {!selectedPatient ? (
                    <div style={styles.placeholder}>
                        <span style={{ fontSize: '52px' }}>👈</span>
                        <h3 style={{ color: '#374151', margin: '16px 0 8px' }}>Select a patient</h3>
                        <p style={{ color: 'var(--text-muted)' }}>Choose a patient from the sidebar to view their sessions</p>
                    </div>
                ) : (
                    <>
                        <div style={styles.mainHeader}>
                            <h2 style={styles.mainTitle}>
                                {selectedPatient.full_name || selectedPatient.username}'s Sessions
                            </h2>
                            <span style={styles.mainMeta}>
                                {selectedPatient.email} · Registered {formatDate(selectedPatient.created_at)}
                            </span>
                        </div>

                        {sessions.length === 0 ? (
                            <div style={styles.placeholder}>
                                <span style={{ fontSize: '40px' }}>📭</span>
                                <p style={{ color: 'var(--text-muted)', marginTop: '12px' }}>No sessions recorded yet</p>
                            </div>
                        ) : (
                            <div style={styles.sessionGrid}>
                                {sessions.map(s => (
                                    <div key={s.id} style={styles.sessionCard} onClick={() => viewSession(s.id)}>
                                        <div style={styles.sessionTop}>
                                            <span style={{
                                                ...styles.badge,
                                                backgroundColor: SEVERITY_COLORS[s.final_severity] || 'var(--text-muted)',
                                            }}>
                                                {s.final_severity}
                                            </span>
                                            <span style={styles.sessionDate}>{formatDate(s.end_time)}</span>
                                        </div>
                                        <div style={styles.sessionBody}>
                                            <span style={{ fontSize: '24px' }}>
                                                {EMOTION_EMOJI[s.dominant_emotion?.toLowerCase()] || '🔵'}
                                            </span>
                                            <span style={styles.sessionEmotion}>{s.dominant_emotion}</span>
                                        </div>
                                        <div style={styles.sessionStats}>
                                            <span>📊 {s.analysis_count} analyses</span>
                                            <span>🔄 {s.turn_count} turns</span>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        )}
                    </>
                )}
            </div>

            {viewingReport && (
                <EmotionReport analyses={viewingReport} onClose={() => setViewingReport(null)} />
            )}
        </div>
    );
};

const styles: Record<string, React.CSSProperties> = {
    layout: {
        display: 'flex', height: '100vh', fontFamily: "'Inter', -apple-system, sans-serif",
        background: 'var(--bg-main)',
    },
    // Sidebar
    sidebar: {
        width: '320px', background: 'var(--bg-card)', borderRight: '1px solid #E5E7EB',
        display: 'flex', flexDirection: 'column', flexShrink: 0,
    },
    sidebarHeader: {
        padding: '20px', borderBottom: '1px solid #E5E7EB',
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
    },
    sidebarTitle: { fontSize: '16px', fontWeight: 700, color: 'var(--text-main)', margin: 0 },
    logoutBtn: {
        background: 'var(--bg-card)', border: '1px solid #E5E7EB', borderRadius: '8px',
        padding: '6px 12px', cursor: 'pointer', fontSize: '12px', fontWeight: 500, color: 'var(--text-muted)',
    },
    searchInput: {
        margin: '12px 16px', padding: '10px 14px', borderRadius: '10px',
        border: '1.5px solid #E5E7EB', fontSize: '13px', outline: 'none',
        fontFamily: "'Inter', sans-serif",
    },
    patientList: { flex: 1, overflowY: 'auto', padding: '0 12px 12px' },
    patientCard: {
        display: 'flex', alignItems: 'center', gap: '12px', padding: '12px',
        borderRadius: '12px', cursor: 'pointer', marginBottom: '4px',
        transition: 'background 0.15s',
    },
    patientCardActive: { background: '#EEF2FF' },
    avatar: {
        width: '40px', height: '40px', borderRadius: '50%',
        background: 'linear-gradient(135deg, #6366F1, #8B5CF6)', color: 'var(--bg-card)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontSize: '16px', fontWeight: 700, flexShrink: 0,
    },
    patientInfo: { display: 'flex', flexDirection: 'column' },
    patientName: { fontSize: '14px', fontWeight: 600, color: 'var(--text-main)' },
    patientMeta: { fontSize: '11px', color: 'var(--text-muted)' },
    emptyMsg: { textAlign: 'center', padding: '30px', color: 'var(--text-muted)', fontSize: '13px' },

    // Main
    main: { flex: 1, overflowY: 'auto', padding: '24px 32px' },
    mainHeader: { marginBottom: '24px' },
    mainTitle: { fontSize: '22px', fontWeight: 700, color: 'var(--text-main)', margin: '0 0 4px' },
    mainMeta: { fontSize: '13px', color: 'var(--text-muted)' },
    placeholder: {
        display: 'flex', flexDirection: 'column', alignItems: 'center',
        justifyContent: 'center', height: '60%', textAlign: 'center',
    },
    sessionGrid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: '16px' },
    sessionCard: {
        background: 'var(--bg-card)', borderRadius: '16px', padding: '18px',
        boxShadow: '0 2px 10px rgba(0,0,0,0.04)', border: '1px solid #F3F4F6',
        cursor: 'pointer',
    },
    sessionTop: {
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px',
    },
    badge: {
        padding: '4px 10px', borderRadius: '6px', fontSize: '10px',
        fontWeight: 800, color: 'var(--bg-card)', letterSpacing: '0.05em',
    },
    sessionDate: { fontSize: '11px', color: 'var(--text-muted)' },
    sessionBody: { display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '10px' },
    sessionEmotion: { fontSize: '15px', fontWeight: 600, color: 'var(--text-main)', textTransform: 'capitalize' },
    sessionStats: { display: 'flex', gap: '12px', fontSize: '11px', color: 'var(--text-muted)' },
};
