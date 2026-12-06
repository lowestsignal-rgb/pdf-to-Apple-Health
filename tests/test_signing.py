"""Tests for signing: ephemeral keys only, no real key material."""

from cryptography.hazmat.primitives.asymmetric import ec

from healthcards.fhir import build_bundle
from healthcards.signing import (key_id, public_jwk, sign_card,
                                verify_card)
from tests.conftest import ISSUER, PATIENT, sample_components


def test_sign_verify_roundtrip():
    key = ec.generate_private_key(ec.SECP256R1())
    kid = key_id(key.public_key())
    bundle = build_bundle(PATIENT, "2026-08-03", sample_components())
    jws = sign_card(key, kid, ISSUER, bundle)
    assert jws.count(".") == 2
    payload = verify_card(key.public_key(), jws)
    assert payload["iss"] == ISSUER
    assert payload["vc"]["credentialSubject"]["fhirBundle"] == bundle
    assert payload["vc"]["credentialSubject"]["fhirVersion"] == "4.0.1"


def test_kid_is_stable_and_matches_jwk():
    key = ec.generate_private_key(ec.SECP256R1())
    assert key_id(key.public_key()) == key_id(key.public_key())
    jwk = public_jwk(key.public_key(), key_id(key.public_key()))
    assert jwk["kty"] == "EC" and jwk["crv"] == "P-256"
    assert jwk["kid"] == key_id(key.public_key())


def test_verify_fails_with_wrong_key():
    key = ec.generate_private_key(ec.SECP256R1())
    other = ec.generate_private_key(ec.SECP256R1())
    bundle = build_bundle(PATIENT, "2026-08-03", sample_components())
    jws = sign_card(key, key_id(key.public_key()), ISSUER, bundle)
    try:
        verify_card(other.public_key(), jws)
    except Exception:
        return
    raise AssertionError("verification with the wrong key must fail")
