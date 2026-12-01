/**
 * EmotionReport — Visual report panel with charts for emotion analysis results
 *
 * Shows:
 *  - Radar chart: emotion distribution (aggregated across all analyses)
 *  - Bar chart: per-modality breakdown (latest analysis)
 *  - Line chart: valence trend over time
 *  - Summary stats cards
 */

import React from 'react';
import {
    Chart as ChartJS,
    RadialLinearScale,
    PointElement,
    LineElement,
    Filler,
    Tooltip,
    Legend,
    CategoryScale,
    LinearScale,
    BarElement,
    ArcElement,
} from 'chart.js';
import { Radar, Bar, Line } from 'react-chartjs-2';
import type { AnalysisResult } from '../types';

// Register Chart.js components
ChartJS.register(
    RadialLinearScale, PointElement, LineElement, Filler, Tooltip, Legend,
    CategoryScale, LinearScale, BarElement, ArcElement
);

interface EmotionReportProps {
    analyses: AnalysisResult[];
    onClose: () => void;
}

const EMOTION_COLORS: Record<string, string> = {
    happiness: 'rgba(52, 211, 153, 0.7)',
    sadness: 'rgba(96, 165, 250, 0.7)',
    anger: 'rgba(248, 113, 113, 0.7)',
    fear: 'rgba(167, 139, 250, 0.7)',
    surprise: 'rgba(251, 191, 36, 0.7)',
    disgust: 'rgba(244, 114, 182, 0.7)',
    neutral: 'rgba(156, 163, 175, 0.7)',
};

const EMOTION_BORDERS: Record<string, string> = {
    happiness: 'rgba(16, 185, 129, 1)',
    sadness: 'rgba(59, 130, 246, 1)',
    anger: 'rgba(239, 68, 68, 1)',
    fear: 'rgba(139, 92, 246, 1)',
    surprise: 'rgba(245, 158, 11, 1)',
    disgust: 'rgba(236, 72, 153, 1)',
    neutral: 'rgba(107, 114, 128, 1)',
};

const EMOTION_EMOJI: Record<string, string> = {
    happiness: '😊', sadness: '😢', anger: '😠', fear: '😰',
    surprise: '😲', disgust: '🤢', neutral: '😐',
};

export const EmotionReport: React.FC<EmotionReportProps> = ({ analyses, onClose }) => {
    if (analyses.length === 0) {
        return (
            <div style={styles.overlay} onClick={onClose}>
                <div style={styles.panel} onClick={e => e.stopPropagation()}>
                    <div style={styles.header}>
                        <h2 style={styles.title}>📊 Emotion Report</h2>
                        <button onClick={onClose} style={styles.closeBtn}>✕</button>
                    </div>
                    <p style={styles.empty}>No analysis data yet. Upload a video to see your report.</p>
                </div>
            </div>
        );
    }

    // ─── Aggregate emotion counts ──────────────────────────────────
    const emotionCounts: Record<string, number> = {};
    const emotions = ['happiness', 'sadness', 'anger', 'fear', 'surprise', 'disgust', 'neutral'];
    emotions.forEach(e => emotionCounts[e] = 0);

    analyses.forEach(a => {
        const fused = a.fused_emotion?.toLowerCase() || '';
        if (emotionCounts[fused] !== undefined) emotionCounts[fused]++;
    });

    // ─── Radar chart: emotion distribution ─────────────────────────
    const radarData = {
        labels: emotions.map(e => `${EMOTION_EMOJI[e] || ''} ${e.charAt(0).toUpperCase() + e.slice(1)}`),
        datasets: [{
            label: 'Emotion Frequency',
            data: emotions.map(e => emotionCounts[e]),
            backgroundColor: 'rgba(99, 102, 241, 0.2)',
            borderColor: 'rgba(99, 102, 241, 1)',
            borderWidth: 2,
            pointBackgroundColor: emotions.map(e => EMOTION_BORDERS[e] || '#6366F1'),
            pointBorderColor: '#fff',
            pointBorderWidth: 2,
            pointRadius: 3,
        }],
    };

    const radarOptions = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
            r: {
                beginAtZero: true,
                ticks: { stepSize: 1, font: { size: 9 } },
                pointLabels: { font: { size: 10, weight: 600 as const } },
                grid: { color: 'rgba(0,0,0,0.06)' },
            },
        },
    };

    // ─── Bar chart: latest modality breakdown ──────────────────────
    const latest = analyses[analyses.length - 1];
    const modalities = [
        { label: '😊 Face', emotion: latest.face?.emotion || 'unknown', confidence: latest.face?.confidence || 0 },
        { label: '🎤 Voice', emotion: latest.voice?.emotion || 'unknown', confidence: latest.voice?.confidence || 0 },
        { label: '📝 Text', emotion: latest.text?.emotion || 'unknown', confidence: latest.text?.confidence || 0 },
    ];

    const barData = {
        labels: modalities.map(m => m.label),
        datasets: [{
            label: 'Confidence',
            data: modalities.map(m => Math.round(m.confidence * 100)),
            backgroundColor: modalities.map(m => EMOTION_COLORS[m.emotion] || 'rgba(156,163,175,0.7)'),
            borderColor: modalities.map(m => EMOTION_BORDERS[m.emotion] || 'rgba(107,114,128,1)'),
            borderWidth: 2,
            borderRadius: 6,
            barPercentage: 0.6,
        }],
    };

    const barOptions = {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: 'y' as const,
        plugins: { legend: { display: false } },
        scales: {
            x: { beginAtZero: true, max: 100, ticks: { callback: (v: any) => `${v}%`, font: { size: 9 } }, grid: { color: 'rgba(0,0,0,0.04)' } },
            y: { grid: { display: false }, ticks: { font: { size: 11, weight: 600 as const } } },
        },
    };

    // ─── Line chart: valence trend ─────────────────────────────────
    const valenceData = {
        labels: analyses.map((_, i) => `#${i + 1}`),
        datasets: [{
            label: 'Valence',
            data: analyses.map(a => a.valence ?? 0),
            borderColor: 'rgba(99, 102, 241, 1)',
            backgroundColor: 'rgba(99, 102, 241, 0.1)',
            fill: true,
            tension: 0.4,
            pointRadius: 4,
            pointBackgroundColor: analyses.map(a => {
                const v = a.valence ?? 0;
                if (v > 0.3) return '#10B981';
                if (v < -0.3) return '#EF4444';
                return '#F59E0B';
            }),
            pointBorderColor: '#fff',
            pointBorderWidth: 2,
        }],
    };

    const lineOptions = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
            y: {
                min: -1, max: 1, ticks: { stepSize: 0.5, font: { size: 9 } }, grid: { color: 'rgba(0,0,0,0.04)' },
                title: { display: true, text: 'Valence (neg ← → pos)', font: { size: 9 } }
            },
            x: { grid: { display: false }, title: { display: true, text: 'Analysis #', font: { size: 9 } } },
        },
    };

    // ─── Summary stats ─────────────────────────────────────────────
    const avgValence = analyses.reduce((s, a) => s + (a.valence ?? 0), 0) / analyses.length;
    const avgConfidence = analyses.reduce((s, a) => s + (a.fused_confidence ?? 0), 0) / analyses.length;
    const dominantEmotion = Object.entries(emotionCounts).sort((a, b) => b[1] - a[1])[0];

    // Show max 4 timeline items to prevent overflow
    const timelineItems = analyses.slice(-4);

    return (
        <div style={styles.overlay} onClick={onClose}>
            <div style={styles.panel} onClick={e => e.stopPropagation()}>
                {/* Header */}
                <div style={styles.header}>
                    <h2 style={styles.title}>📊 Emotion Analysis Report</h2>
                    <button onClick={onClose} style={styles.closeBtn}>✕</button>
                </div>

                <div style={styles.body}>
                    {/* ═══ TOP ROW: Stats + Radar + Modality Bar ═══ */}
                    <div style={styles.topRow}>
                        {/* Stats column */}
                        <div style={styles.statsCol}>
                            <div style={styles.statCard}>
                                <span style={styles.statEmoji}>{EMOTION_EMOJI[dominantEmotion[0]] || '🔵'}</span>
                                <span style={styles.statValue}>{dominantEmotion[0]}</span>
                                <span style={styles.statLabel}>Dominant</span>
                            </div>
                            <div style={styles.statCard}>
                                <span style={styles.statEmoji}>{avgValence >= 0 ? '🌤️' : '🌧️'}</span>
                                <span style={styles.statValue}>{avgValence.toFixed(2)}</span>
                                <span style={styles.statLabel}>Avg Valence</span>
                            </div>
                            <div style={styles.statCard}>
                                <span style={styles.statEmoji}>🎯</span>
                                <span style={styles.statValue}>{(avgConfidence * 100).toFixed(0)}%</span>
                                <span style={styles.statLabel}>Confidence</span>
                            </div>
                            <div style={styles.statCard}>
                                <span style={styles.statEmoji}>📹</span>
                                <span style={styles.statValue}>{analyses.length}</span>
                                <span style={styles.statLabel}>Analyses</span>
                            </div>
                        </div>

                        {/* Radar chart */}
                        <div style={styles.chartCard}>
                            <h3 style={styles.chartTitle}>Emotion Distribution</h3>
                            <div style={styles.chartFill}>
                                <Radar data={radarData} options={radarOptions} />
                            </div>
                        </div>

                        {/* Modality bar chart */}
                        <div style={styles.chartCard}>
                            <h3 style={styles.chartTitle}>Modality Breakdown</h3>
                            <div style={styles.modalityLabels}>
                                {modalities.map((m, i) => (
                                    <span key={i} style={{
                                        ...styles.modalityTag,
                                        backgroundColor: EMOTION_COLORS[m.emotion] || 'var(--border-main)',
                                        color: 'var(--text-main)',
                                    }}>
                                        {m.label}: {m.emotion}
                                    </span>
                                ))}
                            </div>
                            <div style={styles.chartFill}>
                                <Bar data={barData} options={barOptions} />
                            </div>
                        </div>
                    </div>

                    {/* ═══ BOTTOM ROW: Valence Trend + Timeline ═══ */}
                    <div style={styles.bottomRow}>
                        {/* Valence line chart */}
                        <div style={styles.chartCardWide}>
                            <h3 style={styles.chartTitle}>Emotional Valence Over Time</h3>
                            <p style={styles.chartSubtitle}>
                                Positive = pleasant · Negative = unpleasant
                            </p>
                            <div style={styles.chartFill}>
                                <Line data={valenceData} options={lineOptions} />
                            </div>
                        </div>

                        {/* Timeline */}
                        <div style={styles.chartCardTimeline}>
                            <h3 style={styles.chartTitle}>Analysis Timeline</h3>
                            <p style={styles.chartSubtitle}>
                                {analyses.length > 4 ? `Latest 4 of ${analyses.length}` : `${analyses.length} analyses`}
                            </p>
                            <div style={styles.timeline}>
                                {timelineItems.map((a, i) => (
                                    <div key={i} style={styles.timelineItem}>
                                        <div style={{
                                            ...styles.timelineDot,
                                            backgroundColor: EMOTION_BORDERS[a.fused_emotion?.toLowerCase() || 'neutral'],
                                        }} />
                                        <div style={styles.timelineContent}>
                                            <span style={styles.timelineEmotion}>
                                                {EMOTION_EMOJI[a.fused_emotion?.toLowerCase() || ''] || '🔵'}{' '}
                                                {a.fused_emotion}
                                            </span>
                                            <span style={styles.timelineDetail}>
                                                Conf: {((a.fused_confidence ?? 0) * 100).toFixed(0)}% · Val: {(a.valence ?? 0).toFixed(2)}
                                            </span>
                                            {a.transcript && (
                                                <span style={styles.timelineTranscript}>
                                                    "{a.transcript.slice(0, 50)}{a.transcript.length > 50 ? '...' : ''}"
                                                </span>
                                            )}
                                        </div>
                                    </div>
                                ))}
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
};

// ═══ Styles ═════════════════════════════════════════════════════════════

const styles: Record<string, React.CSSProperties> = {
    overlay: {
        position: 'fixed', inset: 0, backgroundColor: 'rgba(0,0,0,0.5)',
        display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 1000,
        backdropFilter: 'blur(6px)',
    },
    panel: {
        width: '96vw', maxWidth: '1400px', height: '96vh', maxHeight: '900px',
        backgroundColor: '#FAFBFC', boxShadow: '0 25px 60px rgba(0,0,0,0.2)',
        borderRadius: '16px',
        display: 'flex', flexDirection: 'column', overflow: 'hidden',
        fontFamily: "'Inter', -apple-system, sans-serif",
    },
    header: {
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '12px 24px', borderBottom: '1px solid #E5E7EB',
        background: 'linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%)',
        borderRadius: '16px 16px 0 0', flexShrink: 0,
    },
    title: { fontSize: '16px', fontWeight: 700, color: '#fff', margin: 0 },
    closeBtn: {
        background: 'rgba(255,255,255,0.2)', border: 'none', borderRadius: '8px',
        width: '30px', height: '30px', display: 'flex', alignItems: 'center',
        justifyContent: 'center', cursor: 'pointer', color: '#fff',
        fontSize: '14px', fontWeight: 600, transition: 'background 0.2s',
    },
    body: {
        flex: 1, padding: '12px 16px',
        display: 'flex', flexDirection: 'column', gap: '10px',
        overflow: 'hidden', minHeight: 0,
    },
    empty: { textAlign: 'center', color: 'var(--text-muted)', padding: '60px 20px', fontSize: '15px' },

    // ─── TOP ROW: Stats | Radar | Bar ───
    topRow: {
        display: 'grid', gridTemplateColumns: '140px 1fr 1fr', gap: '10px',
        flex: 1, minHeight: 0,
    },

    // Stats column (vertical stack)
    statsCol: {
        display: 'flex', flexDirection: 'column', gap: '6px',
        justifyContent: 'center',
    },
    statCard: {
        background: 'var(--bg-card)', borderRadius: '10px', padding: '8px 6px',
        display: 'flex', flexDirection: 'column', alignItems: 'center',
        boxShadow: '0 1px 4px rgba(0,0,0,0.06)', border: '1px solid #F3F4F6',
    },
    statEmoji: { fontSize: '16px', marginBottom: '1px' },
    statValue: { fontSize: '13px', fontWeight: 700, color: 'var(--text-main)', textTransform: 'capitalize' },
    statLabel: { fontSize: '9px', color: 'var(--text-muted)', fontWeight: 500 },

    // Chart cards
    chartCard: {
        background: 'var(--bg-card)', borderRadius: '12px', padding: '10px 12px',
        boxShadow: '0 2px 8px rgba(0,0,0,0.04)', border: '1px solid #F3F4F6',
        display: 'flex', flexDirection: 'column',
        overflow: 'hidden', minHeight: 0,
    },
    chartFill: {
        flex: 1, minHeight: 0, position: 'relative',
    },
    chartTitle: { fontSize: '12px', fontWeight: 700, color: 'var(--text-main)', margin: '0 0 2px', flexShrink: 0 },
    chartSubtitle: { fontSize: '9px', color: 'var(--text-muted)', margin: '0 0 6px', flexShrink: 0 },

    // ─── BOTTOM ROW: Valence + Timeline ───
    bottomRow: {
        display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '10px',
        flex: 1, minHeight: 0,
    },
    chartCardWide: {
        background: 'var(--bg-card)', borderRadius: '12px', padding: '10px 12px',
        boxShadow: '0 2px 8px rgba(0,0,0,0.04)', border: '1px solid #F3F4F6',
        display: 'flex', flexDirection: 'column',
        overflow: 'hidden', minHeight: 0,
    },
    chartCardTimeline: {
        background: 'var(--bg-card)', borderRadius: '12px', padding: '10px 12px',
        boxShadow: '0 2px 8px rgba(0,0,0,0.04)', border: '1px solid #F3F4F6',
        display: 'flex', flexDirection: 'column',
        overflow: 'hidden', minHeight: 0,
    },

    // Modality tags
    modalityLabels: { display: 'flex', gap: '4px', marginBottom: '6px', flexWrap: 'wrap', flexShrink: 0 },
    modalityTag: {
        fontSize: '9px', fontWeight: 600, padding: '2px 6px', borderRadius: '5px',
    },

    // Timeline
    timeline: { display: 'flex', flexDirection: 'column', gap: '8px', flex: 1, overflow: 'auto' },
    timelineItem: { display: 'flex', gap: '8px', alignItems: 'flex-start' },
    timelineDot: {
        width: '8px', height: '8px', borderRadius: '50%', marginTop: '4px', flexShrink: 0,
        boxShadow: '0 0 0 3px rgba(99, 102, 241, 0.15)',
    },
    timelineContent: { display: 'flex', flexDirection: 'column', gap: '1px' },
    timelineEmotion: { fontSize: '12px', fontWeight: 600, color: 'var(--text-main)', textTransform: 'capitalize' },
    timelineDetail: { fontSize: '10px', color: 'var(--text-muted)' },
    timelineTranscript: { fontSize: '9px', color: 'var(--text-muted)', fontStyle: 'italic', marginTop: '1px' },
};
