"""SMART Health Card signing (ES256 / P-256), adapted from the one-off
build scripts.

The issuer key is NEVER committed to the repo and NEVER created by the
web app. It is loaded from the path in HEALTHCARD_KEY_PATH (see config)
or passed explicitly. ``keygen`` is the separate, explicit way to make
one. The public JWK (kid = JWK SHA-256 thumbprint) is what gets
published at /.well-known/jwks.json so verifiers show the green badge.

Payload: FHIR Bundle, DEFLATE-compressed, signed ES256, wrapped as
{"verifiableCredential": ["<JWS compact serialization>"]}.
"""

import base64
import hashlib
import json
import os
import time
import zlib

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import (
    decode_dss_signature,
    encode_dss_signature,
)


class KeyNotFoundError(FileNotFoundError):
    """Raised when no issuer key exists at the configured path."""


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def load_key(path):
    """Load a PEM P-256 private key. Raises KeyNotFoundError if absent."""
    if not path or not os.path.exists(path):
        raise KeyNotFoundError(
            f"No issuer key at {path!r}. Generate one with "
            "`python -m healthcards.keygen --out <path>` and set "
            "HEALTHCARD_KEY_PATH to it. The key must never be committed."
        )
    with open(path, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def key_id(public_key) -> str:
    """JWK SHA-256 thumbprint (RFC 7638) of a P-256 public key."""
    numbers = public_key.public_numbers()
    x = b64url(numbers.x.to_bytes(32, "big"))
    y = b64url(numbers.y.to_bytes(32, "big"))
    canonical = json.dumps({"crv": "P-256", "kty": "EC", "x": x, "y": y},
                           separators=(",", ":"), sort_keys=True)
    return b64url(hashlib.sha256(canonical.encode("ascii")).digest())


def public_jwk(public_key, kid: str) -> dict:
    numbers = public_key.public_numbers()
    return {
        "kty": "EC", "crv": "P-256",
        "x": b64url(numbers.x.to_bytes(32, "big")),
        "y": b64url(numbers.y.to_bytes(32, "big")),
        "kid": kid, "use": "sig", "alg": "ES256",
    }


def sign_card(key, kid: str, issuer: str, bundle: dict) -> str:
    """Sign a FHIR bundle, returning a JWS compact serialization."""
    payload = {
        "iss": issuer,
        "nbf": int(time.time()),
        "vc": {
            "type": [
                "https://smarthealth.cards#health-card",
                "https://smarthealth.cards#laboratory",
            ],
            "credentialSubject": {
                "fhirVersion": "4.0.1",
                "fhirBundle": bundle,
            },
        },
    }
    payload_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    compressor = zlib.compressobj(6, zlib.DEFLATED, -15)  # raw DEFLATE
    deflated = compressor.compress(payload_json) + compressor.flush()
    header = {"alg": "ES256", "kid": kid, "zip": "DEF", "typ": "JWT"}
    header_b64 = b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = b64url(deflated)
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    der_sig = key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_sig)
    raw_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return f"{header_b64}.{payload_b64}.{b64url(raw_sig)}"


def verify_card(public_key, jws: str) -> dict:
    """Verify a JWS and return its decoded payload. Raises on bad signature."""
    header_b64, payload_b64, sig_b64 = jws.split(".")
    header = json.loads(base64.urlsafe_b64decode(header_b64 + "=="))
    assert header["alg"] == "ES256" and header["zip"] == "DEF", header
    sig = base64.urlsafe_b64decode(sig_b64 + "==")
    r = int.from_bytes(sig[:32], "big")
    s = int.from_bytes(sig[32:], "big")
    public_key.verify(encode_dss_signature(r, s),
                      f"{header_b64}.{payload_b64}".encode("ascii"),
                      ec.ECDSA(hashes.SHA256()))
    raw = base64.urlsafe_b64decode(payload_b64 + "==")
    return json.loads(zlib.decompress(raw, -15))


def generate_key(path):
    """Generate a new P-256 key at path (mode 0600). Refuses to overwrite."""
    if os.path.exists(path):
        raise FileExistsError(f"Key already exists at {path!r}; refusing to overwrite.")
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(pem)
    os.chmod(path, 0o600)
    return key
