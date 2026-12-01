/**
 * TypeScript types for MHSRS Web App
 */

export type Severity = 'MILD' | 'MODERATE' | 'SEVERE';
export type SessionStatus = 'awaiting_routing' | 'active' | 'escalated' | 'completed';
export type RouteType = 'self_help' | 'psychologist' | 'crisis_referral';

export interface SessionState {
    sessionId: string | null;
    status: SessionStatus;
    severity: Severity | null;
    route: RouteType | null;
    botSessionId: string | null;
}

export interface EmotionalState {
    valence: number;
    arousal: number;
    dominant_emotion: string;
    source: string;
}

export interface RouteResponse {
    severity: Severity;
    confidence: number;
    route_to: RouteType;
    bot_session_id: string;
    explanation: string;
    ui_action: string;
}

export interface BotResponse {
    message: string;
    continue_session: boolean;
    escalation_triggered: boolean;
    new_severity?: Severity;
    new_route?: RouteType;
    ui_action?: string;
    in_exercise?: boolean;
    exercise_type?: string;
    session_phase?: string;
}

export interface CrisisResource {
    name: string;
    type: string;
    phone?: string;
    email?: string;
    text?: string;
    url?: string;
    is_24_7: boolean;
    is_free: boolean;
}

export interface ModalityDetail {
    emotion: string;
    confidence: number;
    valence: number;
    error: string | null;
}

export interface AnalysisResult {
    face: ModalityDetail;
    voice: ModalityDetail;
    text: ModalityDetail;
    fused_emotion: string;
    fused_confidence: number;
    valence: number;
    arousal: number;
    severity: string;
    transcript: string;
}

export interface Message {
    id: string;
    sender: 'user' | 'bot' | 'system';
    text: string;
    timestamp: Date;
    analysis?: AnalysisResult;
}
