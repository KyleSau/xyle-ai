"""Incremental splitter for inline reasoning tags in a token stream.

Many local models (Qwen3, DeepSeek-R1 distills, etc.) emit their chain of
thought inline as ``<think> ... </think>`` inside the normal content stream
instead of using Ollama's native ``thinking`` field. This splitter pulls that
reasoning out of the content as it streams so it can be surfaced as separate
"thinking" events and kept out of the final answer.

It is tolerant of tags that are split across chunk boundaries.
"""

from __future__ import annotations

import re

OPEN_TAGS = ("<think>", "<thinking>", "<reasoning>")
CLOSE_TAGS = ("</think>", "</thinking>", "</reasoning>")

_THINK_BLOCK = re.compile(
    r"<(think|thinking|reasoning)\b[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_DANGLING_OPEN = re.compile(
    r"<(think|thinking|reasoning)\b[^>]*>.*\Z",
    re.IGNORECASE | re.DOTALL,
)


def strip_think_tags(text: str) -> str:
    """Remove inline reasoning blocks from a complete (non-streamed) answer.

    Handles well-formed ``<think>...</think>`` pairs as well as a dangling open
    tag with no close (treats the remainder as reasoning)."""
    if not text or "<" not in text:
        return text
    cleaned = _THINK_BLOCK.sub("", text)
    cleaned = _DANGLING_OPEN.sub("", cleaned)
    return cleaned.strip()


class ThinkSplitter:
    def __init__(self) -> None:
        self._buf = ""
        self._in_think = False

    @staticmethod
    def _find_first(haystack: str, needles: tuple[str, ...]) -> tuple[int, str]:
        best_idx = -1
        best_tag = ""
        for tag in needles:
            idx = haystack.find(tag)
            if idx != -1 and (best_idx == -1 or idx < best_idx):
                best_idx = idx
                best_tag = tag
        return best_idx, best_tag

    @staticmethod
    def _hold_back(buf: str, needles: tuple[str, ...]) -> int:
        """Length of the trailing substring to keep buffered because it may be
        the start of one of ``needles`` whose remainder hasn't arrived yet."""
        max_tag = max(len(t) for t in needles)
        max_check = min(len(buf), max_tag - 1)
        for n in range(max_check, 0, -1):
            suffix = buf[-n:]
            if any(tag.startswith(suffix) for tag in needles):
                return n
        return 0

    def feed(self, text: str) -> list[tuple[str, str]]:
        """Feed a chunk of streamed text; returns ``(kind, segment)`` pairs
        where ``kind`` is ``"content"`` or ``"thinking"``. Segments may be empty
        and are filtered out by the caller naturally (empty strings)."""
        if not text:
            return []
        out: list[tuple[str, str]] = []
        self._buf += text
        while self._buf:
            if not self._in_think:
                idx, tag = self._find_first(self._buf, OPEN_TAGS)
                if idx == -1:
                    hold = self._hold_back(self._buf, OPEN_TAGS)
                    emit = self._buf[: len(self._buf) - hold]
                    if emit:
                        out.append(("content", emit))
                    self._buf = self._buf[len(self._buf) - hold :]
                    break
                if idx > 0:
                    out.append(("content", self._buf[:idx]))
                self._buf = self._buf[idx + len(tag) :]
                self._in_think = True
            else:
                idx, tag = self._find_first(self._buf, CLOSE_TAGS)
                if idx == -1:
                    hold = self._hold_back(self._buf, CLOSE_TAGS)
                    emit = self._buf[: len(self._buf) - hold]
                    if emit:
                        out.append(("thinking", emit))
                    self._buf = self._buf[len(self._buf) - hold :]
                    break
                if idx > 0:
                    out.append(("thinking", self._buf[:idx]))
                self._buf = self._buf[idx + len(tag) :]
                self._in_think = False
        return out

    def flush(self) -> list[tuple[str, str]]:
        """Emit anything still buffered once the stream ends."""
        if not self._buf:
            return []
        kind = "thinking" if self._in_think else "content"
        seg = self._buf
        self._buf = ""
        return [(kind, seg)]
