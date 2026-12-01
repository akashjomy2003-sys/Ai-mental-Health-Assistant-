/**
 * Severity Banner Component
 */

import React from 'react';
import type { Severity } from '../types';

interface Props {
    severity: Severity | null;
    locked?: boolean;
}

const severityColors: Record<Severity, { bg: string; text: string; label: string }> = {
    MILD: { bg: '#e8f5e9', text: '#2e7d32', label: 'Self-Help Mode' },
    MODERATE: { bg: '#fff3e0', text: '#ef6c00', label: 'Therapeutic Support' },
    SEVERE: { bg: '#ffebee', text: '#c62828', label: 'Crisis Support' },
};

export const SeverityBanner: React.FC<Props> = ({ severity, locked }) => {
    if (!severity) return null;

    const colors = severityColors[severity];

    return (
        <div
            style={{
                backgroundColor: colors.bg,
                color: colors.text,
                padding: '8px 16px',
                borderRadius: '20px', // Pill shape
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                marginBottom: '0', // Margin handled by header container
                fontWeight: 600,
                fontSize: '13px',
                boxShadow: '0 1px 2px rgba(0,0,0,0.05)',
                border: '1px solid rgba(0,0,0,0.05)',
            }}
        >
            <span>{colors.label}</span>
            {locked && (
                <span style={{ fontSize: '12px', opacity: 0.8 }}>
                    🔒 Safety Mode Active
                </span>
            )}
        </div>
    );
};
