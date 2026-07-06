from __future__ import annotations

from app.generation.think_split import ThinkSplitter, strip_think_tags


def _run(chunks: list[str]) -> tuple[str, str]:
    s = ThinkSplitter()
    content: list[str] = []
    thinking: list[str] = []
    for c in chunks:
        for kind, seg in s.feed(c):
            (thinking if kind == "thinking" else content).append(seg)
    for kind, seg in s.flush():
        (thinking if kind == "thinking" else content).append(seg)
    return "".join(content), "".join(thinking)


def test_plain_content_passthrough():
    content, thinking = _run(["Hello ", "world"])
    assert content == "Hello world"
    assert thinking == ""


def test_single_chunk_think_block():
    content, thinking = _run(["<think>reasoning here</think>The answer."])
    assert content == "The answer."
    assert thinking == "reasoning here"


def test_think_split_across_chunks():
    content, thinking = _run(["<thi", "nk>step 1", " step 2</thi", "nk>Final"])
    assert content == "Final"
    assert thinking == "step 1 step 2"


def test_close_tag_split_across_chunks():
    content, thinking = _run(["<think>abc</thin", "k>xyz"])
    assert thinking == "abc"
    assert content == "xyz"


def test_content_before_think():
    content, thinking = _run(["Intro <think>secret</think> outro"])
    assert content == "Intro  outro"
    assert thinking == "secret"


def test_unclosed_think_flushes_as_thinking():
    content, thinking = _run(["<think>still thinking..."])
    assert content == ""
    assert thinking == "still thinking..."


def test_alternate_tag_names():
    content, thinking = _run(["<reasoning>r</reasoning>A"])
    assert content == "A"
    assert thinking == "r"


def test_strip_think_tags_pair():
    assert strip_think_tags("<think>secret</think>The answer.") == "The answer."


def test_strip_think_tags_dangling():
    assert strip_think_tags("Answer first<think>leftover reasoning") == "Answer first"


def test_strip_think_tags_no_tags():
    assert strip_think_tags("Just a normal answer") == "Just a normal answer"
