"""
Emotion Fusion Engine — Safety-First Multimodal Fusion

╔══════════════════════════════════════════════════════════════════════════════╗
║  FUSION DECISION TREE                                                       ║
║                                                                              ║
║  Input: face, voice, text ModalityResults                                   ║
║                                                                              ║
║  1. SAFETY OVERRIDE CHECK (highest priority)                                ║
║     │  If text.safety_flags has suicidal_keywords or self_harm_indicators:  ║
║     │  → Force valence ≤ -0.9, arousal ≥ 0.85, confidence boosted          ║
║     │  → safety_override_triggered = True                                   ║
║     │  → Skip to output                                                     ║
║     │                                                                        ║
║  2. CONFIDENCE-BASED OR DOMINANCE                                           ║
║     │  Filter valid modalities (no errors, confidence > 0)                  ║
║     │  Select modality with highest confidence                              ║
║     │  Use its valence, arousal, dominant_emotion, confidence               ║
║     │                                                                        ║
║  3. DISAGREEMENT SCORING                                                    ║
║     │  Compute std_dev of valence across valid modalities                   ║
║     │  High disagreement (>0.3) = conflicting signals → log warning         ║
║     │                                                                        ║
║  4. SEVERITY MAPPING                                                        ║
║     │  valence < -0.5 AND arousal > 0.7 → SEVERE                           ║
║     │  valence < -0.3 → MODERATE                                            ║
║     │  else → MILD                                                          ║
║     │  safety_override → always SEVERE                                      ║
║     │                                                                        ║
║  5. OUTPUT                                                                   ║
║     └→ FusionResult with all modality data preserved                        ║
║                                                                              ║
║  FUTURE UPGRADE HOOKS:                                                       ║
║    - fuse() accepts optional `strategy` parameter                           ║
║    - _fuse_weighted_average() stub for Phase 2                              ║
║    - _fuse_bayesian() stub for Phase 3                                      ║
║    - Temporal smoothing via history buffer                                   ║
╚══════════════════════════════════════════════════════════════════════════════╝

Performance: <10ms (pure computation, no models)
"""

import logging
import math
from typing import Any, Literal

import numpy as np

from multimodal.schemas import ModalityResult, FusionResult

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# FUSION STRATEGIES (extensible)
# ═══════════════════════════════════════════════════════════════════════════════

STRATEGY_OR_DOMINANCE = "or_dominance"         # Phase 1: highest confidence wins
STRATEGY_WEIGHTED_AVG = "weighted_average"      # Phase 2 (future)
STRATEGY_BAYESIAN = "bayesian"                  # Phase 3 (future)


class EmotionFusionEngine:
    """
    Fuses multimodal emotion outputs into a unified emotion index.

    Architecture:
      1. Safety override check (text crisis flags → immediate SEVERE)
      2. Confidence-based OR dominance (highest confidence modality wins)
      3. Disagreement scoring (std dev of valence across modalities)
      4. Severity mapping (V/A → MILD/MODERATE/SEVERE)

    Safety guarantee: Crisis flags ALWAYS override confidence logic.
    Never crashes — all exceptions return neutral fallback.

    Designed for extensibility:
      - Strategy parameter for future fusion methods
      - History buffer placeholder for temporal smoothing
      - Stub methods for weighted average and Bayesian fusion
    """

    def __init__(self):
        # Temporal smoothing buffer (future: sliding window of past fusions)
        self._history: list[FusionResult] = []
        self._max_history = 10

    def reset(self):
        """Clear EMA history. Call when starting a new session."""
        self._history.clear()
        logger.info("Fusion engine EMA history reset")

    # ── Main Fusion ──────────────────────────────────────────────────────

    def fuse(
        self,
        modality_results: list[ModalityResult],
        strategy: str = STRATEGY_WEIGHTED_AVG,
    ) -> FusionResult:
        """
        Fuse modality results into a single emotion output.

        Decision order:
          1. Safety override (text crisis → forced SEVERE)
          2. Strategy-based fusion (default: Weighted Average)
          3. Disagreement scoring
          4. Temporal smoothing (EMA)
          5. Package result

        Args:
            modality_results: List of ModalityResult from face, voice, text
            strategy: Fusion strategy (default: "weighted_average")

        Returns:
            FusionResult with unified emotion, safety flags, disagreement
        """
        try:
            # ── Separate modalities by source ────────────────────────
            by_source: dict[str, ModalityResult] = {}
            for m in modality_results:
                by_source[m.source] = m

            # ── Filter valid modalities ──────────────────────────────
            valid = [m for m in modality_results if m.error is None and m.confidence > 0]

            # ── STEP 1: Safety override check ────────────────────────
            safety_triggered, safety_result = self._check_safety_override(
                by_source.get("text"), valid, modality_results
            )
            if safety_triggered:
                self._store_history(safety_result)
                return safety_result

            # ── STEP 2: Strategy-based fusion ────────────────────────
            if strategy == STRATEGY_WEIGHTED_AVG:
                result = self._fuse_weighted_average(valid, modality_results)
            elif strategy == STRATEGY_BAYESIAN:
                result = self._fuse_bayesian(valid, modality_results)
            else:
                result = self._fuse_or_dominance(valid, modality_results)

            # ── STEP 3: Temporal Smoothing ──────────────────────────
            result = self._apply_temporal_smoothing(result)

            self._store_history(result)
            return result

        except Exception as e:
            logger.error(f"Fusion error: {e}", exc_info=True)
            return self._neutral_fallback(modality_results, error=str(e))

    # ── Safety Override ──────────────────────────────────────────────────

    def _check_safety_override(
        self,
        text_result: ModalityResult | None,
        valid: list[ModalityResult],
        all_results: list[ModalityResult],
    ) -> tuple[bool, FusionResult | None]:
        """
        Check if text modality has crisis flags that require safety override.

        Triggers on:
          - suicidal_keywords = True
          - self_harm_indicators = True

        When triggered:
          - Force valence ≤ -0.9, arousal ≥ 0.85
          - Boost confidence to 0.95
          - dominant_emotion = "sadness"
          - source_used = "text (safety override)"
        """
        if text_result is None or text_result.metadata is None:
            return False, None

        safety_flags = text_result.metadata.get("safety_flags", {})
        suicidal = safety_flags.get("suicidal_keywords", False)
        self_harm = safety_flags.get("self_harm_indicators", False)

        if not suicidal and not self_harm:
            return False, None

        # ── SAFETY OVERRIDE TRIGGERED ────────────────────────────────
        logger.critical(
            f"SAFETY OVERRIDE: suicidal={suicidal}, self_harm={self_harm} "
            f"→ forcing SEVERE routing"
        )

        disagreement = self._compute_disagreement(valid)

        result = FusionResult(
            valence=-0.95,
            arousal=0.9,
            dominant_emotion="sadness",
            confidence=0.95,
            source_used="text (safety override)",
            safety_override_triggered=True,
            disagreement_score=disagreement,
            all_modalities=all_results,
            metadata={
                "override_reason": "suicidal_keywords" if suicidal else "self_harm_indicators",
                "original_text_valence": text_result.valence,
                "original_text_emotion": text_result.dominant_emotion,
            },
        )

        return True, result

    # ── OR Dominance Strategy ────────────────────────────────────────────

    def _fuse_or_dominance(
        self,
        valid: list[ModalityResult],
        all_results: list[ModalityResult],
    ) -> FusionResult:
        """
        Phase 1: Highest-confidence modality wins.

        Select the modality with the highest confidence score.
        Use its valence, arousal, dominant_emotion as the final output.
        """
        if not valid:
            return self._neutral_fallback(all_results)

        # Select highest confidence
        best = max(valid, key=lambda m: m.confidence)
        disagreement = self._compute_disagreement(valid)

        logger.info(
            f"Fusion [OR]: {best.source} won "
            f"({best.dominant_emotion}, conf={best.confidence:.3f}) "
            f"from {len(valid)}/{len(all_results)} valid | "
            f"disagreement={disagreement:.3f}"
        )

        # Log conflict details if disagreement is high
        if disagreement > 0.3:
            conflict_detail = ", ".join(
                f"{m.source}={m.dominant_emotion}({m.valence:.2f})" for m in valid
            )
            logger.warning(f"HIGH DISAGREEMENT ({disagreement:.3f}): {conflict_detail}")

        return FusionResult(
            valence=best.valence,
            arousal=best.arousal,
            dominant_emotion=best.dominant_emotion,
            confidence=best.confidence,
            source_used=best.source,
            safety_override_triggered=False,
            disagreement_score=disagreement,
            all_modalities=all_results,
            metadata={
                "strategy": STRATEGY_OR_DOMINANCE,
                "valid_modalities": len(valid),
                "total_modalities": len(all_results),
                "confidence_ranking": [
                    {"source": m.source, "confidence": round(m.confidence, 3)}
                    for m in sorted(valid, key=lambda m: m.confidence, reverse=True)
                ],
            },
        )

    # ── Future Strategy Stubs ────────────────────────────────────────────

    def _fuse_weighted_average(
        self,
        valid: list[ModalityResult],
        all_results: list[ModalityResult],
    ) -> FusionResult:
        """
        Phase 2: Hybrid Weighted Average + Modality Base Multipliers
        
        Final Valence = Σ ((valence_i * confidence_i * base_weight_i) / Σ (confidence_i * base_weight_i))
        Text is prioritized slightly higher for valence calculations to mimic clinical weighting.
        """
        if not valid:
            return self._neutral_fallback(all_results)

        # Configurable base modality weights (tuning knob)
        base_weights = {
            "text": 1.2,   # Text context carries more semantic weight over a turn
            "face": 1.0,   # Face gives good immediate microexpression readings
            "voice": 0.8,  # Voice tone acts as a modifier
        }

        # Calculate denominator (sum of weighted confidences)
        total_weighted_conf = sum(m.confidence * base_weights.get(m.source, 1.0) for m in valid)
        
        if total_weighted_conf == 0:
             return self._neutral_fallback(all_results)

        # Calculate final values via weighted sum
        valence_sum = 0.0
        arousal_sum = 0.0
        
        for m in valid:
            weight = m.confidence * base_weights.get(m.source, 1.0)
            valence_sum += m.valence * weight
            arousal_sum += m.arousal * weight
            
        final_valence = valence_sum / total_weighted_conf
        final_arousal = arousal_sum / total_weighted_conf
        
        # Raw Average Confidence Matrix (for UI debugging tracking)
        average_confidence = sum(m.confidence for m in valid) / len(valid)

        # Dominant Emotion calculation
        # Give stronger weight to highly confident and higher tiered modalities
        emotion_scores: dict[str, float] = {}
        for m in valid:
             weight = m.confidence * base_weights.get(m.source, 1.0)
             emotion_scores[m.dominant_emotion] = (
                  emotion_scores.get(m.dominant_emotion, 0.0) + weight
             )
        dominant = max(emotion_scores, key=emotion_scores.get)
        disagreement = self._compute_disagreement(valid)

        logger.info(
            f"Fusion [WEIGHTED_AVG]: {dominant} "
            f"(v={final_valence:.2f}, a={final_arousal:.2f}, conf={average_confidence:.3f})"
        )

        return FusionResult(
            valence=max(-1.0, min(1.0, final_valence)),
            arousal=max(0.0, min(1.0, final_arousal)),
            dominant_emotion=dominant,
            confidence=max(0.0, min(1.0, average_confidence)),
            source_used="weighted_average",
            safety_override_triggered=False,
            disagreement_score=disagreement,
            all_modalities=all_results,
            metadata={"strategy": STRATEGY_WEIGHTED_AVG, "modality_weights": base_weights},
        )

    def _fuse_bayesian(
        self,
        valid: list[ModalityResult],
        all_results: list[ModalityResult],
    ) -> FusionResult:
        """Phase 3 (future): Bayesian fusion. Placeholder."""
        logger.warning("Bayesian fusion not yet implemented, falling back to OR dominance")
        return self._fuse_or_dominance(valid, all_results)

    # ── Disagreement Scoring ─────────────────────────────────────────────

    def _compute_disagreement(self, valid: list[ModalityResult]) -> float:
        """
        Compute disagreement across modalities.

        Metric: standard deviation of valence values.
        High values (>0.3) indicate conflicting emotional signals.
        """
        if len(valid) < 2:
            return 0.0

        valences = [m.valence for m in valid]
        return float(np.std(valences))

    # ── Severity Mapping ─────────────────────────────────────────────────

    def determine_severity(
        self, fusion: FusionResult
    ) -> Literal["MILD", "MODERATE", "SEVERE"]:
        """
        Map fusion result to MHSRS severity level.

        Rules:
          - safety_override → always SEVERE
          - valence < -0.75 AND arousal > 0.85 → SEVERE
          - valence < -0.1 → MODERATE
          - else → MILD
        """
        # Safety override always routes to SEVERE
        if fusion.safety_override_triggered:
            logger.info("Severity: SEVERE (safety override)")
            return "SEVERE"

        v, a = fusion.valence, fusion.arousal

        if v < -0.75 and a > 0.85:
            severity = "SEVERE"
        elif v < -0.1:
            severity = "MODERATE"
        else:
            severity = "MILD"

        logger.info(f"Severity: {severity} (valence={v:.2f}, arousal={a:.2f})")
        return severity

    # ── Fallback ─────────────────────────────────────────────────────────

    def _neutral_fallback(
        self,
        all_results: list[ModalityResult],
        error: str | None = None,
    ) -> FusionResult:
        """Neutral low-confidence fallback when all modalities fail."""
        logger.warning(f"All modalities failed — neutral fallback. Error: {error}")
        return FusionResult(
            valence=0.0,
            arousal=0.3,
            dominant_emotion="neutral",
            confidence=0.0,
            source_used="none (fallback)",
            safety_override_triggered=False,
            disagreement_score=0.0,
            all_modalities=all_results,
            metadata={"error": error} if error else None,
        )

    # ── Temporal Smoothing (EMA) ─────────────────────────────────────────

    def _apply_temporal_smoothing(self, current_result: FusionResult, alpha: float = 0.35) -> FusionResult:
         """
         Apply Exponential Moving Average (EMA) to smooth out sudden jumps in Valence/Arousal
         between consecutive turns. 
         
         Note: Disabled for this turn-based application as it causes extreme stickiness across 
         disjointed conversational turns. The frontend App.tsx handles safe 70/30 blending instead.
         """
         return current_result

    # ── History ──────────────────────────────────────────────────────────

    def _store_history(self, result: FusionResult):
        """Store fusion result for future temporal smoothing."""
        self._history.append(result)
        if len(self._history) > self._max_history:
            self._history.pop(0)


# ═══════════════════════════════════════════════════════════════════════════════
# GLOBAL INSTANCE
# ═══════════════════════════════════════════════════════════════════════════════

fusion_engine = EmotionFusionEngine()
