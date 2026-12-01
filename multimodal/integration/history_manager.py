"""
Emotional History Manager — Per-User Emotional State Storage

╔══════════════════════════════════════════════════════════════════════════════╗
║  Storage Abstraction                                                        ║
║                                                                              ║
║  Interface: HistoryStore (abstract)                                         ║
║    - append(user_id, entry)                                                 ║
║    - get_window(user_id, hours)                                             ║
║    - get_all(user_id)                                                       ║
║                                                                              ║
║  Implementation: InMemoryHistoryStore (Phase 1)                             ║
║    - Dict[user_id → deque[EmotionEntry]]                                    ║
║    - Max 10,000 entries per user                                            ║
║    - Auto-prunes entries older than 7 days                                  ║
║                                                                              ║
║  Future: PostgresHistoryStore (Phase 2)                                     ║
║    - Same interface, backed by database                                     ║
║    - Just swap implementation in config                                     ║
╚══════════════════════════════════════════════════════════════════════════════╝

Performance: O(n) window queries, O(1) append. Pruning is lazy (on access).
"""

import time
import logging
from abc import ABC, abstractmethod
from collections import defaultdict, deque
from datetime import datetime, timezone, timedelta
from typing import Any

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA MODEL
# ═══════════════════════════════════════════════════════════════════════════════

class EmotionEntry(BaseModel):
    """Single emotional state observation for a user."""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    valence: float = Field(ge=-1.0, le=1.0)
    arousal: float = Field(ge=0.0, le=1.0)
    dominant_emotion: str = "neutral"
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    source_used: str = "unknown"
    safety_override: bool = False


# ═══════════════════════════════════════════════════════════════════════════════
# ABSTRACT STORE INTERFACE
# ═══════════════════════════════════════════════════════════════════════════════

class HistoryStore(ABC):
    """
    Abstract interface for emotional history storage.
    Swap implementations (in-memory → Postgres) without changing consumers.
    """

    @abstractmethod
    def append(self, user_id: str, entry: EmotionEntry) -> None:
        """Add a new emotional observation for a user."""
        ...

    @abstractmethod
    def get_window(self, user_id: str, hours: float) -> list[EmotionEntry]:
        """Get all entries within the last `hours` hours."""
        ...

    @abstractmethod
    def get_all(self, user_id: str) -> list[EmotionEntry]:
        """Get all stored history for a user."""
        ...

    @abstractmethod
    def get_entry_count(self, user_id: str) -> int:
        """Get number of stored entries for a user."""
        ...

    @abstractmethod
    def clear_user(self, user_id: str) -> None:
        """Clear all stored history for a user."""
        ...


# ═══════════════════════════════════════════════════════════════════════════════
# IN-MEMORY IMPLEMENTATION
# ═══════════════════════════════════════════════════════════════════════════════

class InMemoryHistoryStore(HistoryStore):
    """
    In-memory emotional history store.

    - Dict[user_id → deque[EmotionEntry]]
    - Thread-safe for single-process (FastAPI is single-threaded per worker)
    - Auto-prunes entries older than max_age_days on access
    - Max entries per user: 10,000
    """

    def __init__(self, max_entries: int = 10_000, max_age_days: int = 7):
        self._store: dict[str, deque[EmotionEntry]] = defaultdict(deque)
        self._max_entries = max_entries
        self._max_age_days = max_age_days

    def append(self, user_id: str, entry: EmotionEntry) -> None:
        """Add entry and enforce max size."""
        entries = self._store[user_id]
        entries.append(entry)

        # Enforce max entries
        while len(entries) > self._max_entries:
            entries.popleft()

    def get_window(self, user_id: str, hours: float) -> list[EmotionEntry]:
        """Get entries within the last N hours."""
        if user_id not in self._store:
            return []

        self._prune(user_id)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        return [e for e in self._store[user_id] if e.timestamp >= cutoff]

    def get_all(self, user_id: str) -> list[EmotionEntry]:
        """Get all stored entries for user."""
        if user_id not in self._store:
            return []
        self._prune(user_id)
        return list(self._store[user_id])

    def get_entry_count(self, user_id: str) -> int:
        return len(self._store.get(user_id, []))

    def clear_user(self, user_id: str) -> None:
        """Clear all stored history for a user."""
        if user_id in self._store:
            self._store[user_id].clear()
            logger.info(f"Cleared history for user={user_id}")

    def _prune(self, user_id: str) -> None:
        """Remove entries older than max_age_days."""
        if user_id not in self._store:
            return

        cutoff = datetime.now(timezone.utc) - timedelta(days=self._max_age_days)
        entries = self._store[user_id]

        # Deque is ordered by time — pop from left until within range
        while entries and entries[0].timestamp < cutoff:
            entries.popleft()


# ═══════════════════════════════════════════════════════════════════════════════
# HISTORY MANAGER (facade)
# ═══════════════════════════════════════════════════════════════════════════════

class HistoryManager:
    """
    Facade over the history store.

    Provides convenience methods for:
      - Adding fusion results as history entries
      - Querying by standard windows (24h, 3d, 7d)
      - Getting user statistics
    """

    def __init__(self, store: HistoryStore | None = None):
        self._store = store or InMemoryHistoryStore()

    def record_turn(self, user_id: str, fusion_result: dict[str, Any]) -> EmotionEntry:
        """
        Record a fusion result as a history entry.

        Args:
            user_id: Unique user identifier
            fusion_result: FusionResult dict from fusion engine

        Returns:
            The created EmotionEntry
        """
        entry = EmotionEntry(
            valence=fusion_result.get("valence", 0.0),
            arousal=fusion_result.get("arousal", 0.3),
            dominant_emotion=fusion_result.get("dominant_emotion", "neutral"),
            confidence=fusion_result.get("confidence", 0.5),
            source_used=fusion_result.get("source_used", "unknown"),
            safety_override=fusion_result.get("safety_override_triggered", False),
        )

        self._store.append(user_id, entry)

        logger.debug(
            f"History: recorded {entry.dominant_emotion} "
            f"(v={entry.valence:.2f}) for user={user_id} "
            f"(total={self._store.get_entry_count(user_id)})"
        )

        return entry

    def get_24h(self, user_id: str) -> list[EmotionEntry]:
        return self._store.get_window(user_id, hours=24)

    def get_3d(self, user_id: str) -> list[EmotionEntry]:
        return self._store.get_window(user_id, hours=72)

    def get_7d(self, user_id: str) -> list[EmotionEntry]:
        return self._store.get_window(user_id, hours=168)

    def get_all(self, user_id: str) -> list[EmotionEntry]:
        return self._store.get_all(user_id)

    def get_entry_count(self, user_id: str) -> int:
        return self._store.get_entry_count(user_id)

    def clear_user(self, user_id: str) -> None:
        """Clear all history for a user (called on new session)."""
        self._store.clear_user(user_id)


# ═══════════════════════════════════════════════════════════════════════════════
# GLOBAL INSTANCE
# ═══════════════════════════════════════════════════════════════════════════════

history_manager = HistoryManager()
