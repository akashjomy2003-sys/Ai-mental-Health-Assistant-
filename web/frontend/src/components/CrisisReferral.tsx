/**
 * Crisis Referral Component - Kerala, India Specific
 */

import React, { useEffect } from 'react';
import type { CrisisResource } from '../types';

interface Props {
    message?: string;
    urgencyTier?: number;
    onBack?: () => void;
}

// Kerala and India specific crisis resources
const INDIA_RESOURCES: CrisisResource[] = [
    {
        name: 'iCall - Psychosocial Helpline',
        type: 'crisis_hotline',
        email: 'icall@tiss.edu',
        url: 'https://icallhelpline.org',
        is_24_7: false,
        is_free: true,
    },
    {
        name: 'Vandrevala Foundation',
        type: 'crisis_hotline',
        email: 'help@vandrevalafoundation.com',
        url: 'https://www.vandrevalafoundation.com',
        is_24_7: true,
        is_free: true,
    },
    {
        name: 'NIMHANS Helpline',
        type: 'crisis_hotline',
        email: 'info@nimhans.ac.in',
        url: 'https://nimhans.ac.in',
        is_24_7: true,
        is_free: true,
    },
    {
        name: 'Kerala State Mental Health Helpline (DISHA)',
        type: 'crisis_hotline',
        email: 'daborivali1056@gmail.com',
        url: 'https://disha.kerala.gov.in',
        is_24_7: true,
        is_free: true,
    },
    {
        name: 'Snehi India',
        type: 'crisis_hotline',
        email: 'info@snehaindia.org',
        url: 'https://snehaindia.org',
        is_24_7: true,
        is_free: true,
    },
    {
        name: 'AASRA',
        type: 'crisis_hotline',
        email: 'aasrahelpline@yahoo.com',
        url: 'http://www.aasra.info',
        is_24_7: true,
        is_free: true,
    },
];

export const CrisisReferral: React.FC<Props> = ({
    message,
    urgencyTier = 2,
    onBack
}) => {
    // Prevent back navigation in crisis mode (but allow controlled back)
    useEffect(() => {
        const handlePopState = () => {
            window.history.pushState(null, '', window.location.href);
        };

        window.history.pushState(null, '', window.location.href);
        window.addEventListener('popstate', handlePopState);

        return () => {
            window.removeEventListener('popstate', handlePopState);
        };
    }, []);

    return (
        <div style={styles.container}>
            {onBack && (
                <button onClick={onBack} style={styles.backButton}>
                    ← Back to Options
                </button>
            )}

            <div style={styles.header}>
                <span style={styles.icon}>🆘</span>
                <h1 style={styles.title}>
                    {urgencyTier === 1 ? 'Immediate Help Available' : 'Crisis Support - India'}
                </h1>
            </div>

            {message && (
                <div style={styles.message}>
                    {message}
                </div>
            )}

            <div style={styles.resourcesContainer}>
                <h2 style={styles.resourcesTitle}>📧 Please reach out to one of these helplines:</h2>

                {INDIA_RESOURCES.map((resource) => (
                    <div key={resource.name} style={styles.resourceCard}>
                        <div style={styles.resourceName}>{resource.name}</div>

                        {resource.email && (
                            <a href={`https://mail.google.com/mail/?view=cm&to=${resource.email}`} target="_blank" rel="noopener noreferrer" style={styles.resourceLink}>
                                📧 Email {resource.email}
                            </a>
                        )}

                        {resource.url && (
                            <a href={resource.url} target="_blank" rel="noopener noreferrer" style={styles.websiteLink}>
                                🌐 Visit Website
                            </a>
                        )}

                        <div style={styles.resourceMeta}>
                            {resource.is_24_7 && <span style={styles.badge}>24/7</span>}
                            {resource.is_free && <span style={styles.badge}>Free</span>}
                        </div>
                    </div>
                ))}
            </div>

            <div style={styles.footer}>
                <p><strong>Kerala Emergency:</strong> Call <strong>112</strong> for police/ambulance</p>
                <p style={styles.disha}>
                    <strong>DISHA</strong> - Kerala's official mental health helpline — <a href="https://mail.google.com/mail/?view=cm&to=daborivali1056@gmail.com" target="_blank" rel="noopener noreferrer" style={{ color: '#B91C1C' }}>daborivali1056@gmail.com</a>
                </p>
            </div>
        </div>
    );
};

const styles: Record<string, React.CSSProperties> = {
    container: {
        maxWidth: '700px',
        margin: '20px auto',
        padding: '32px',
        backgroundColor: '#FFF1F2', // Very light red
        borderRadius: '24px',
        minHeight: '80vh',
        boxShadow: '0 10px 15px -3px rgba(185, 28, 28, 0.1)',
        border: '1px solid #FECACA',
    },
    backButton: {
        background: 'var(--bg-card)',
        border: '1px solid #FECACA',
        borderRadius: '8px',
        padding: '8px 16px',
        cursor: 'pointer',
        marginBottom: '24px',
        fontSize: '14px',
        color: '#991B1B', // Dark red
        fontWeight: 500,
        boxShadow: '0 1px 2px rgba(0,0,0,0.05)',
    },
    header: {
        textAlign: 'center',
        marginBottom: '32px',
    },
    icon: {
        fontSize: '56px',
        display: 'block',
        marginBottom: '16px',
    },
    title: {
        fontSize: '28px',
        fontWeight: 700,
        color: '#991B1B',
        letterSpacing: '-0.5px',
    },
    message: {
        backgroundColor: 'var(--bg-card)',
        padding: '24px',
        borderRadius: '16px',
        marginBottom: '32px',
        lineHeight: 1.6,
        boxShadow: '0 4px 6px -1px rgba(0,0,0,0.05)',
        borderLeft: '6px solid #EF4444',
        fontSize: '16px',
        color: '#374151',
    },
    resourcesContainer: {
        marginBottom: '32px',
    },
    resourcesTitle: {
        fontSize: '18px',
        fontWeight: 600,
        marginBottom: '20px',
        color: 'var(--text-main)',
        display: 'flex',
        alignItems: 'center',
        gap: '8px',
    },
    resourceCard: {
        backgroundColor: 'var(--bg-card)',
        padding: '24px',
        borderRadius: '16px',
        marginBottom: '16px',
        boxShadow: '0 2px 4px rgba(0,0,0,0.05)',
        border: '1px solid #FEE2E2',
        transition: 'transform 0.2s',
    },
    resourceName: {
        fontSize: '18px',
        fontWeight: 600,
        marginBottom: '16px',
        color: 'var(--text-strong)',
    },
    resourceLink: {
        display: 'block',
        padding: '14px 16px',
        backgroundColor: '#10B981', // Urgent Green
        color: 'var(--bg-card)',
        textDecoration: 'none',
        borderRadius: '12px',
        marginBottom: '12px',
        textAlign: 'center',
        fontWeight: 600,
        boxShadow: '0 2px 4px rgba(16, 185, 129, 0.2)',
    },
    websiteLink: {
        display: 'block',
        padding: '12px 16px',
        backgroundColor: 'var(--bg-hover)',
        color: 'var(--text-muted)',
        textDecoration: 'none',
        borderRadius: '12px',
        marginBottom: '12px',
        textAlign: 'center',
        fontSize: '14px',
        fontWeight: 500,
        border: '1px solid #E5E7EB',
    },
    resourceMeta: {
        marginTop: '12px',
        display: 'flex',
        gap: '8px',
    },
    badge: {
        display: 'inline-block',
        padding: '4px 12px',
        backgroundColor: '#ECFDF5',
        color: '#059669',
        borderRadius: '20px',
        fontSize: '12px',
        fontWeight: 600,
    },
    footer: {
        textAlign: 'center',
        color: 'var(--text-muted)',
        fontSize: '14px',
        lineHeight: 1.6,
        backgroundColor: 'rgba(255,255,255,0.6)',
        padding: '20px',
        borderRadius: '16px',
        border: '1px solid #FEE2E2',
    },
    disha: {
        marginTop: '12px',
        color: '#B91C1C',
        fontSize: '18px',
        fontWeight: 600,
    },
};
