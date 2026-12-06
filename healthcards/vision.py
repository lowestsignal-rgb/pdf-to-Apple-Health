"""Vision extraction through an OpenAI-compatible chat-completions API.

One code path serves both backends:
  - Local: Ollama, e.g. base_url http://localhost:11434/v1,
    model qwen2.5vl:3b (Qwen2.5-VL-3B, ~2.6 GB VRAM at Q4).
    No API key needed; the default key "ollama" is sent for shape only.
  - Cloud (BYOK): any OpenAI-compatible vision endpoint — set
    VISION_BASE_URL / VISION_MODEL / VISION_API_KEY to your provider.

Only pages flagged as text-poor ever reach this module, and only the
page image is sent. The model is asked for a strict JSON object; the
result is parsed into candidate rows in the same shape as the text
parser produces, so the review UI treats both sources identically.
"""

import base64
import json

import requests

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "qwen2.5vl:3b"

PROMPT = """\
You are reading a photo or scan of a laboratory results page.
Return ONLY a JSON object of this exact shape, no other text:
{"results": [{"name": "test name as printed", "value": 12.3, "unit": "mg/dL",
"flag": null, "date": "2026-08-03 or null"}]}
Rules:
- One entry per lab result visible in the image. Use the test name as printed.
- "value" is the numeric result. If the result is written with a leading
  ">" or "<" (e.g. ">60"), put the number in "value" and note it in "note".
- "unit" is the unit as printed, or null if none is printed.
- "flag" is "H" if the result is marked high, "L" if marked low, else null.
- "date" is the collection date in YYYY-MM-DD if one is printed, else null.
- Skip header text, patient names, addresses, and reference ranges.
  Do not invent results that are not visible.
"""


class VisionError(RuntimeError):
    """Raised when the vision call fails or returns unusable output."""


def describe_image(image_png: bytes, base_url=DEFAULT_BASE_URL,
                   model=DEFAULT_MODEL, api_key="ollama", timeout=180):
    """Send one page image to the vision model; return a list of row dicts.

    Each row: {"name", "value", "unit", "flag", "date", "source": "vision",
    "confidence": "low"} — vision rows are always low-confidence, so the
    human review step is where they get checked and corrected.
    """
    b64 = base64.b64encode(image_png).decode("ascii")
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": PROMPT},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }],
        "response_format": {"type": "json_object"},
        "temperature": 0,
    }
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise VisionError(f"vision request to {url} failed: {exc}") from exc
    try:
        content = resp.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
    except (KeyError, IndexError, ValueError) as exc:
        raise VisionError(f"vision response was not usable JSON: {exc}") from exc
    rows = data.get("results", []) if isinstance(data, dict) else data
    out = []
    for row in rows:
        if not isinstance(row, dict) or "name" not in row:
            continue
        value = row.get("value")
        try:
            value = float(value) if value is not None else None
        except (TypeError, ValueError):
            value = None
        out.append({
            "name": str(row["name"]),
            "value": value,
            "unit": row.get("unit"),
            "flag": row.get("flag") if row.get("flag") in ("H", "L") else None,
            "date": row.get("date"),
            "comparator": ">" if isinstance(row.get("note"), str)
                         and row["note"].strip().startswith(">") else None,
            "source": "vision",
            "confidence": "low",
        })
    return out
