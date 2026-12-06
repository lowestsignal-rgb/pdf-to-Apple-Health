# Lab Health Cards

Turn MyChart lab PDFs into SMART Health Card (`.smart-health-card`)
files for import into Apple Health — the way Piedmont Healthcare GA
results get charted when the provider doesn't connect to Apple Health.

## How it works

1. **Upload** a MyChart lab PDF.
2. **Extract.** Embedded text is read first — most MyChart PDFs have
   it, so usually no model is involved at all. Pages with almost no
   text (scans/photos) are rendered to images and read by a vision
   model, and only those pages ever leave the machine.
3. **Review.** Every extracted value is shown in an editable table.
   Correct anything, uncheck anything wrong, add anything missed.
   **Nothing is signed until you submit this page.**
4. **Sign.** One card per collection date is built as a FHIR R4
   Bundle, DEFLATE-compressed, signed ES256 with your issuer key,
   and verified by the server before download.

## Vision: one code path, two backends

The vision client speaks the OpenAI-compatible chat-completions API,
so a cloud key (BYOK) and a local Ollama model work identically:

| Backend | `VISION_BASE_URL` | `VISION_MODEL` |
| --- | --- | --- |
| Local (default) | `http://localhost:11434/v1` | `qwen2.5vl:3b` |
| Cloud (BYOK) | your provider's base URL | your provider's vision model |

Local default is Qwen2.5-VL-3B via Ollama (~2.6 GB VRAM at Q4):
`ollama pull qwen2.5vl:3b`. Set `VISION_ENABLED=0` to disable vision
entirely; scanned pages are then transcribed by hand on the review
page, with the page image shown alongside.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config.example.env .env   # fill in your own values, never commit it
set -a; source .env; set +a
```

### Issuer key

The app loads the signing key from `HEALTHCARD_KEY_PATH` and refuses
to sign without it. The key is never created by the app and never
committed. To make a new one:

```bash
python -m healthcards.keygen --out ~/.config/healthcards/issuer-key.pem
```

That prints the key id (`kid`) and the public JWKS. Publish the JWKS
at `https://<your issuer>/.well-known/jwks.json` so verifiers show the
green "Verified" badge (cards still import without it, just unverified).

To reuse an existing issuer key (e.g. one already used for earlier
cards, so new cards group under the same provider in Apple Health),
point `HEALTHCARD_KEY_PATH` at that key file instead.

### Patient identity

Set `HEALTHCARD_PATIENT_FAMILY`, `HEALTHCARD_PATIENT_GIVEN`,
`HEALTHCARD_PATIENT_BIRTHDATE` in `.env`. The defaults are synthetic
placeholders (`Doe / Jane / 2000-01-01`) — set the real values.

## Run

```bash
python app.py        # http://127.0.0.1:5000, localhost only
```

CLI only, no web UI:

```bash
# Extract candidates from a PDF (add --vision for scanned pages)
python -m healthcards.cli extract labs.pdf [--vision]

# Sign a reviewed JSON file (the format the web app writes) into cards
python -m healthcards.cli sign reviewed.json --key issuer-key.pem --out out/
```

## Layout

- `healthcards/loinc.py` — LOINC table (CBC, lipid, testosterone,
  TSH, metabolic panel) with reference ranges and name aliases.
- `healthcards/extract.py` — PDF text extraction (PyMuPDF); flags
  text-poor pages for vision and renders them to PNG.
- `healthcards/parse.py` — MyChart "Result Trends" text parser.
- `healthcards/vision.py` — OpenAI-compatible vision client.
- `healthcards/fhir.py` — FHIR R4 Bundle building (lab profile).
- `healthcards/signing.py` — ES256 signing / verification, key loading.
- `healthcards/keygen.py` — one-time issuer-key generation.
- `healthcards/cli.py` — `extract` / `sign` subcommands.
- `app.py` + `templates/` — upload → review → sign → download.
- `tests/` — pytest suite, synthetic data only (`pytest`).

## Privacy notes

- Uploaded PDFs and signed cards live only in a per-upload temp
  directory (`HEALTHCARD_WORK_ROOT`, default `/tmp/healthcards`) and
  are deleted from the Done page or by the 24-hour startup cleanup.
  Run this on localhost; do not expose it to a network.
- The repo contains no private key, no real lab PDF, and no real lab
  values. Tests use synthetic data only.

## TODO

- [ ] Smarter MyChart parsing: column-aware layout (use word positions
  instead of line regexes) for multi-panel PDFs.
- [ ] More panels in the LOINC table (vitamin D, B12, ferritin, A1c,
  free T3/T4, LH, prolactin, fasting insulin/glucose).
- [ ] Per-test range overrides: MyChart ranges differ by lab/assay;
  let the review page remember the range printed on the report.
- [ ] Duplicate detection: warn when a card for the same panel+date
  was already signed (avoids double entries in Apple Health).
- [ ] Vision confidence per row + "uncertain rows first" review sort.
- [ ] Optional OCR fallback (Tesseract) for pages where both embedded
  text and vision fail.
- [ ] Dockerfile / single-binary packaging for the tower.
- [ ] Apple Health import check: verify a card produced here imports
  cleanly (round-trip test against the existing 13 cards' pipeline).
