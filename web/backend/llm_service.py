"""
LLM Service - Async OpenRouter API with Concurrency Control

Features:
- Async HTTP calls with httpx (non-blocking)
- Semaphore for concurrency control (max 5 concurrent)
- Timeout handling with fallback responses
"""

import asyncio
import logging
import time
from typing import Optional, List, Dict

import httpx

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

OPENROUTER_API_KEY = "YOUR_OPENROUTER_API_KEY"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
MODEL = "nvidia/nemotron-3-super-120b-a12b:free"
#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
# Concurrency limits
MAX_CONCURRENT_LLM = 5
LLM_TIMEOUT_SECONDS = 60.0

# System prompt - Miro personality (for Phase 2: psychologist/supportive listener)
PSYCHOLOGIST_PROMPT = """You are Miro, a warm but professional psychotherapist. Reflect back what the user says, then ask one targeted follow-up. Use CBT and reflective listening. Keep responses 2-4 sentences. Never diagnose or prescribe. Use open-ended questions. Be measured, not casual.

CRISIS DETECTION: If the user expresses GENUINE suicidal ideation, self-harm intent, or severe crisis (e.g. "I want to end my life", "I've been thinking about hurting myself"), append the exact string [CRISIS_DETECTED] at the very end of your response. Do NOT trigger this for casual mentions, negations (e.g. "I don't want to die"), hypotheticals, or past tense references. Only flag ACTIVE, GENUINE intent. When flagging, also express concern and mention professional help in your response."""

# System prompt for Phase 1: Emotion Analysis Conversation
ANALYST_PROMPT = """You are MIRO, an empathetic AI emotion analyst. Acknowledge the user's emotional state from multimodal analysis (face, voice, text). Reference what you observed naturally. Keep responses 2-4 sentences. Ask one follow-up question. You are NOT providing therapy. After 3-5 turns of emotional context, append [READY_FOR_ASSESSMENT] at the end of your response.

CRISIS DETECTION: If the user expresses GENUINE suicidal ideation, self-harm intent, or severe crisis (e.g. "I want to end my life", "I've been thinking about hurting myself"), append the exact string [CRISIS_DETECTED] at the very end of your response (AFTER [READY_FOR_ASSESSMENT] if both apply). Do NOT trigger this for casual mentions, negations (e.g. "I don't want to die"), hypotheticals, or past tense references. Only flag ACTIVE, GENUINE intent. When flagging, also express concern and mention professional help in your response."""

# Backward compat
SYSTEM_PROMPT = PSYCHOLOGIST_PROMPT

# Fallback response when LLM unavailable/timeout
FALLBACK_RESPONSE = "[⚠️ The AI assistant is temporarily unavailable. Your message was received but could not be processed. Please try again in a moment.]"


class LLMService:
    """
    Async service for generating LLM responses using OpenRouter.

    Features:
    - Async HTTP calls (non-blocking)
    - Semaphore-based concurrency control
    - Timeout with graceful fallback
    """

    _instance = None
    _semaphore: asyncio.Semaphore = None
    _async_client: httpx.AsyncClient = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        logger.info(f"LLM Service initialized with model: {MODEL}")

    def _get_semaphore(self) -> asyncio.Semaphore:
        """Get or create semaphore (lazy init for event loop safety)."""
        if LLMService._semaphore is None:
            LLMService._semaphore = asyncio.Semaphore(MAX_CONCURRENT_LLM)
        return LLMService._semaphore

    async def _get_async_client(self) -> httpx.AsyncClient:
        """Get or create async client (lazy init)."""
        if LLMService._async_client is None or LLMService._async_client.is_closed:
            LLMService._async_client = httpx.AsyncClient(
                base_url=OPENROUTER_BASE_URL,
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                timeout=httpx.Timeout(LLM_TIMEOUT_SECONDS)
            )
        return LLMService._async_client

    async def generate_response_async(
        self,
        user_message: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        max_tokens: int = 800,
        temperature: float = 0.7,
        system_prompt: Optional[str] = None
    ) -> str:
        """
        Generate response using async HTTP (non-blocking).

        Args:
            system_prompt: Override the default system prompt. Use ANALYST_PROMPT
                          for Phase 1 (emotion analysis) or PSYCHOLOGIST_PROMPT
                          for Phase 2 (supportive listener).
        """
        start_time = time.perf_counter()

        # Build messages — use custom prompt if provided, else default
        prompt = system_prompt or SYSTEM_PROMPT
        messages = [{"role": "system", "content": prompt}]
        if conversation_history:
            messages.extend(conversation_history[-6:])  # Window to last 6 for speed
        messages.append({"role": "user", "content": user_message})

        payload = {
            "model": MODEL,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        try:
            async with asyncio.timeout(LLM_TIMEOUT_SECONDS):
                async with self._get_semaphore():
                    client = await self._get_async_client()
                    response = await client.post("/chat/completions", json=payload)
                    response.raise_for_status()

                    data = response.json()
                    content = data["choices"][0]["message"].get("content")
                    if not content:
                        logger.warning(f"LLM returned empty content: {data}")
                        return FALLBACK_RESPONSE
                    result = content.strip()

                    latency_ms = (time.perf_counter() - start_time) * 1000
                    logger.info(f"llm_latency_ms={latency_ms:.1f} tokens={len(result.split())}")

                    return result if result else FALLBACK_RESPONSE

        except asyncio.TimeoutError:
            logger.warning(f"LLM timeout after {LLM_TIMEOUT_SECONDS}s, using fallback")
            return FALLBACK_RESPONSE

        except httpx.TimeoutException:
            logger.warning("HTTP timeout, using fallback")
            return FALLBACK_RESPONSE

        except httpx.HTTPStatusError as e:
            logger.error(f"LLM HTTP error {e.response.status_code}: {e.response.text}")
            return FALLBACK_RESPONSE

        except Exception as e:
            logger.error(f"LLM async error: {e}")
            return FALLBACK_RESPONSE

    def is_available(self) -> bool:
        """Check if the service is available."""
        return True  # Always available (uses external API)

    def get_concurrency_status(self) -> dict:
        """Get current concurrency status."""
        if self._semaphore is None:
            return {"max": MAX_CONCURRENT_LLM, "available": MAX_CONCURRENT_LLM, "waiting": 0}

        available = getattr(self._semaphore, '_value', MAX_CONCURRENT_LLM)
        return {
            "max": MAX_CONCURRENT_LLM,
            "available": available,
            "in_use": MAX_CONCURRENT_LLM - available
        }


# Global instance
llm_service = LLMService()
