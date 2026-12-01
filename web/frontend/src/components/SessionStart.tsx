/**
 * Session Start Component — Video Upload UI
 * 
 * User uploads a video → system analyzes face + voice + text emotions.
 */

import React, { useState, useRef, useCallback, useEffect } from 'react';
import { VideoRecorderModal } from './VideoRecorderModal';

interface Props {
    onVideoAnalyzed: (result: any) => void;
    onBack?: () => void;
    loading: boolean;
}

interface ModelStatus {
    face: string; voice: string; text: string; stt: string;
    all_ready: boolean; elapsed: number;
}

export const SessionStart: React.FC<Props> = ({ onVideoAnalyzed, onBack, loading }) => {
    const [dragOver, setDragOver] = useState(false);
    const [uploading, setUploading] = useState(false);
    const [progress, setProgress] = useState('');
    const [error, setError] = useState('');
    const [isRecorderOpen, setIsRecorderOpen] = useState(false);
    const fileInputRef = useRef<HTMLInputElement>(null);
    const [modelStatus, setModelStatus] = useState<ModelStatus | null>(null);

    // Poll model loading status
    useEffect(() => {
        let active = true;
        const poll = async () => {
            try {
                const res = await fetch('http://127.0.0.1:8000/api/models/status');
                if (res.ok && active) {
                    const data = await res.json();
                    setModelStatus(data);
                    if (data.all_ready) return; // Stop polling
                }
            } catch { /* backend not ready yet */ }
            if (active) setTimeout(poll, 2000);
        };
        poll();
        return () => { active = false; };
    }, []);


    const handleFile = useCallback(async (file: File) => {
        // Validate
        const validTypes = ['video/mp4', 'video/webm', 'video/avi', 'video/quicktime', 'video/x-matroska'];
        if (!validTypes.some(_t => file.type.startsWith('video/'))) {
            setError('Please upload a video file (.mp4, .webm, .mov, .avi)');
            return;
        }

        if (file.size > 100 * 1024 * 1024) {
            setError('Video must be under 100MB');
            return;
        }

        setError('');
        setUploading(true);
        setProgress('Uploading video...');

        try {
            const formData = new FormData();
            formData.append('video', file);

            setProgress('Analyzing face, voice, and text emotions...');

            const response = await fetch('/api/multimodal/analyze-video', {
                method: 'POST',
                body: formData,
            });

            if (!response.ok) {
                const err = await response.json().catch(() => ({ detail: 'Upload failed' }));
                throw new Error(err.detail || `HTTP ${response.status}`);
            }

            const result = await response.json();
            setProgress('Analysis complete!');

            // Pass result to parent
            setTimeout(() => onVideoAnalyzed(result), 500);

        } catch (err: any) {
            console.error('Video upload error:', err);
            setError(err.message || 'Failed to analyze video. Please try again.');
            setUploading(false);
            setProgress('');
        }
    }, [onVideoAnalyzed]);

    const handleDrop = useCallback((e: React.DragEvent) => {
        e.preventDefault();
        setDragOver(false);
        const file = e.dataTransfer.files[0];
        if (file) handleFile(file);
    }, [handleFile]);

    const handleDragOver = (e: React.DragEvent) => {
        e.preventDefault();
        setDragOver(true);
    };

    const handleDragLeave = () => setDragOver(false);

    const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
        const file = e.target.files?.[0];
        if (file) handleFile(file);
    };

    return (
        <>
            {onBack && (
                <div style={styles.headerRow}>
                    <button onClick={onBack} style={styles.backButton}>
                        ← Back to History
                    </button>
                </div>
            )}

            <div style={styles.container}>
                <h2 style={styles.title}>Start a Session</h2>
                <p style={styles.subtitle}>
                    Upload a short video. Our clinical AI will analyze your facial expressions,
                    vocal tone, and speech to establish a baseline emotional state.
                </p>

                {/* Model Loading Status */}
                {modelStatus && !modelStatus.all_ready && (
                    <div style={modelStyles.panel}>
                        <div style={modelStyles.title}>⏳ Loading AI Models...</div>
                        <div style={modelStyles.grid}>
                            {(['face', 'voice', 'text', 'stt'] as const).map(key => {
                                const label = { face: '😊 Face', voice: '🎤 Voice', text: '📝 Text', stt: '🗣️ Speech' }[key];
                                const status = modelStatus[key];
                                const ready = status === 'ready';
                                return (
                                    <div key={key} style={{ ...modelStyles.item, ...(ready ? modelStyles.itemReady : {}) }}>
                                        <span>{ready ? '✅' : '⏳'}</span>
                                        <span>{label}</span>
                                    </div>
                                );
                            })}
                        </div>
                        <div style={modelStyles.hint}>Please wait — first-time startup takes ~45s</div>
                    </div>
                )}
                {modelStatus?.all_ready && (
                    <div style={modelStyles.readyBadge}>
                        🚀 All models loaded — Ready! ({modelStatus.elapsed}s)
                    </div>
                )}

                {!uploading ? (
                    <>
                        <div style={styles.actionCards}>
                            <div
                                style={styles.actionCardPrimary}
                                onClick={() => setIsRecorderOpen(true)}
                            >
                                <div style={styles.actionIcon}>🎥</div>
                                <div style={styles.actionTitle}>Record Video</div>
                                <div style={styles.actionDesc}>Record a 30-second message</div>
                            </div>

                            <div
                                style={{
                                    ...styles.actionCardSecondary,
                                    ...(dragOver ? styles.dropZoneActive : {}),
                                }}
                                onDrop={handleDrop}
                                onDragOver={handleDragOver}
                                onDragLeave={handleDragLeave}
                                onClick={() => fileInputRef.current?.click()}
                            >
                                <div style={styles.actionIconSecondary}>📁</div>
                                <div style={styles.actionTitle}>Upload File</div>
                                <div style={styles.actionDesc}>
                                    {dragOver ? 'Drop it here' : 'MP4, WebM, MOV (Max 100MB)'}
                                </div>
                                <input
                                    ref={fileInputRef}
                                    type="file"
                                    accept="video/*"
                                    onChange={handleFileSelect}
                                    style={{ display: 'none' }}
                                />
                            </div>
                        </div>

                        <div style={styles.infoCards}>
                            <div style={styles.infoCard}>
                                <span style={styles.infoIcon}>😊</span>
                                <span style={styles.infoLabel}>Face</span>
                                <span style={styles.infoDesc}>Facial expression analysis</span>
                            </div>
                            <div style={styles.infoCard}>
                                <span style={styles.infoIcon}>🎤</span>
                                <span style={styles.infoLabel}>Voice</span>
                                <span style={styles.infoDesc}>Vocal tone & pitch analysis</span>
                            </div>
                            <div style={styles.infoCard}>
                                <span style={styles.infoIcon}>📝</span>
                                <span style={styles.infoLabel}>Text</span>
                                <span style={styles.infoDesc}>Speech content analysis</span>
                            </div>
                        </div>
                    </>
                ) : (
                    <div style={styles.processingContainer}>
                        <div style={styles.spinner} />
                        <p style={styles.processingText}>{progress}</p>
                        <div style={styles.processingSteps}>
                            <Step label="Extracting audio & video frames" active={progress.includes('Uploading') || progress.includes('Analyzing')} />
                            <Step label="Analyzing facial expressions" active={progress.includes('Analyzing')} />
                            <Step label="Analyzing vocal tone" active={progress.includes('Analyzing')} />
                            <Step label="Analyzing speech content" active={progress.includes('Analyzing')} />
                            <Step label="Fusing multimodal emotions" active={progress.includes('Analyzing')} />
                        </div>
                    </div>
                )}

                {error && <p style={styles.error}>{error}</p>}
            </div>

            <VideoRecorderModal
                isOpen={isRecorderOpen}
                onClose={() => setIsRecorderOpen(false)}
                onRecordComplete={handleFile}
            />
        </>
    );
};

const Step: React.FC<{ label: string; active: boolean }> = ({ label, active }) => (
    <div style={{
        display: 'flex', alignItems: 'center', gap: '8px',
        padding: '6px 0', color: active ? '#4F46E5' : 'var(--text-muted)',
        fontSize: '13px', transition: 'color 0.3s',
    }}>
        <span style={{
            width: '8px', height: '8px', borderRadius: '50%',
            backgroundColor: active ? '#4F46E5' : '#D1D5DB',
            transition: 'background-color 0.3s',
            animation: active ? 'pulse 1.5s infinite' : 'none',
        }} />
        {label}
    </div>
);

const styles: Record<string, React.CSSProperties> = {
    container: {
        maxWidth: '800px',
        margin: '20px auto',
        padding: '24px',
        textAlign: 'center',
    },
    headerRow: {
        display: 'flex',
        justifyContent: 'flex-start',
        marginBottom: '20px',
        width: '100%',
        maxWidth: '800px',
        margin: '0 auto',
    },
    backButton: {
        background: 'var(--bg-card)', border: '1px solid var(--border-main)', borderRadius: '8px',
        padding: '8px 14px', cursor: 'pointer', fontSize: '14px', fontWeight: 500,
        color: 'var(--text-muted)', boxShadow: '0 1px 2px rgba(0,0,0,0.05)',
        display: 'flex', alignItems: 'center', gap: '6px'
    },
    title: {
        fontSize: '36px',
        fontWeight: 800,
        marginBottom: '12px',
        letterSpacing: '-0.02em',
        background: 'linear-gradient(135deg, #4F46E5, #7C3AED, #EC4899)',
        WebkitBackgroundClip: 'text',
        WebkitTextFillColor: 'transparent',
    },
    subtitle: {
        fontSize: '17px',
        color: 'var(--text-muted)',
        marginBottom: '40px',
        lineHeight: 1.6,
        maxWidth: '600px',
        marginLeft: 'auto',
        marginRight: 'auto',
    },
    dropZone: {
        border: '2px dashed #D1D5DB',
        borderRadius: '24px',
        padding: '48px 32px',
        cursor: 'pointer',
        transition: 'all 0.3s cubic-bezier(0.4, 0, 0.2, 1)',
        background: 'linear-gradient(135deg, #F9FAFB 0%, #F3F4F6 100%)',
        marginBottom: '32px',
    },
    dropZoneActive: {
        border: '2px dashed #4F46E5',
        background: 'linear-gradient(135deg, #EEF2FF 0%, #E0E7FF 100%)',
        transform: 'scale(1.02)',
    },
    dropIcon: {
        fontSize: '56px',
        marginBottom: '16px',
    },
    dropTitle: {
        fontSize: '22px',
        fontWeight: 700,
        color: 'var(--text-main)',
        marginBottom: '8px',
    },
    dropDesc: {
        fontSize: '15px',
        color: 'var(--text-muted)',
        marginBottom: '8px',
    },
    dropFormats: {
        fontSize: '12px',
        color: 'var(--text-muted)',
    },
    actionCards: {
        display: 'grid',
        gridTemplateColumns: '1fr 1fr',
        gap: '20px',
        marginBottom: '30px',
    },
    actionCardPrimary: {
        backgroundColor: '#4F46E5',
        color: 'white',
        borderRadius: '16px',
        padding: '30px 20px',
        cursor: 'pointer',
        boxShadow: '0 4px 6px -1px rgba(79, 70, 229, 0.3), 0 2px 4px -1px rgba(79, 70, 229, 0.15)',
        transition: 'transform 0.2s, box-shadow 0.2s',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
    },
    actionCardSecondary: {
        backgroundColor: 'white',
        color: '#1F2937',
        border: '2px dashed #E5E7EB',
        borderRadius: '16px',
        padding: '30px 20px',
        cursor: 'pointer',
        transition: 'all 0.2s',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
    },
    actionIcon: {
        fontSize: '48px',
        marginBottom: '12px',
        lineHeight: 1,
    },
    actionIconSecondary: {
        fontSize: '48px',
        marginBottom: '12px',
        lineHeight: 1,
        opacity: 0.8,
    },
    actionTitle: {
        fontSize: '20px',
        fontWeight: 600,
        marginBottom: '8px',
    },
    actionDesc: {
        fontSize: '14px',
        opacity: 0.9,
    },
    infoCards: {
        display: 'flex',
        justifyContent: 'center',
        gap: '16px',
        flexWrap: 'wrap' as const,
    },
    infoCard: {
        display: 'flex',
        flexDirection: 'column' as const,
        alignItems: 'center',
        padding: '20px 24px',
        borderRadius: '16px',
        background: 'var(--bg-card)',
        border: '1px solid #E5E7EB',
        boxShadow: '0 2px 8px rgba(0,0,0,0.04)',
        minWidth: '140px',
    },
    infoIcon: { fontSize: '28px', marginBottom: '8px' },
    infoLabel: { fontSize: '15px', fontWeight: 700, color: 'var(--text-main)', marginBottom: '4px' },
    infoDesc: { fontSize: '12px', color: 'var(--text-muted)' },
    processingContainer: {
        padding: '48px 32px',
        textAlign: 'center' as const,
    },
    spinner: {
        width: '48px',
        height: '48px',
        border: '4px solid #E5E7EB',
        borderTop: '4px solid #4F46E5',
        borderRadius: '50%',
        margin: '0 auto 20px',
        animation: 'spin 1s linear infinite',
    },
    processingText: {
        fontSize: '18px',
        fontWeight: 600,
        color: '#4F46E5',
        marginBottom: '24px',
    },
    processingSteps: {
        display: 'inline-flex',
        flexDirection: 'column' as const,
        alignItems: 'flex-start',
        gap: '4px',
    },
    error: {
        color: '#EF4444',
        marginTop: '16px',
        fontSize: '14px',
        fontWeight: 500,
    },
};

const modelStyles: Record<string, React.CSSProperties> = {
    panel: {
        maxWidth: '500px', margin: '0 auto 20px', padding: '16px 20px',
        background: 'linear-gradient(135deg, #EEF2FF, #F0F9FF)', border: '1.5px solid #C7D2FE',
        borderRadius: '14px', textAlign: 'center',
    },
    title: { fontSize: '14px', fontWeight: 700, color: '#4338CA', marginBottom: '12px' },
    grid: { display: 'flex', justifyContent: 'center', gap: '10px', flexWrap: 'wrap' },
    item: {
        display: 'flex', alignItems: 'center', gap: '6px', padding: '6px 14px',
        borderRadius: '10px', background: 'var(--bg-card)', fontSize: '13px', fontWeight: 500,
        color: 'var(--text-muted)', border: '1px solid #E5E7EB',
    },
    itemReady: { background: '#ECFDF5', borderColor: '#A7F3D0', color: '#059669' },
    hint: { fontSize: '11px', color: 'var(--text-muted)', marginTop: '10px' },
    readyBadge: {
        maxWidth: '500px', margin: '0 auto 20px', padding: '10px 16px',
        background: '#ECFDF5', border: '1.5px solid #A7F3D0', borderRadius: '12px',
        textAlign: 'center', fontSize: '13px', fontWeight: 600, color: '#059669',
    },
};

