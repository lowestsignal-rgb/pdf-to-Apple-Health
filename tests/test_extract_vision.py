"""Tests for PDF extraction and the vision client (synthetic PDFs,
mocked HTTP — no model and no network are needed).
"""

import json

import pymupdf

from healthcards.extract import extract_pages
from healthcards.vision import describe_image


def _make_pdf(pages):
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=11)
    return doc.tobytes()


def test_text_page_needs_no_vision():
    pdf = _make_pdf(["WBC 4.8 10*3/uL 4.0 - 10.5\n" * 5])
    pages = extract_pages(pdf)
    assert len(pages) == 1
    assert "WBC" in pages[0]["text"]
    assert pages[0]["needs_vision"] is False
    assert pages[0]["image_png"] is None


def test_blank_page_needs_vision_and_renders():
    pdf = _make_pdf(["WBC 4.8 10*3/uL\n" * 5, ""])
    pages = extract_pages(pdf)
    assert pages[0]["needs_vision"] is False
    assert pages[1]["needs_vision"] is True
    assert pages[1]["image_png"] is not None
    assert pages[1]["image_png"][:8] == b"\x89PNG\r\n\x1a\n"


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_vision_parses_json_rows(monkeypatch):
    seen = {}

    def fake_post(url, **kwargs):
        body = kwargs["json"]
        seen["url"] = url
        seen["model"] = body["model"]
        assert body["messages"][0]["content"][1]["type"] == "image_url"
        return _FakeResponse({"choices": [{"message": {"content": json.dumps({
            "results": [
                {"name": "Glucose", "value": 94, "unit": "mg/dL",
                 "flag": None, "date": "2026-08-03"},
                {"name": "Sodium", "value": 140, "unit": "mmol/L",
                 "flag": None, "date": None},
            ]})}}]})

    import healthcards.vision as vision_mod
    monkeypatch.setattr(vision_mod.requests, "post", fake_post)
    rows = describe_image(b"\x89PNG fake", base_url="http://localhost:11434/v1",
                          model="qwen2.5vl:3b")
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"
    assert seen["model"] == "qwen2.5vl:3b"
    assert rows[0]["name"] == "Glucose" and rows[0]["value"] == 94.0
    assert rows[0]["confidence"] == "low"  # vision rows are never trusted
    assert rows[0]["source"] == "vision"
    assert rows[1]["date"] is None
