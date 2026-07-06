from __future__ import annotations

from enum import Enum


class ReasoningEffort(str, Enum):
    FAST = "fast"
    NORMAL = "normal"
    DEEP = "deep"
    MAX = "max"
