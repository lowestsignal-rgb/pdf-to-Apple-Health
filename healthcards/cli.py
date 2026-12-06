"""Command-line interface: extract candidates, sign reviewed rows.

Usage:
    # Extract candidates from a PDF (text first, vision for scanned pages)
    python -m healthcards.cli extract labs.pdf [--vision] [--dates 2026-08-03]

    # Sign a reviewed JSON file (same format the web app writes) into cards
    python -m healthcards.cli sign reviewed.json --key issuer-key.pem --out out/

reviewed.json format:
    {"patient": {"family": ..., "given": [...], "birthDate": ...},
     "issuer": "https://example.org",
     "rows": [{"name": ..., "loinc": ..., "display": ..., "unit": ...,
               "value": ..., "low": ..., "high": ..., "flag": ...,
               "comparator": ..., "date": "YYYY-MM-DD"}, ...]}
One .smart-health-card file is written per collection date.
"""

import argparse
import json
import os
import sys

from . import __version__
from .config import Config
from .extract import extract_pages
from .fhir import build_bundle, group_by_date
from .parse import parse_text
from .signing import KeyNotFoundError, key_id, load_key, sign_card, verify_card
from .vision import VisionError, describe_image


def cmd_extract(args):
    with open(args.pdf, "rb") as f:
        pdf_bytes = f.read()
    pages = extract_pages(pdf_bytes)
    candidates = []
    unparsed = []
    vision_pages = []
    for page in pages:
        if page["needs_vision"]:
            vision_pages.append(page["page"])
            if args.vision:
                try:
                    rows = describe_image(
                        page["image_png"],
                        base_url=Config.vision_base_url,
                        model=Config.vision_model,
                        api_key=Config.vision_api_key)
                except VisionError as exc:
                    print(f"page {page['page']}: vision failed: {exc}",
                          file=sys.stderr)
                    continue
                for row in rows:
                    row.setdefault("loinc", None)
                    row.setdefault("display", row["name"])
                    row.setdefault("low", None)
                    row.setdefault("high", None)
                    candidates.append(row)
            continue
        rows, lines = parse_text(page["text"],
                                 dates=args.dates or None)
        candidates.extend(rows)
        unparsed.extend(lines)
    result = {"candidates": candidates, "unparsed_lines": sorted(set(unparsed)),
              "vision_pages": vision_pages,
              "vision_used": bool(args.vision and vision_pages)}
    print(json.dumps(result, indent=2))


def cmd_sign(args):
    with open(args.reviewed) as f:
        reviewed = json.load(f)
    patient = reviewed["patient"]
    issuer = reviewed.get("issuer", Config.issuer)
    try:
        key = load_key(os.path.expanduser(args.key))
    except KeyNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    kid = key_id(key.public_key())
    os.makedirs(args.out, exist_ok=True)
    for date, rows in group_by_date(reviewed["rows"]).items():
        bundle = build_bundle(patient, date, rows)
        jws = sign_card(key, kid, issuer, bundle)
        # Self-check before writing: signature must verify.
        verify_card(key.public_key(), jws)
        name = f"labs-{date}.smart-health-card"
        path = os.path.join(args.out, name)
        with open(path, "w") as f:
            json.dump({"verifiableCredential": [jws]}, f)
        n_obs = len(bundle["entry"]) - 1
        print(f"{path}: {n_obs} observations, signature verified")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     prog="healthcards")
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    p_extract = sub.add_parser("extract", help="extract candidates from a PDF")
    p_extract.add_argument("pdf")
    p_extract.add_argument("--vision", action="store_true",
                           help="use the vision model for text-poor pages")
    p_extract.add_argument("--dates", nargs="*", metavar="YYYY-MM-DD",
                           help="collection dates, if not in the PDF text")
    p_extract.set_defaults(func=cmd_extract)
    p_sign = sub.add_parser("sign", help="sign reviewed rows into cards")
    p_sign.add_argument("reviewed")
    p_sign.add_argument("--key", default=Config.key_path)
    p_sign.add_argument("--out", required=True)
    p_sign.set_defaults(func=cmd_sign)
    args = parser.parse_args(argv)
    result = args.func(args)
    return result if isinstance(result, int) else 0


if __name__ == "__main__":
    sys.exit(main())
