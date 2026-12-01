/**
 * Custom hook for bot interactions
 */

import { useState, useCallback } from 'react';
import type { Message, BotResponse, RouteType } from '../types';
import * as api from '../api/client';

export function useBot(
    sessionId: string | null,
    botSessionId: string | null,
    route: RouteType | null
) {
    const [messages, setMessages] = useState<Message[]>([]);
    const [loading, setLoading] = useState(false);
    const [escalation, setEscalation] = useState<BotResponse | null>(null);

    const addMessage = useCallback((sender: 'user' | 'bot', text: string) => {
        const message: Message = {
            id: `${Date.now()}-${Math.random()}`,
            sender,
            text,
            timestamp: new Date(),
        };
        setMessages(prev => [...prev, message]);
        return message;
    }, []);

    const sendMessage = useCallback(async (text: string) => {
        if (!sessionId || !botSessionId || !route) {
            return;
        }

        // Add user message
        addMessage('user', text);
        setLoading(true);

        try {
            let response: BotResponse;

            if (route === 'self_help') {
                response = await api.sendSelfHelpMessage(sessionId, botSessionId, text);
            } else if (route === 'psychologist') {
                response = await api.sendPsychologistMessage(sessionId, botSessionId, text);
            } else {
                throw new Error('Invalid route for messaging');
            }

            // Add bot response
            addMessage('bot', response.message);

            // Check for escalation
            if (response.escalation_triggered) {
                setEscalation(response);
            }

            return response;
        } catch (err) {
            addMessage('bot', 'Sorry, something went wrong. Please try again.');
        } finally {
            setLoading(false);
        }
    }, [sessionId, botSessionId, route, addMessage]);

    const clearMessages = useCallback(() => {
        setMessages([]);
        setEscalation(null);
    }, []);

    return {
        messages,
        loading,
        escalation,
        sendMessage,
        addMessage,
        clearMessages,
    };
}
