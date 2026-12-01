/**
 * Custom hook for session management
 */

import { useState, useCallback } from 'react';
import type { SessionState, Severity, RouteType, EmotionalState } from '../types';
import * as api from '../api/client';

const INITIAL_STATE: SessionState = {
    sessionId: null,
    status: 'awaiting_routing',
    severity: null,
    route: null,
    botSessionId: null,
};

export function useSession() {
    const [session, setSession] = useState<SessionState>(INITIAL_STATE);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const startSession = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const response = await api.startSession();
            setSession({
                ...INITIAL_STATE,
                sessionId: response.session_id,
                status: 'awaiting_routing',
            });
        } catch (err) {
            setError(err instanceof Error ? err.message : 'Failed to start session');
        } finally {
            setLoading(false);
        }
    }, []);

    const routeSession = useCallback(async (emotionalState: EmotionalState) => {
        if (!session.sessionId) {
            setError('No active session');
            return;
        }

        setLoading(true);
        setError(null);
        try {
            const response = await api.routeSession(session.sessionId, emotionalState);
            setSession(prev => ({
                ...prev,
                status: 'active',
                severity: response.severity,
                route: response.route_to,
                botSessionId: response.bot_session_id,
            }));
            return response;
        } catch (err) {
            setError(err instanceof Error ? err.message : 'Failed to route session');
        } finally {
            setLoading(false);
        }
    }, [session.sessionId]);

    const escalate = useCallback((newSeverity: Severity, newRoute: RouteType, newBotSessionId: string) => {
        setSession(prev => ({
            ...prev,
            status: newSeverity === 'SEVERE' ? 'escalated' : 'active',
            severity: newSeverity,
            route: newRoute,
            botSessionId: newBotSessionId,
        }));
    }, []);

    const resetSession = useCallback(() => {
        setSession(INITIAL_STATE);
        setError(null);
    }, []);

    return {
        session,
        loading,
        error,
        startSession,
        routeSession,
        escalate,
        resetSession,
    };
}
