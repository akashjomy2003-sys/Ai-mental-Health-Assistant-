# Mental Health Severity Routing System - Usage Guide

## Table of Contents
1. [Installation](#installation)
2. [Basic Usage](#basic-usage)
3. [Configuration](#configuration)
4. [Integration Guide](#integration-guide)
5. [Explainability](#explainability)
6. [Troubleshooting](#troubleshooting)

## Installation

### Prerequisites
- Python 3.9 or higher
- pip package manager

### Install Dependencies

```bash
cd "c:\Antigravitty\MAJORRRRRR\Trend analyisn Miro"
pip install -r requirements.txt
```

## Basic Usage

### 1. Import Required Components

```python
from mhsrs import MentalHealthRouter, EmotionalTrendInput
from mhsrs.models import *
```

### 2. Create Router Instance

```python
# Use default configuration
router = MentalHealthRouter()

# Or with custom config
from mhsrs.config import RouterConfig
config = RouterConfig.load_from_file("config/default_config.yaml")
router = MentalHealthRouter(config=config)
```

### 3. Prepare Input Data

```python
input_data = EmotionalTrendInput(
    user_id="unique_user_id",
    emotional_trend_data=EmotionalTrendData(
        current_mood=CurrentMood(
            valence=-0.3,      # -1 (sad) to +1 (happy)
            arousal=0.5,       # 0 (calm) to 1 (excited)
            confidence=0.85    # Model confidence
        ),
        trend_analysis=TrendAnalysis(
            slope_7day=-0.2,   # Negative = declining
            slope_3day=-0.15,
            slope_24hour=-0.1,
            volatility_7day=0.3
        ),
        baseline_metrics=BaselineMetrics(
            user_baseline_valence=0.2,
            deviation_from_baseline_sd=1.8,  # Standard deviations
            historical_variance=0.25
        ),
        temporal_context=TemporalContext(
            days_in_current_state=5,
            data_gap_hours=0
        ),
        flags=SafetyFlags(
            suicidal_keywords=False,
            self_harm_indicators=False,
            user_escalation_request=False
        )
    )
)
```

### 4. Route the User

```python
decision = router.route(input_data)

print(f"Severity: {decision.severity_classification.value}")
print(f"Route to: {decision.route_to.value}")
print(f"Confidence: {decision.confidence_level:.0%}")
```

## Configuration

### Loading Configuration

```python
# From YAML file
config = RouterConfig.load_from_file("config/default_config.yaml")

# From dictionary
config_dict = {
    "version": "v1.0.0",
    "severity_thresholds": {
        "baseline_deviation_moderate": 1.5,
        "baseline_deviation_severe": 2.5
    }
}
config = RouterConfig.load_from_dict(config_dict)
```

### Modifying Configuration

```python
# Adjust thresholds
config.severity_thresholds.baseline_deviation_severe = 2.0

# Adjust hysteresis delays
config.hysteresis.severe_to_moderate_days = 7

# Disable hysteresis (for testing)
config.hysteresis.enabled = False

# Create router with custom config
router = MentalHealthRouter(config=config)
```

### Saving Configuration

```python
config.save_to_file("config/custom_config.yaml")
```

## Integration Guide

### Integration with Emotion Analysis System

```python
# Assume you have an emotion analysis system that outputs:
# {
#   "user_id": "...",
#   "current_emotions": {...},
#   "trends": {...},
#   "baseline": {...}
# }

def convert_to_mhsrs_input(emotion_data):
    """Convert your emotion data to MHSRS input format."""
    return EmotionalTrendInput(
        user_id=emotion_data["user_id"],
        emotional_trend_data=EmotionalTrendData(
            current_mood=CurrentMood(
                valence=emotion_data["current_emotions"]["valence"],
                arousal=emotion_data["current_emotions"]["arousal"],
                confidence=emotion_data["current_emotions"]["confidence"]
            ),
            trend_analysis=TrendAnalysis(
                slope_7day=emotion_data["trends"]["slope_7day"],
                slope_3day=emotion_data["trends"]["slope_3day"],
                slope_24hour=emotion_data["trends"]["slope_24hour"],
                volatility_7day=emotion_data["trends"]["volatility"]
            ),
            baseline_metrics=BaselineMetrics(
                user_baseline_valence=emotion_data["baseline"]["valence"],
                deviation_from_baseline_sd=emotion_data["baseline"]["deviation_sd"],
                historical_variance=emotion_data["baseline"]["variance"]
            ),
            temporal_context=TemporalContext(
                days_in_current_state=emotion_data["duration_days"],
                data_gap_hours=0
            ),
            flags=SafetyFlags(
                suicidal_keywords=emotion_data.get("flags", {}).get("suicidal", False),
                self_harm_indicators=emotion_data.get("flags", {}).get("self_harm", False)
            )
        )
    )

# Use in your pipeline
emotion_data = your_emotion_system.analyze(user_id)
routing_input = convert_to_mhsrs_input(emotion_data)
decision = router.route(routing_input)
```

### Integration with Intervention System

```python
def apply_intervention(decision):
    """Apply the recommended intervention based on routing decision."""
    
    if decision.route_to == RouteTarget.SELF_HELP:
        # Provide self-help resources
        self_help_bot.activate(decision.user_id)
        
    elif decision.route_to == RouteTarget.PSYCHOLOGIST:
        # Connect with psychologist bot
        psychologist_bot.start_session(decision.user_id)
        
    elif decision.route_to == RouteTarget.PSYCHIATRIST:
        # Alert human clinician
        alert_system.notify_clinician(
            user_id=decision.user_id,
            severity=decision.severity_classification,
            explanation=router.get_clinician_explanation(decision)
        )
    
    # Send user message
    user_message = router.get_user_explanation(decision)
    messaging_system.send(decision.user_id, user_message)
```

### API Endpoint Example (FastAPI)

```python
from fastapi import FastAPI
from mhsrs import MentalHealthRouter

app = FastAPI()
router_instance = MentalHealthRouter()

@app.post("/route")
async def route_user(input_data: EmotionalTrendInput):
    """Route user based on emotional trend data."""
    decision = router_instance.route(input_data)
    return decision.dict()

@app.get("/explain/{user_id}")
async def get_explanation(user_id: str, decision_id: str):
    """Get explanation for a previous decision."""
    # Load decision from database
    decision = load_decision_from_db(decision_id)
    
    return {
        "clinician": router_instance.get_clinician_explanation(decision),
        "user": router_instance.get_user_explanation(decision)
    }
```

## Explainability

### Developer Debug Information

```python
decision = router.route(input_data)

debug_info = decision.explainability.developer_debug
print(f"Decision path: {debug_info.decision_path}")
print(f"Thresholds: {debug_info.threshold_values}")
print(f"Execution time: {debug_info.execution_time_ms}ms")
```

### Clinician Explanation

```python
clinician_text = router.get_clinician_explanation(decision)
print(clinician_text)

# Output:
# Severity Assessment: MODERATE
#
# Reasoning:
#   • Mood is 1.8 standard deviations below personal baseline
#   • Gradual emotional decline observed
#   • Distress has lasted 5 days (sub-acute)
#
# Data Quality: High confidence (85%)
```

### User Explanation

```python
user_text = router.get_user_explanation(decision)
print(user_text)

# Output:
# We've noticed your mood has been lower than usual.
# To help you feel better, we're connecting you with
# additional support options...
```

### Access Contributing Signals

```python
signals = decision.explainability.contributing_signals

print(f"Trend: {signals.trend_direction.value}")
print(f"Deviation: {signals.baseline_deviation_severity.value}")
print(f"Volatility: {signals.volatility_level.value}")
print(f"Duration: {signals.duration_category.value}")
```

## Troubleshooting

### Issue: Low Confidence Classifications

**Problem:** System classifies as MODERATE due to low confidence

**Solution:**
```python
# Check confidence threshold
print(f"Confidence: {input_data.emotional_trend_data.current_mood.confidence}")
print(f"Threshold: {router.config.severity_thresholds.low_confidence_threshold}")

# Adjust threshold if needed
router.config.severity_thresholds.low_confidence_threshold = 0.5
```

### Issue: Hysteresis Blocking De-escalation

**Problem:** User improved but still routed to high severity

**Solution:**
```python
# Check hysteresis state
state = decision.hysteresis_state
print(f"Can de-escalate: {state.can_deescalate}")
print(f"Days until eligible: {state.days_until_deescalation_eligible}")

# This is intentional behavior - wait for stability
# Or disable hysteresis for testing:
router.config.hysteresis.enabled = False
```

### Issue: Unexpected Severity Classification

**Problem:** Classification doesn't match expectations

**Solution:**
```python
# Examine decision path
debug = decision.explainability.developer_debug
print(f"Decision path: {debug.decision_path}")
print(f"Thresholds: {debug.threshold_values}")

# Check which rule fired
if "override" in debug.decision_path:
    print("Safety override triggered!")
elif "baseline_deviation" in debug.decision_path:
    print("Triggered by baseline deviation")
```

### Issue: Missing Audit Logs

**Problem:** No logs being generated

**Solution:**
```python
# Check logging configuration
print(f"Audit enabled: {router.config.logging.enable_audit_logs}")
print(f"Log directory: {router.audit_logger.log_dir}")

# Enable logging
router.config.logging.enable_audit_logs = True
router.config.logging.log_level = "INFO"
```

## Advanced Usage

### Batch Processing

```python
users_data = [input_data_1, input_data_2, input_data_3]

decisions = []
for user_data in users_data:
    decision = router.route(user_data)
    decisions.append(decision)

# Analyze results
severe_count = sum(1 for d in decisions if d.severity_classification == SeverityLevel.SEVERE)
print(f"SEVERE cases: {severe_count}/{len(decisions)}")
```

### JSON Serialization

```python
# Convert decision to JSON
decision_json = decision.json(indent=2)

# Save to file
with open("decision.json", "w") as f:
    f.write(decision_json)

# Load from JSON
from mhsrs.models import RoutingDecision
with open("decision.json", "r") as f:
    loaded_decision = RoutingDecision.parse_raw(f.read())
```

### Testing Custom Scenarios

```python
# Create test scenario
test_input = EmotionalTrendInput(...)
decision = router.route(test_input)

assert decision.severity_classification == SeverityLevel.MODERATE
assert decision.route_to == RouteTarget.PSYCHOLOGIST
```

---

For more information, see the [README](README.md) and [Design Document](mental_health_routing_system_design.md).
