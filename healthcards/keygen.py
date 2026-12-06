"""Issuer key generation (explicit, offline, one-time).

Usage:
    python -m healthcards.keygen --out ~/.config/healthcards/issuer-key.pem

Prints the key id (kid) and the public JWKS to publish at
https://<issuer>/.well-known/jwks.json. The private key is written
with mode 0600 and is never printed. Never commit the key file.
"""

import argparse
import json
import os

from .signing import generate_key, key_id, public_jwk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True,
                        help="Path to write the new P-256 PEM key to")
    parser.add_argument("--issuer", default="https://example.org",
                        help="Issuer URL the JWKS will be served under")
    args = parser.parse_args()
    key = generate_key(os.path.expanduser(args.out))
    kid = key_id(key.public_key())
    jwks = {"keys": [public_jwk(key.public_key(), kid)]}
    print(f"Key written to {args.out} (0600).")
    print(f"kid: {kid}")
    print(f"Publish this JWKS at {args.issuer}/.well-known/jwks.json:")
    print(json.dumps(jwks, indent=2))


if __name__ == "__main__":
    main()
