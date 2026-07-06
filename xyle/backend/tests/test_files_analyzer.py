from __future__ import annotations

import pytest

from app.files.analyzer import detect_source_type


def test_detect_source_type_pdf():
    source, kind = detect_source_type("report.pdf", "application/pdf")
    assert source == "pdf"
    assert kind == "document"


def test_detect_source_type_png():
    source, kind = detect_source_type("photo.png", "image/png")
    assert source == "image/png"
    assert kind == "image"


def test_detect_source_type_unsupported():
    with pytest.raises(ValueError):
        detect_source_type("archive.zip", "application/zip")
