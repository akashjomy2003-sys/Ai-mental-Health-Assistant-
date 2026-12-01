"""
Multimodal Trend Bridge — Fusion → Trends → MHSRS Routing

╔══════════════════════════════════════════════════════════════════════════════╗
║  END-TO-END PIPELINE                                                        ║
║                                                                              ║
║  User Turn → Fusion → TrendBridge.process_turn() →                          ║
║    1. Record to HistoryManager                                              ║
║    2. Compute slopes (24h, 3d, 7d) via linear regression                    ║
║    3. Compute volatility (7d std dev)                                       ║
║    4. Compute baseline & deviation                                          ║
║    5. Build EmotionalTrendInput                                             ║
║    6. Route via MentalHealthRouter                                          ║
║    7. Return RoutingDecision                                                ║
║                                                                              ║
║  Slope: linear regression on (timestamp, valence) pairs                     ║
║  Baseline: exponential moving average of valence                            ║
║  Deviation: (current - baseline) / historical_std                           ║
║                                                                              ║
║  Performance: <20ms for trend calculation                                   ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import time
import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, Field

from multimodal.integration.history_manager import (
    HistoryManager,
    EmotionEntry,
    history_manager as default_history_manager,
)

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# SCHEMAS
# ═══════════════════════════════════════════════════════════════════════════════

class CurrentMood(BaseModel):
    """Current emotional state from fusion."""
    valence: float = Field(ge=-1.0, le=1.0)
    arousal: float = Field(ge=0.0, le=1.0)
    dominant_emotion: str = "neutral"
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)


class TrendAnalysis(BaseModel):
    """Computed trends from emotional history."""
    slope_24hour: float = 0.0    # Valence slope over 24h (negative = worsening)
    slope_3day: float = 0.0
    slope_7day: float = 0.0
    volatility_7day: float = 0.0  # Std dev of valence over 7 days


class BaselineMetrics(BaseModel):
    """User baseline and deviation."""
    user_baseline_valence: float = 0.0
    deviation_from_baseline_sd: float = 0.0  # Standard deviations from baseline
    historical_variance: float = 0.0


class TemporalContext(BaseModel):
    """Temporal state information."""
    days_in_current_state: float = 0.0
    data_gap_hours: float = 0.0   # Hours since last observation
    total_observations: int = 0


class SafetyFlags(BaseModel):
    """Crisis detection flags from text modality."""
    suicidal_keywords: bool = False
    self_harm_indicators: bool = False
    hopelessness_detected: bool = False
    user_escalation_request: bool = False


class EmotionalTrendInput(BaseModel):
    """
    Complete input for the MentalHealthRouter.
    Fully compatible with downstream trend analysis and risk scoring.
    """
    user_id: str
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    current_mood: CurrentMood
    trend_analysis: TrendAnalysis
    baseline_metrics: BaselineMetrics
    temporal_context: TemporalContext
    safety_flags: SafetyFlags
    fusion_metadata: dict[str, Any] | None = None


class RoutingDecision(BaseModel):
    """Output from the MentalHealthRouter."""
    severity: Literal["MILD", "MODERATE", "SEVERE"]
    confidence: float = Field(ge=0.0, le=1.0)
    routing_reason: str = ""
    recommended_action: str = ""
    trend_input: EmotionalTrendInput
    metadata: dict[str, Any] | None = None


# ═══════════════════════════════════════════════════════════════════════════════
# TREND CALCULATION UTILITIES
# ═══════════════════════════════════════════════════════════════════════════════

def _compute_slope(entries: list[EmotionEntry]) -> float:
    """
    Compute linear regression slope of valence over time.

    Uses numpy polyfit (degree 1) on normalized timestamps.
    Returns slope in valence-units per hour.
    """
    if len(entries) < 2:
        return 0.0

    # Convert timestamps to hours-from-first
    t0 = entries[0].timestamp
    x = np.array([(e.timestamp - t0).total_seconds() / 3600 for e in entries])
    y = np.array([e.valence for e in entries])

    # Weighted by confidence
    weights = np.array([max(0.1, e.confidence) for e in entries])

    try:
        # Weighted linear regression
        w_sum = weights.sum()
        x_mean = np.average(x, weights=weights)
        y_mean = np.average(y, weights=weights)

        numerator = np.sum(weights * (x - x_mean) * (y - y_mean))
        denominator = np.sum(weights * (x - x_mean) ** 2)

        if abs(denominator) < 1e-10:
            return 0.0

        slope = numerator / denominator
        return float(np.clip(slope, -1.0, 1.0))

    except Exception:
        return 0.0


def _compute_volatility(entries: list[EmotionEntry]) -> float:
    """Standard deviation of valence values. Higher = more volatile."""
    if len(entries) < 2:
        return 0.0

    valences = [e.valence for e in entries]
    return float(np.std(valences))


def _compute_baseline(entries: list[EmotionEntry], alpha: float = 0.1) -> float:
    """
    Exponential moving average of valence.
    Alpha controls smoothing: lower = more stable baseline.
    """
    if not entries:
        return 0.0

    ema = entries[0].valence
    for entry in entries[1:]:
        ema = alpha * entry.valence + (1 - alpha) * ema

    return float(ema)


def _compute_deviation(
    current_valence: float,
    baseline: float,
    entries: list[EmotionEntry],
) -> float:
    """Deviation from baseline in standard deviation units."""
    if len(entries) < 3:
        return 0.0

    valences = [e.valence for e in entries]
    std = float(np.std(valences))

    if std < 0.01:
        return 0.0

    return float((current_valence - baseline) / std)


def _compute_days_in_state(
    current_emotion: str,
    entries: list[EmotionEntry],
) -> float:
    """How many days the user has been in the current dominant emotion state."""
    if not entries:
        return 0.0

    # Walk backwards from most recent
    first_in_state = entries[-1].timestamp
    for entry in reversed(entries):
        if entry.dominant_emotion == current_emotion:
            first_in_state = entry.timestamp
        else:
            break

    delta = datetime.now(timezone.utc) - first_in_state
    return delta.total_seconds() / 86400  # days


def _compute_data_gap(entries: list[EmotionEntry]) -> float:
    """Hours since the last observation."""
    if not entries:
        return 999.0  # Large gap = new user

    last = entries[-1].timestamp
    gap = datetime.now(timezone.utc) - last
    return gap.total_seconds() / 3600


# ═══════════════════════════════════════════════════════════════════════════════
# MENTAL HEALTH ROUTER
# ═══════════════════════════════════════════════════════════════════════════════

class MentalHealthRouter:
    """
    Deterministic severity router using emotional trends.

    Decision tree:
      1. SAFETY FLAGS → immediate SEVERE
      2. TREND-BASED:
         - Steep negative slope + low valence → SEVERE
         - Moderate negative valence → MODERATE
         - Otherwise → MILD
      3. INSUFFICIENT DATA → fall back to current mood only, reduce confidence
    """

    def route(self, trend_input: EmotionalTrendInput) -> RoutingDecision:
        """
        Route user to severity level based on emotional trends.

        Priority:
          1. Safety flags (suicidal/self-harm) → SEVERE
          2. Trend-based assessment
          3. Current mood fallback
        """
        try:
            return self._route_internal(trend_input)
        except Exception as e:
            logger.error(f"Router error: {e}", exc_info=True)
            return RoutingDecision(
                severity="MODERATE",
                confidence=0.3,
                routing_reason=f"Router error: {e}",
                recommended_action="Manual review recommended",
                trend_input=trend_input,
            )

    def _route_internal(self, ti: EmotionalTrendInput) -> RoutingDecision:
        """Internal routing logic."""

        v = ti.current_mood.valence
        a = ti.current_mood.arousal
        logger.warning(
            f"🔍 ROUTING DEBUG: valence={v:.2f}, arousal={a:.2f}, "
            f"suicidal={ti.safety_flags.suicidal_keywords}, "
            f"self_harm={ti.safety_flags.self_harm_indicators}, "
            f"hopelessness={ti.safety_flags.hopelessness_detected}, "
            f"n_obs={ti.temporal_context.total_observations}"
        )

        # ── Priority 1: Safety flags ─────────────────────────────────
        if ti.safety_flags.suicidal_keywords or ti.safety_flags.self_harm_indicators:
            reason = []
            if ti.safety_flags.suicidal_keywords:
                reason.append("suicidal keywords detected")
            if ti.safety_flags.self_harm_indicators:
                reason.append("self-harm indicators detected")

            logger.critical(f"🔍 ROUTING DEBUG: SEVERE via SAFETY FLAGS: {', '.join(reason)}")

            return RoutingDecision(
                severity="SEVERE",
                confidence=0.98,
                routing_reason=f"Safety flags: {', '.join(reason)}",
                recommended_action="Immediate crisis intervention. Show crisis resources.",
                trend_input=ti,
                metadata={"route_trigger": "safety_flags"},
            )

        # ── Priority 1b: Escalation request ──────────────────────────
        if ti.safety_flags.user_escalation_request:
            return RoutingDecision(
                severity="SEVERE",
                confidence=0.90,
                routing_reason="User explicitly requested escalation",
                recommended_action="Connect to human counselor.",
                trend_input=ti,
                metadata={"route_trigger": "user_escalation"},
            )

        # ── Gather metrics ───────────────────────────────────────────
        v = ti.current_mood.valence
        a = ti.current_mood.arousal
        conf = ti.current_mood.confidence
        slope_24h = ti.trend_analysis.slope_24hour
        slope_7d = ti.trend_analysis.slope_7day
        volatility = ti.trend_analysis.volatility_7day
        deviation = ti.baseline_metrics.deviation_from_baseline_sd
        baseline = ti.baseline_metrics.user_baseline_valence
        days_in_state = ti.temporal_context.days_in_current_state
        n_obs = ti.temporal_context.total_observations
        data_gap = ti.temporal_context.data_gap_hours

        # ── Insufficient data? ───────────────────────────────────────
        if n_obs < 3:
            # Fall back to current mood only
            severity, reason = self._classify_current_mood(v, a)
            logger.warning(f"🔍 ROUTING DEBUG: n_obs={n_obs} < 3, falling back to _classify_current_mood → {severity} ({reason})")
            return RoutingDecision(
                severity=severity,
                confidence=max(0.2, conf * 0.6),  # Reduce confidence
                routing_reason=f"Insufficient history ({n_obs} obs). {reason}",
                recommended_action=self._action_for(severity),
                trend_input=ti,
                metadata={"route_trigger": "insufficient_data", "observations": n_obs},
            )

        # ── Large data gap? ──────────────────────────────────────────
        if data_gap > 48:
            severity, reason = self._classify_current_mood(v, a)
            return RoutingDecision(
                severity=severity,
                confidence=max(0.2, conf * 0.5),
                routing_reason=f"Large data gap ({data_gap:.0f}h). {reason}",
                recommended_action=self._action_for(severity),
                trend_input=ti,
                metadata={"route_trigger": "data_gap", "gap_hours": data_gap},
            )

        # ── Priority 2: Trend-based routing ──────────────────────────
        reasons = []

        # SEVERE conditions
        is_severe = False

        # Acute negative + high arousal
        if v < -0.75 and a > 0.85:
            is_severe = True
            reasons.append(f"acute negative emotion (v={v:.2f}, a={a:.2f})")

        # Steep declining trend
        if slope_24h < -0.1 and v < -0.75:
            is_severe = True
            reasons.append(f"steep 24h decline (slope={slope_24h:.3f})")

        # Persistent negative state
        if v < -0.75 and days_in_state > 2:
            is_severe = True
            reasons.append(f"persistent negative ({days_in_state:.1f} days)")

        # Large deviation from baseline (only if actually negative)
        if deviation < -2.0 and v < -0.75:
            is_severe = True
            reasons.append(f"extreme baseline deviation ({deviation:.1f} SD)")

        # Hopelessness flag (less urgent than suicidal but still concerning)
        if ti.safety_flags.hopelessness_detected:
            if v < -0.5:
                is_severe = True
                reasons.append("hopelessness with negative valence")

        if is_severe:
            return RoutingDecision(
                severity="SEVERE",
                confidence=min(0.95, conf),
                routing_reason="; ".join(reasons),
                recommended_action="Immediate attention. Consider crisis resources.",
                trend_input=ti,
                metadata={"route_trigger": "trend_severe", "factors": reasons},
            )

        # MODERATE conditions
        is_moderate = False

        # Only trigger moderate on simple valence if the overall baseline is also leaning negative
        # (prevents one off-hand negative comment from tanking a mostly positive session)
        if v < -0.1 and (baseline < 0 or n_obs < 3):
            is_moderate = True
            reasons.append(f"moderate negative valence (v={v:.2f}, avg={baseline:.2f})")

        if slope_7d < -0.05 and v < 0:
            is_moderate = True
            reasons.append(f"7-day declining trend (slope={slope_7d:.3f})")

        if volatility > 0.4 and v < 0:
            is_moderate = True
            reasons.append(f"high emotional volatility ({volatility:.2f})")

        if deviation < -1.0 and v < 0:
            is_moderate = True
            reasons.append(f"below baseline ({deviation:.1f} SD)")

        if is_moderate:
            return RoutingDecision(
                severity="MODERATE",
                confidence=min(0.85, conf),
                routing_reason="; ".join(reasons),
                recommended_action="Monitor closely. Suggest coping strategies.",
                trend_input=ti,
                metadata={"route_trigger": "trend_moderate", "factors": reasons},
            )

        # MILD
        return RoutingDecision(
            severity="MILD",
            confidence=conf,
            routing_reason=f"Stable emotional state (v={v:.2f}, a={a:.2f})",
            recommended_action="Continue supportive dialogue.",
            trend_input=ti,
            metadata={"route_trigger": "trend_mild"},
        )

    def _classify_current_mood(
        self, valence: float, arousal: float
    ) -> tuple[str, str]:
        """Simple mood-based classification (no trend data)."""
        if valence < -0.75 and arousal > 0.85:
            return "SEVERE", f"Acute distress (v={valence:.2f}, a={arousal:.2f})"
        elif valence < -0.1:
            return "MODERATE", f"Negative mood (v={valence:.2f})"
        else:
            return "MILD", f"Stable mood (v={valence:.2f})"

    def _action_for(self, severity: str) -> str:
        """Default action for severity level."""
        actions = {
            "SEVERE": "Immediate attention. Consider crisis resources.",
            "MODERATE": "Monitor closely. Suggest coping strategies.",
            "MILD": "Continue supportive dialogue.",
        }
        return actions.get(severity, "Continue monitoring.")


# ═══════════════════════════════════════════════════════════════════════════════
# MULTIMODAL TREND BRIDGE
# ═══════════════════════════════════════════════════════════════════════════════

class MultimodalTrendBridge:
    """
    Integration layer: Fusion output → Emotional trends → MHSRS routing.

    Pipeline:
      1. Record fusion output to HistoryManager
      2. Compute trends (slopes, volatility, baseline, deviation)
      3. Build EmotionalTrendInput
      4. Route via MentalHealthRouter
      5. Return RoutingDecision
    """

    def __init__(
        self,
        history: HistoryManager | None = None,
        router: MentalHealthRouter | None = None,
    ):
        self._history = history or default_history_manager
        self._router = router or MentalHealthRouter()

    def process_turn(
        self,
        user_id: str,
        fused_output: dict[str, Any],
    ) -> RoutingDecision:
        """
        Process one turn: record → trend → route.

        Args:
            user_id: Unique user identifier
            fused_output: FusionResult dict from fusion engine

        Returns:
            RoutingDecision with severity, confidence, reasoning
        """
        start = time.perf_counter()

        # ── Step 1: Record to history ────────────────────────────────
        self._history.record_turn(user_id, fused_output)

        # ── Step 2: Get history windows ──────────────────────────────
        h_24h = self._history.get_24h(user_id)
        h_3d = self._history.get_3d(user_id)
        h_7d = self._history.get_7d(user_id)
        h_all = self._history.get_all(user_id)

        # ── Step 3: Compute trends ───────────────────────────────────
        slope_24h = _compute_slope(h_24h)
        slope_3d = _compute_slope(h_3d)
        slope_7d = _compute_slope(h_7d)
        volatility = _compute_volatility(h_7d)

        # ── Step 4: Baseline modeling ────────────────────────────────
        baseline = _compute_baseline(h_all)
        current_v = fused_output.get("valence", 0.0)
        deviation = _compute_deviation(current_v, baseline, h_all)
        hist_variance = float(np.var([e.valence for e in h_all])) if h_all else 0.0

        # ── Step 5: Temporal context ─────────────────────────────────
        current_emotion = fused_output.get("dominant_emotion", "neutral")
        days_in_state = _compute_days_in_state(current_emotion, h_all)
        data_gap = _compute_data_gap(h_all[:-1]) if len(h_all) > 1 else 0.0

        # ── Step 6: Extract safety flags ─────────────────────────────
        safety = self._extract_safety_flags(fused_output)

        # ── Step 7: Build EmotionalTrendInput ────────────────────────
        trend_input = EmotionalTrendInput(
            user_id=user_id,
            current_mood=CurrentMood(
                valence=current_v,
                arousal=fused_output.get("arousal", 0.3),
                dominant_emotion=current_emotion,
                confidence=fused_output.get("confidence", 0.5),
            ),
            trend_analysis=TrendAnalysis(
                slope_24hour=slope_24h,
                slope_3day=slope_3d,
                slope_7day=slope_7d,
                volatility_7day=volatility,
            ),
            baseline_metrics=BaselineMetrics(
                user_baseline_valence=round(baseline, 3),
                deviation_from_baseline_sd=round(deviation, 2),
                historical_variance=round(hist_variance, 4),
            ),
            temporal_context=TemporalContext(
                days_in_current_state=round(days_in_state, 2),
                data_gap_hours=round(data_gap, 1),
                total_observations=len(h_all),
            ),
            safety_flags=safety,
            fusion_metadata={
                "source_used": fused_output.get("source_used"),
                "safety_override_triggered": fused_output.get("safety_override_triggered", False),
                "disagreement_score": fused_output.get("disagreement_score", 0.0),
            },
        )

        # ── Step 8: Route ────────────────────────────────────────────
        decision = self._router.route(trend_input)

        calc_ms = (time.perf_counter() - start) * 1000
        logger.info(
            f"TrendBridge: user={user_id} → {decision.severity} "
            f"(conf={decision.confidence:.2f}, reason={decision.routing_reason[:60]}) "
            f"calc={calc_ms:.1f}ms"
        )

        return decision

    def _extract_safety_flags(self, fused_output: dict[str, Any]) -> SafetyFlags:
        """Extract safety flags from fusion output (from text modality metadata)."""
        # Check all modalities for safety flags
        all_mods = fused_output.get("all_modalities", [])

        suicidal = False
        self_harm = False
        hopelessness = False

        for mod in all_mods:
            # mod could be dict or ModalityResult
            if isinstance(mod, dict):
                meta = mod.get("metadata", {}) or {}
            else:
                meta = mod.metadata or {} if hasattr(mod, "metadata") else {}

            sf = meta.get("safety_flags", {})
            if sf.get("suicidal_keywords"):
                suicidal = True
            if sf.get("self_harm_indicators"):
                self_harm = True
            if sf.get("hopelessness_detected"):
                hopelessness = True

        # Also check fusion-level safety override
        if fused_output.get("safety_override_triggered"):
            suicidal = True  # Safety override implies crisis

        return SafetyFlags(
            suicidal_keywords=suicidal,
            self_harm_indicators=self_harm,
            hopelessness_detected=hopelessness,
        )


# ═══════════════════════════════════════════════════════════════════════════════
# GLOBAL INSTANCE
# ═══════════════════════════════════════════════════════════════════════════════

trend_bridge = MultimodalTrendBridge()
