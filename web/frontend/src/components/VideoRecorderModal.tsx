import React, { useState, useRef, useEffect, useCallback } from 'react';

interface Props {
    isOpen: boolean;
    onClose: () => void;
    onRecordComplete: (file: File) => void;
}

type RecorderState = 'idle' | 'recording' | 'reviewing';

export const VideoRecorderModal: React.FC<Props> = ({ isOpen, onClose, onRecordComplete }) => {
    const [state, setState] = useState<RecorderState>('idle');
    const [recordingTime, setRecordingTime] = useState(0);
    const [error, setError] = useState<string>('');

    const videoRef = useRef<HTMLVideoElement>(null);
    const mediaRecorderRef = useRef<MediaRecorder | null>(null);
    const streamRef = useRef<MediaStream | null>(null);
    const chunksRef = useRef<BlobPart[]>([]);
    const timerRef = useRef<number | null>(null);
    const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
    const [recordedUrl, setRecordedUrl] = useState<string | null>(null);

    const MAX_RECORDING_TIME = 30; // 30 seconds

    // Clean up streams when modal closes
    useEffect(() => {
        if (!isOpen) {
            stopStream();
            resetState();
        } else {
            startCamera();
        }
        return () => stopStream();
    }, [isOpen]);

    const startCamera = async () => {
        setError('');
        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                video: { width: 1280, height: 720, facingMode: "user" },
                audio: true
            });
            streamRef.current = stream;
            if (videoRef.current) {
                videoRef.current.srcObject = stream;
                videoRef.current.play();
            }
        } catch (err: any) {
            console.error('Error accessing media devices.', err);
            setError('Could not access camera or microphone. Please check permissions.');
        }
    };

    const stopStream = () => {
        if (streamRef.current) {
            streamRef.current.getTracks().forEach(track => track.stop());
            streamRef.current = null;
        }
    };

    const startRecording = () => {
        if (!streamRef.current) return;

        chunksRef.current = [];
        const options = { mimeType: 'video/webm;codecs=vp8,opus' };

        try {
            const recorder = new MediaRecorder(streamRef.current, options);
            mediaRecorderRef.current = recorder;

            recorder.ondataavailable = (e) => {
                if (e.data.size > 0) chunksRef.current.push(e.data);
            };

            recorder.onstop = () => {
                const blob = new Blob(chunksRef.current, { type: 'video/webm' });
                const url = URL.createObjectURL(blob);
                setRecordedBlob(blob);
                setRecordedUrl(url);
                setState('reviewing');
                // Disconnect stream from live feed so we can show playback
                if (videoRef.current) {
                    videoRef.current.srcObject = null;
                    videoRef.current.src = url;
                    videoRef.current.play();
                }
            };

            recorder.start();
            setState('recording');
            setRecordingTime(0);

            timerRef.current = window.setInterval(() => {
                setRecordingTime(prev => {
                    if (prev >= MAX_RECORDING_TIME - 1) {
                        stopRecording();
                        return MAX_RECORDING_TIME;
                    }
                    return prev + 1;
                });
            }, 1000);

        } catch (err: any) {
            console.error('MediaRecorder error:', err);
            setError('Failed to start recording. Your browser might not support this format.');
        }
    };

    const stopRecording = useCallback(() => {
        if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
            mediaRecorderRef.current.stop();
        }
        if (timerRef.current) {
            clearInterval(timerRef.current);
            timerRef.current = null;
        }
    }, []);

    const handleRetake = () => {
        if (recordedUrl) URL.revokeObjectURL(recordedUrl);
        setRecordedBlob(null);
        setRecordedUrl(null);
        setState('idle');
        setRecordingTime(0);
        startCamera();
    };

    const handleSubmit = () => {
        if (recordedBlob) {
            const file = new File([recordedBlob], 'webcam-recording.webm', { type: 'video/webm' });
            onRecordComplete(file);
            onClose(); // Parent will handle the rest
        }
    };

    const resetState = () => {
        setState('idle');
        setRecordingTime(0);
        setError('');
        if (recordedUrl) URL.revokeObjectURL(recordedUrl);
        setRecordedBlob(null);
        setRecordedUrl(null);
        if (timerRef.current) clearInterval(timerRef.current);
    };

    if (!isOpen) return null;

    return (
        <div style={styles.overlay}>
            <div style={styles.modal}>
                <div style={styles.header}>
                    <h2 style={styles.title}>
                        {state === 'reviewing' ? 'Review Recording' : 'Record Video'}
                    </h2>
                    <button style={styles.closeBtn} onClick={onClose}>×</button>
                </div>

                <div style={styles.videoContainer}>
                    <video
                        ref={videoRef}
                        style={styles.video}
                        playsInline
                        muted={state !== 'reviewing'} // Mute while live to prevent feedback loop
                        controls={state === 'reviewing'}
                    />

                    {state === 'recording' && (
                        <div style={styles.recordingOverlay}>
                            <div style={styles.recordingIndicator}></div>
                            <span>00:{(MAX_RECORDING_TIME - recordingTime).toString().padStart(2, '0')}</span>
                        </div>
                    )}
                </div>

                {error && <p style={styles.error}>{error}</p>}

                <div style={styles.controls}>
                    {state === 'idle' && (
                        <button
                            style={{ ...styles.actionBtn, ...styles.recordBtn }}
                            onClick={startRecording}
                            disabled={!!error}
                        >
                            <span style={styles.recordIcon}></span> Record (Max 30s)
                        </button>
                    )}

                    {state === 'recording' && (
                        <button
                            style={{ ...styles.actionBtn, ...styles.stopBtn }}
                            onClick={stopRecording}
                        >
                            <span style={styles.stopIcon}></span> Stop Recording
                        </button>
                    )}

                    {state === 'reviewing' && (
                        <>
                            <button style={styles.secondaryBtn} onClick={handleRetake}>
                                Retake
                            </button>
                            <button style={{ ...styles.actionBtn, ...styles.submitBtn }} onClick={handleSubmit}>
                                ✨ Analyze Recording
                            </button>
                        </>
                    )}
                </div>
            </div>
        </div>
    );
};

const styles: Record<string, React.CSSProperties> = {
    overlay: {
        position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
        backgroundColor: 'rgba(0, 0, 0, 0.75)',
        display: 'flex', justifyContent: 'center', alignItems: 'center',
        zIndex: 1000, backdropFilter: 'blur(4px)',
    },
    modal: {
        backgroundColor: '#fff', borderRadius: '16px', padding: '24px',
        width: '90%', maxWidth: '720px', display: 'flex', flexDirection: 'column',
        boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04)',
    },
    header: {
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        marginBottom: '20px',
    },
    title: {
        margin: 0, fontSize: '1.25rem', fontWeight: 600, color: '#111827',
    },
    closeBtn: {
        background: 'none', border: 'none', fontSize: '1.5rem', cursor: 'pointer',
        color: '#6B7280', padding: '0 8px',
    },
    videoContainer: {
        position: 'relative', width: '100%', aspectRatio: '16/9',
        backgroundColor: '#000', borderRadius: '12px', overflow: 'hidden',
    },
    video: {
        width: '100%', height: '100%', objectFit: 'cover',
    },
    recordingOverlay: {
        position: 'absolute', top: '16px', right: '16px',
        backgroundColor: 'rgba(0, 0, 0, 0.6)', color: 'white',
        padding: '6px 12px', borderRadius: '20px', fontSize: '14px', fontWeight: 600,
        display: 'flex', alignItems: 'center', gap: '8px',
    },
    recordingIndicator: {
        width: '10px', height: '10px', backgroundColor: '#EF4444',
        borderRadius: '50%', animation: 'pulse 1.5s infinite',
    },
    controls: {
        display: 'flex', justifyContent: 'center', gap: '16px', marginTop: '24px',
    },
    actionBtn: {
        padding: '12px 24px', borderRadius: '8px', border: 'none',
        fontSize: '15px', fontWeight: 600, cursor: 'pointer',
        display: 'flex', alignItems: 'center', gap: '8px', transition: 'all 0.2s',
        color: 'white'
    },
    recordBtn: {
        backgroundColor: '#EF4444',
    },
    stopBtn: {
        backgroundColor: '#374151',
    },
    submitBtn: {
        backgroundColor: '#4F46E5',
    },
    secondaryBtn: {
        padding: '12px 24px', borderRadius: '8px', border: '1px solid #D1D5DB',
        fontSize: '15px', fontWeight: 600, cursor: 'pointer',
        backgroundColor: 'white', color: '#374151', transition: 'all 0.2s',
    },
    recordIcon: {
        width: '12px', height: '12px', backgroundColor: 'white', borderRadius: '50%',
    },
    stopIcon: {
        width: '12px', height: '12px', backgroundColor: 'white', borderRadius: '2px',
    },
    error: {
        color: '#EF4444', fontSize: '14px', marginTop: '16px', textAlign: 'center',
    }
};

// Add standard pulse styling to global CSS next session or just rely on inline standard pulse
// Note: React Native doesn't support keyframes this way, but standard React does require an injection or external CSS.
