"""Configuration from environment variables (see config.example.env).

No real patient data or keys live in this file: the defaults are
clearly synthetic placeholders. Set the real values in a local .env
file (never committed) or in the process environment.
"""

import os

from .vision import DEFAULT_BASE_URL, DEFAULT_MODEL


def _env(name, default=None):
    value = os.environ.get(name, default)
    return value if value not in (None, "") else default


class Config:
    # Issuer URL embedded in every signed card (iss claim). Must match
    # where the JWKS is published, e.g. https://csd.bio.
    issuer = _env("HEALTHCARD_ISSUER", "https://example.org")

    # Path to the P-256 PEM issuer key. Never committed, never created
    # automatically; see `python -m healthcards.keygen`.
    key_path = os.path.expanduser(_env(
        "HEALTHCARD_KEY_PATH", "~/.config/healthcards/issuer-key.pem"))

    # Patient identity written into each card's FHIR Patient resource.
    # Defaults are synthetic placeholders — set the real values.
    patient_family = _env("HEALTHCARD_PATIENT_FAMILY", "Doe")
    patient_given = [g.strip() for g in
                     _env("HEALTHCARD_PATIENT_GIVEN", "Jane").split(",")]
    patient_birthdate = _env("HEALTHCARD_PATIENT_BIRTHDATE", "2000-01-01")

    # Vision backend (OpenAI-compatible). Ollama default; set to a cloud
    # provider for BYOK. Only text-poor pages are ever sent here.
    vision_base_url = _env("VISION_BASE_URL", DEFAULT_BASE_URL)
    vision_model = _env("VISION_MODEL", DEFAULT_MODEL)
    vision_api_key = _env("VISION_API_KEY", "ollama")
    vision_enabled = _env("VISION_ENABLED", "1") == "1"

    # Where uploads and signed cards live while a session is active.
    # Temp dirs under this root are deleted by /delete and by the
    # 24-hour cleanup on startup.
    work_root = _env("HEALTHCARD_WORK_ROOT", "/tmp/healthcards")

    # Flask secret key for session cookies. Set a random one in .env.
    secret_key = _env("HEALTHCARD_SECRET_KEY", "dev-only-change-me")


def patient_dict(cfg=Config):
    return {
        "family": cfg.patient_family,
        "given": cfg.patient_given,
        "birthDate": cfg.patient_birthdate,
    }
