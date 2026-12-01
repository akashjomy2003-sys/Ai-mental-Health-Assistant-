# Mental Health Severity Routing System (MHSRS)

A deterministic, rule-based mental health triage system that routes users to appropriate support interventions based on emotional trend analysis.

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 🎯 Overview

MHSRS is a **medical-adjacent safety system** designed to:
- ✅ Classify mental health severity (MILD, MODERATE, SEVERE)
- ✅ Route users to appropriate interventions (self-help, psychologist, psychiatrist)
- ✅ Provide explainable, auditable decisions
- ✅ Implement safety-critical escalation logic
- ✅ Prevent rapid state oscillations (hysteresis)

**Key Features:**
- 🔒 **Deterministic** - No LLM reasoning, fully reproducible
- 📊 **Trend-based** - Analyzes patterns over time, not snapshots
- 🚨 **Safety-first** - Immediate escalation for crisis situations
- 📝 **Explainable** - Multi-stakeholder explanations (dev/clinician/user)
- 🧪 **Validated** - Clinical vignettes and comprehensive tests

## 📁 Project Structure

```
Trend analyisn Miro/
├── mhsrs/                      # Core package
│   ├── __init__.py            # Package exports
│   ├── models.py              # Pydantic data models
│   ├── config.py              # Configuration management
│   ├── classifier.py          # Severity classification logic
│   ├── hysteresis.py          # Hysteresis state management
│   ├── explainability.py      # Explanation generation
│   ├── audit.py               # Audit logging
│   └── router.py              # Main routing orchestrator
├── tests/                      # Test suite
│   ├── test_mhsrs.py          # Unit & integration tests
│   └── clinical_vignettes.py  # Clinical validation scenarios
├── examples/                   # Usage examples
│   └── demo.py                # Demonstration scripts
├── config/                     # Configuration files
│   └── default_config.yaml    # Default configuration
├── logs/                       # Audit logs (created at runtime)
├── requirements.txt           # Python dependencies
└── README.md                  # This file
```

## 🚀 Quick Start

### Installation

```bash
# Clone or navigate to the project directory
cd "c:\Antigravitty\MAJORRRRRR\Trend analyisn Miro"

# Install dependencies
pip install -r requirements.txt
```

### Basic Usage

```python
from mhsrs import MentalHealthRouter, EmotionalTrendInput
from mhsrs.models import *

# Initialize router
router = MentalHealthRouter()

# Create input data
input_data = EmotionalTrendInput(
    user_id="user_12345",
    emotional_trend_data=EmotionalTrendData(
        current_mood=CurrentMood(valence=0.3, arousal=0.4, confidence=0.85),
        trend_analysis=TrendAnalysis(
            slope_7day=0.1,
            slope_3day=0.05,
            slope_24hour=0.02,
            volatility_7day=0.15
        ),
        baseline_metrics=BaselineMetrics(
            user_baseline_valence=0.25,
            deviation_from_baseline_sd=0.8,
            historical_variance=0.2
        ),
        temporal_context=TemporalContext(
            days_in_current_state=2,
            data_gap_hours=0
        ),
        flags=SafetyFlags()
    )
)

# Route the user
decision = router.route(input_data)

# Access results
print(f"Severity: {decision.severity_classification.value}")
print(f"Route to: {decision.route_to.value}")
print(f"Confidence: {decision.confidence_level:.0%}")

# Get explanations
print("\nClinician Explanation:")
print(router.get_clinician_explanation(decision))

print("\nUser Explanation:")
print(router.get_user_explanation(decision))
```

## 📚 Running Examples

```bash
# Run all demonstration examples
python examples/demo.py

# Run clinical vignettes
python tests/clinical_vignettes.py

# Run unit tests
pytest tests/test_mhsrs.py -v
```

## ⚙️ Configuration

### Using Default Configuration

```python
from mhsrs import MentalHealthRouter

# Uses default configuration
router = MentalHealthRouter()
```

### Custom Configuration

```python
from mhsrs import MentalHealthRouter, RouterConfig

# Load from YAML
config = RouterConfig.load_from_file("config/default_config.yaml")

# Or create programmatically
config = RouterConfig()
config.severity_thresholds.baseline_deviation_severe = 2.0
config.hysteresis.severe_to_moderate_days = 7

router = MentalHealthRouter(config=config)
```

### Key Configuration Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `baseline_deviation_moderate` | 1.5 SD | MODERATE threshold |
| `baseline_deviation_severe` | 2.5 SD | SEVERE threshold |
| `rapid_decline_threshold` | -0.6 | Rapid decline slope |
| `severe_to_moderate_days` | 5 days | De-escalation delay |
| `moderate_to_mild_days` | 3 days | De-escalation delay |

## 🧠 Severity Classification

### Classification Levels

| Level | Criteria | Route |
|-------|----------|-------|
| **MILD** | • < 1.5 SD from baseline<br>• Stable or improving trend<br>• Low volatility | Self-help bot |
| **MODERATE** | • 1.5-2.5 SD from baseline<br>• Declining trend (3-7 days)<br>• Moderate volatility | Psychologist bot |
| **SEVERE** | • > 2.5 SD from baseline<br>• Rapid decline<br>• Safety flags triggered | Psychiatrist referral |

### Safety Overrides

These conditions **immediately** escalate to SEVERE:
- 🚨 Suicidal ideation detected
- 🚨 Self-harm indicators
- 🚨 Rapid deterioration (≥3 SD drop in 24h)
- 🚨 User manual escalation request

## 📊 Input Schema

```json
{
  "user_id": "string",
  "timestamp": "2026-02-02T12:00:00Z",
  "emotional_trend_data": {
    "current_mood": {
      "valence": 0.3,
      "arousal": 0.4,
      "confidence": 0.85
    },
    "trend_analysis": {
      "slope_7day": 0.1,
      "slope_3day": 0.05,
      "slope_24hour": 0.02,
      "volatility_7day": 0.15
    },
    "baseline_metrics": {
      "user_baseline_valence": 0.25,
      "deviation_from_baseline_sd": 0.8,
      "historical_variance": 0.2
    },
    "temporal_context": {
      "days_in_current_state": 2,
      "last_positive_day": null,
      "data_gap_hours": 0
    },
    "flags": {
      "suicidal_keywords": false,
      "self_harm_indicators": false,
      "user_escalation_request": false
    }
  }
}
```

## 🔍 Output Schema

```json
{
  "severity_classification": "MILD",
  "route_to": "self_help",
  "confidence_level": 0.85,
  "hysteresis_state": {
    "current_state": "MILD",
    "can_deescalate": true
  },
  "explainability": {
    "primary_factors": [
      "Mood is close to personal baseline (0.8 SD)",
      "Positive trend: mood is improving"
    ]
  },
  "recommended_actions": [...]
}
```

## 🔄 Integration with MIRO v2.0

```python
# Example integration with upstream emotion analysis
from miro_v2 import EmotionEngine  # Your existing system
from mhsrs import MentalHealthRouter

emotion_engine = EmotionEngine()
router = MentalHealthRouter()

# Get emotional trend from MIRO
emotion_data = emotion_engine.analyze_user("user_12345")

# Convert to MHSRS input format
routing_input = convert_miro_to_mhsrs(emotion_data)

# Route the user
decision = router.route(routing_input)

# Apply intervention
apply_intervention(decision.route_to, user_id="user_12345")
```

## 🧪 Testing

### Run All Tests

```bash
pytest tests/test_mhsrs.py -v
```

### Run Clinical Vignettes

```bash
python tests/clinical_vignettes.py
```

**Clinical Vignettes Include:**
- ✅ Normal day (healthy mood fluctuations)
- ✅ Stressful week (coping with stress)
- ✅ Mild depression onset
- ✅ Moderate depression
- ✅ Severe depression
- ✅ Acute crisis (suicidal ideation)
- ✅ Bipolar mania
- ✅ Recovery phase

## 📝 Audit Logging

All routing decisions are automatically logged to `logs/audit_YYYYMMDD.jsonl`:

```json
{
  "timestamp": "2026-02-02T12:00:00Z",
  "log_id": "550e8400-e29b-41d4-a716-446655440000",
  "user_id_hash": "a1b2c3d4...",
  "severity": "MILD",
  "route": "self_help",
  "confidence": 0.85,
  "requires_clinical_review": false,
  "retention_days": 2555
}
```

## 🛡️ Safety & Compliance

- **HIPAA-ready**: User IDs are hashed in logs
- **Audit trail**: 7-year retention (configurable)
- **Clinical review**: Flagged for SEVERE cases
- **Deterministic**: Reproducible decisions for review
- **Explainable**: Multi-stakeholder explanations

## 🔧 Advanced Topics

### Hysteresis Management

Prevents "ping-ponging" between severity levels:

```python
# Escalation: IMMEDIATE (safety first)
MILD → MODERATE → SEVERE  # No delay

# De-escalation: DELAYED (ensure stability)
SEVERE → MODERATE  # Requires 5 days of improvement
MODERATE → MILD    # Requires 3 days of improvement
```

### Custom Explainability

```python
# Get different explanation formats
clinician_explanation = router.get_clinician_explanation(decision)
user_explanation = router.get_user_explanation(decision)
debug_info = decision.explainability.developer_debug
```

## 📖 Design Document

See [`mental_health_routing_system_design.md`](C:\Users\Mridhul\.gemini\antigravity\brain\dbdc6cce-9043-41fa-b8ad-1d625ec62d69\mental_health_routing_system_design.md) for complete system design, decision logic, and architecture.

## 🤝 Contributing

1. All thresholds should be externalized to `config.yaml`
2. Add test vignettes for new classification rules
3. Update documentation for API changes
4. Ensure all decisions remain explainable

## 📄 License

MIT License - See LICENSE file for details

## 🙏 Acknowledgments

Built for integration with MIRO v2.0 Real-Time Emotion Analysis Engine

---

**Version:** 1.0.0  
**Last Updated:** 2026-02-02  
**Status:** Production Ready ✅
