/**
 * LoginPage — Login + Register with role selection
 *
 * Tabs: Login | Register
 * Register has role selector: Patient or Clinician
 * JWT stored in localStorage
 */

import React, { useState } from 'react';

const API_BASE = 'http://127.0.0.1:8000';

interface UserData {
    id: number;
    username: string;
    email: string;
    role: string;
    full_name: string;
}

interface LoginPageProps {
    onLogin: (token: string, user: UserData) => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({ onLogin }) => {
    const [tab, setTab] = useState<'login' | 'register'>('login');
    const [username, setUsername] = useState('');
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [fullName, setFullName] = useState('');
    const [role, setRole] = useState<'patient' | 'clinician'>('patient');
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError('');
        setLoading(true);

        try {
            const endpoint = tab === 'login' ? '/api/auth/login' : '/api/auth/register';
            const body = tab === 'login'
                ? { username, password }
                : { username, email, password, role, full_name: fullName };

            const res = await fetch(`${API_BASE}${endpoint}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });

            const data = await res.json();

            if (!res.ok) {
                throw new Error(data.detail || 'Authentication failed');
            }

            // Store token
            localStorage.setItem('miro_token', data.access_token);
            localStorage.setItem('miro_user', JSON.stringify(data.user));
            onLogin(data.access_token, data.user);

        } catch (err: any) {
            setError(err.message || 'Something went wrong');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div style={styles.container}>
            <div style={styles.card}>
                {/* Logo/Brand */}
                <div style={styles.brand}>
                    <span style={styles.logo}>🧠</span>
                    <h1 style={styles.brandTitle}>MIRO</h1>
                    <p style={styles.brandSub}>Multimodal Intelligent Response Orchestrator</p>
                </div>

                {/* Tabs */}
                <div style={styles.tabs}>
                    <button
                        onClick={() => { setTab('login'); setError(''); }}
                        style={tab === 'login' ? styles.tabActive : styles.tab}
                    >
                        Login
                    </button>
                    <button
                        onClick={() => { setTab('register'); setError(''); }}
                        style={tab === 'register' ? styles.tabActive : styles.tab}
                    >
                        Register
                    </button>
                </div>

                {/* Form */}
                <form onSubmit={handleSubmit} style={styles.form}>
                    <div style={styles.field}>
                        <label style={styles.label}>Username</label>
                        <input
                            type="text"
                            value={username}
                            onChange={e => setUsername(e.target.value)}
                            required
                            style={styles.input}
                            placeholder="Enter your username"
                        />
                    </div>

                    {tab === 'register' && (
                        <>
                            <div style={styles.field}>
                                <label style={styles.label}>Full Name</label>
                                <input
                                    type="text"
                                    value={fullName}
                                    onChange={e => setFullName(e.target.value)}
                                    style={styles.input}
                                    placeholder="Your full name"
                                />
                            </div>
                            <div style={styles.field}>
                                <label style={styles.label}>Email</label>
                                <input
                                    type="email"
                                    value={email}
                                    onChange={e => setEmail(e.target.value)}
                                    required
                                    style={styles.input}
                                    placeholder="you@example.com"
                                />
                            </div>
                        </>
                    )}

                    <div style={styles.field}>
                        <label style={styles.label}>Password</label>
                        <input
                            type="password"
                            value={password}
                            onChange={e => setPassword(e.target.value)}
                            required
                            style={styles.input}
                            placeholder="••••••••"
                        />
                    </div>

                    {tab === 'register' && (
                        <div style={styles.field}>
                            <label style={styles.label}>I am a...</label>
                            <div style={styles.roleSelector}>
                                <button
                                    type="button"
                                    onClick={() => setRole('patient')}
                                    style={role === 'patient' ? styles.roleActive : styles.roleBtn}
                                >
                                    🧑 Patient
                                </button>
                                <button
                                    type="button"
                                    onClick={() => setRole('clinician')}
                                    style={role === 'clinician' ? styles.roleActive : styles.roleBtn}
                                >
                                    👨‍⚕️ Clinician
                                </button>
                            </div>
                        </div>
                    )}

                    {error && <div style={styles.error}>⚠️ {error}</div>}

                    <button type="submit" style={styles.submitBtn} disabled={loading}>
                        {loading ? '⏳ Please wait...' : tab === 'login' ? '🔐 Login' : '📝 Create Account'}
                    </button>
                </form>

                <p style={styles.footer}>
                    {tab === 'login'
                        ? "Don't have an account? Click Register above."
                        : 'Already have an account? Click Login above.'}
                </p>
            </div>
        </div>
    );
};


// ═══ Styles ═════════════════════════════════════════════════════════════

const styles: Record<string, React.CSSProperties> = {
    container: {
        minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center',
        background: 'linear-gradient(135deg, #667EEA 0%, #764BA2 100%)',
        padding: '20px',
    },
    card: {
        background: 'var(--bg-card)', borderRadius: '24px', padding: '40px',
        width: '420px', maxWidth: '100%',
        boxShadow: '0 20px 60px rgba(0,0,0,0.15)',
    },
    brand: { textAlign: 'center', marginBottom: '28px' },
    logo: { fontSize: '48px', display: 'block', marginBottom: '8px' },
    brandTitle: {
        fontSize: '28px', fontWeight: 800, color: 'var(--text-main)', margin: '0 0 4px',
        letterSpacing: '-0.02em',
    },
    brandSub: { fontSize: '13px', color: 'var(--text-muted)', margin: 0 },

    // Tabs
    tabs: {
        display: 'flex', gap: '4px', marginBottom: '24px',
        background: 'var(--bg-hover)', borderRadius: '12px', padding: '4px',
    },
    tab: {
        flex: 1, padding: '10px', border: 'none', borderRadius: '10px',
        background: 'transparent', cursor: 'pointer', fontSize: '14px',
        fontWeight: 600, color: 'var(--text-muted)',
    },
    tabActive: {
        flex: 1, padding: '10px', border: 'none', borderRadius: '10px',
        background: 'var(--bg-card)', cursor: 'pointer', fontSize: '14px',
        fontWeight: 600, color: '#4F46E5',
        boxShadow: '0 2px 6px rgba(0,0,0,0.08)',
    },

    // Form
    form: { display: 'flex', flexDirection: 'column', gap: '16px' },
    field: { display: 'flex', flexDirection: 'column', gap: '6px' },
    label: { fontSize: '13px', fontWeight: 600, color: '#374151' },
    input: {
        padding: '12px 14px', borderRadius: '10px', border: '1.5px solid #E5E7EB',
        fontSize: '14px', outline: 'none', transition: 'border-color 0.2s',
        fontFamily: "'Inter', sans-serif",
    },

    // Role selector
    roleSelector: { display: 'flex', gap: '8px' },
    roleBtn: {
        flex: 1, padding: '12px', border: '2px solid #E5E7EB', borderRadius: '12px',
        background: 'var(--bg-card)', cursor: 'pointer', fontSize: '14px', fontWeight: 500,
        color: 'var(--text-muted)', transition: 'all 0.2s',
    },
    roleActive: {
        flex: 1, padding: '12px', border: '2px solid #4F46E5', borderRadius: '12px',
        background: '#EEF2FF', cursor: 'pointer', fontSize: '14px', fontWeight: 600,
        color: '#4F46E5',
    },

    error: {
        background: '#FEF2F2', color: '#DC2626', padding: '10px 14px',
        borderRadius: '10px', fontSize: '13px', fontWeight: 500,
    },

    submitBtn: {
        padding: '14px', border: 'none', borderRadius: '12px',
        background: 'linear-gradient(135deg, #4F46E5, #7C3AED)', color: 'var(--bg-card)',
        fontSize: '15px', fontWeight: 700, cursor: 'pointer',
        boxShadow: '0 4px 14px rgba(79, 70, 229, 0.4)',
        marginTop: '4px',
    },

    footer: {
        textAlign: 'center', fontSize: '12px', color: 'var(--text-muted)', marginTop: '20px',
    },
};
