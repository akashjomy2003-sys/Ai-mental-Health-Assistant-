/**
 * API Client for MHSRS Backend
 */

import type {
    SessionState,
    EmotionalState,
    RouteResponse,
    BotResponse,
    CrisisResource
} from '../types';

const API_BASE = '/api';

async function fetchJSON<T>(url: string, options?: RequestInit): Promise<T> {
    const response = await fetch(url, {
        headers: { 'Content-Type': 'application/json' },
        ...options,
    });

    if (!response.ok) {
        const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
        throw new Error(error.detail || `HTTP ${response.status}`);
    }

    return response.json();
}

// Session APIs
export async function startSession(userId?: string): Promise<{ session_id: string; message: string }> {
    return fetchJSON(`${API_BASE}/session/start`, {
        method: 'POST',
        body: JSON.stringify({ user_id: userId }),
    });
}

export async function getSessionStatus(sessionId: string): Promise<SessionState> {
    const response = await fetchJSON<Record<string, unknown>>(`${API_BASE}/session/${sessionId}/status`);
    return {
        sessionId: response.session_id as string,
        status: response.status as SessionState['status'],
        severity: response.current_severity as SessionState['severity'],
        route: response.current_route as SessionState['route'],
        botSessionId: response.bot_session_id as SessionState['botSessionId'],
    };
}

// Routing APIs
export async function routeSession(
    sessionId: string,
    emotionalState: EmotionalState
): Promise<RouteResponse> {
    return fetchJSON(`${API_BASE}/route`, {
        method: 'POST',
        body: JSON.stringify({ session_id: sessionId, emotional_state: emotionalState }),
    });
}

// Bot APIs
export async function sendSelfHelpMessage(
    sessionId: string,
    botSessionId: string,
    message: string
): Promise<BotResponse> {
    return fetchJSON(`${API_BASE}/bot/self-help/message`, {
        method: 'POST',
        body: JSON.stringify({ session_id: sessionId, bot_session_id: botSessionId, message }),
    });
}

export async function sendPsychologistMessage(
    sessionId: string,
    botSessionId: string,
    message: string
): Promise<BotResponse> {
    return fetchJSON(`${API_BASE}/bot/psychologist/message`, {
        method: 'POST',
        body: JSON.stringify({ session_id: sessionId, bot_session_id: botSessionId, message }),
    });
}

// Crisis APIs
export async function escalateToCrisis(
    sessionId: string,
    triggerType: string,
    triggerReason: string,
    crisisKeywords: string[] = []
): Promise<{ urgency_tier: number; message: string; resources: CrisisResource[] }> {
    return fetchJSON(`${API_BASE}/crisis/escalate`, {
        method: 'POST',
        body: JSON.stringify({
            session_id: sessionId,
            trigger_type: triggerType,
            trigger_reason: triggerReason,
            crisis_keywords: crisisKeywords,
        }),
    });
}

export async function getCrisisResources(): Promise<{ resources: CrisisResource[] }> {
    return fetchJSON(`${API_BASE}/crisis/resources`);
}
