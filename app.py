"""Web app: upload a MyChart PDF, review the values, sign health cards.

Flow:
    GET  /              upload form
    POST /upload        extract (text first, vision for scanned pages) ->
                        candidates saved, redirect to review
    GET  /review/<id>   editable table of extracted values (HUMAN REVIEW)
    POST /review/<id>   corrected rows -> one signed card per date
    GET  /done/<id>     download links for the .smart-health-card files
    POST /delete/<id>   remove the upload and its cards from the server

Nothing is signed until the review form is submitted. Uploads and cards
live only in a per-upload temp directory; run this on localhost only.
"""

import base64
import json
import os
import shutil
import tempfile
import time
import uuid

from flask import (Flask, abort, flash, redirect, render_template,
                   request, send_file, url_for)

from healthcards.config import Config, patient_dict
from healthcards.extract import extract_pages
from healthcards.fhir import build_bundle, group_by_date
from healthcards.loinc import TESTS, lookup
from healthcards.parse import find_dates, parse_text
from healthcards.signing import (KeyNotFoundError, key_id, load_key,
                                 sign_card, verify_card)
from healthcards.vision import VisionError, describe_image

app = Flask(__name__)
app.config["SECRET_KEY"] = Config.secret_key
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB PDFs max

WORK_ROOT = Config.work_root


def _work_dir(upload_id):
    path = os.path.join(WORK_ROOT, upload_id)
    if not os.path.isdir(path) or upload_id in (".", ".."):
        abort(404)
    return path


def _cleanup_old():
    """Delete work dirs older than 24h. Runs once at startup."""
    if not os.path.isdir(WORK_ROOT):
        return
    cutoff = time.time() - 24 * 3600
    for name in os.listdir(WORK_ROOT):
        path = os.path.join(WORK_ROOT, name)
        try:
            if os.path.isdir(path) and os.path.getmtime(path) < cutoff:
                shutil.rmtree(path)
        except OSError:
            pass


_cleanup_old()
os.makedirs(WORK_ROOT, exist_ok=True)


@app.route("/")
def index():
    return render_template("upload.html",
                           vision_enabled=Config.vision_enabled,
                           vision_model=Config.vision_model)


@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("pdf")
    if file is None or not file.filename.lower().endswith(".pdf"):
        flash("Please choose a PDF file.")
        return redirect(url_for("index"))
    pdf_bytes = file.read()
    upload_id = uuid.uuid4().hex[:12]
    work_dir = os.path.join(WORK_ROOT, upload_id)
    os.makedirs(work_dir)
    with open(os.path.join(work_dir, "upload.pdf"), "wb") as f:
        f.write(pdf_bytes)

    candidates, unparsed, vision_notes = [], [], []
    try:
        pages = extract_pages(pdf_bytes)
    except Exception as exc:  # corrupt / unreadable PDF
        flash(f"Could not read that PDF: {exc}")
        shutil.rmtree(work_dir, ignore_errors=True)
        return redirect(url_for("index"))

    all_text = "\n".join(p["text"] for p in pages)
    dates = find_dates(all_text)
    for page in pages:
        if page["needs_vision"]:
            img_path = os.path.join(work_dir, f"page-{page['page']}.png")
            with open(img_path, "wb") as f:
                f.write(page["image_png"])
            if Config.vision_enabled:
                try:
                    rows = describe_image(
                        page["image_png"],
                        base_url=Config.vision_base_url,
                        model=Config.vision_model,
                        api_key=Config.vision_api_key)
                    for row in rows:
                        entry = lookup(row["name"]) if row.get("name") else None
                        row["loinc"] = entry["code"] if entry else None
                        row["display"] = entry["display"] if entry else row["name"]
                        row["low"] = entry["low"] if entry else None
                        row["high"] = entry["high"] if entry else None
                        if not row.get("date") and len(dates) == 1:
                            row["date"] = dates[0]
                    candidates.extend(rows)
                    vision_notes.append(
                        f"Page {page['page']}: vision read {len(rows)} values "
                        f"({Config.vision_model}) — check them below.")
                except VisionError as exc:
                    vision_notes.append(
                        f"Page {page['page']}: vision failed ({exc}) — "
                        "transcribe it by hand below.")
            else:
                vision_notes.append(
                    f"Page {page['page']}: scanned/photo page, vision is "
                    "disabled — transcribe it by hand below.")
            continue
        rows, lines = parse_text(page["text"], dates=dates or None)
        candidates.extend(rows)
        unparsed.extend(lines)

    with open(os.path.join(work_dir, "candidates.json"), "w") as f:
        json.dump({"candidates": candidates,
                   "unparsed_lines": sorted(set(unparsed)),
                   "dates": dates,
                   "vision_notes": vision_notes,
                   "filename": file.filename}, f, indent=2)
    return redirect(url_for("review", upload_id=upload_id))


@app.route("/review/<upload_id>")
def review(upload_id):
    work_dir = _work_dir(upload_id)
    with open(os.path.join(work_dir, "candidates.json")) as f:
        data = json.load(f)
    page_images = sorted(
        name for name in os.listdir(work_dir)
        if name.startswith("page-") and name.endswith(".png"))
    return render_template(
        "review.html", upload_id=upload_id, data=data,
        page_images=page_images, loinc_names=sorted(TESTS),
        patient=patient_dict())


@app.route("/vision-image/<upload_id>/<name>")
def vision_image(upload_id, name):
    work_dir = _work_dir(upload_id)
    if not (name.startswith("page-") and name.endswith(".png")):
        abort(404)
    return send_file(os.path.join(work_dir, name), mimetype="image/png")


@app.route("/review/<upload_id>", methods=["POST"])
def sign_reviewed(upload_id):
    work_dir = _work_dir(upload_id)
    form = request.form
    rows = []
    i = 0
    while f"include[{i}]" in form or f"name[{i}]" in form:
        if form.get(f"include[{i}]") == "on":
            value = form.get(f"value[{i}]", "").strip()
            try:
                value_num = float(value) if value else None
            except ValueError:
                value_num = None
            low = form.get(f"low[{i}]", "").strip()
            high = form.get(f"high[{i}]", "").strip()
            rows.append({
                "name": form.get(f"name[{i}]", "").strip(),
                "loinc": form.get(f"loinc[{i}]", "").strip() or None,
                "display": form.get(f"display[{i}]", "").strip()
                           or form.get(f"name[{i}]", "").strip(),
                "unit": form.get(f"unit[{i}]", "").strip(),
                "value": value_num,
                "low": float(low) if low else None,
                "high": float(high) if high else None,
                "flag": form.get(f"flag[{i}]") or None,
                "comparator": form.get(f"comparator[{i}]") or None,
                "date": form.get(f"date[{i}]", "").strip(),
            })
        i += 1
    rows = [r for r in rows if r["name"] and r["value"] is not None
            and r["date"]]
    if not rows:
        flash("No usable rows — check at least one value and date.")
        return redirect(url_for("review", upload_id=upload_id))

    try:
        key = load_key(Config.key_path)
    except KeyNotFoundError as exc:
        flash(str(exc))
        return redirect(url_for("review", upload_id=upload_id))
    kid = key_id(key.public_key())
    patient = patient_dict()
    cards_dir = os.path.join(work_dir, "cards")
    os.makedirs(cards_dir, exist_ok=True)
    made = []
    for date, date_rows in group_by_date(rows).items():
        bundle = build_bundle(patient, date, date_rows)
        jws = sign_card(key, kid, Config.issuer, bundle)
        verify_card(key.public_key(), jws)  # self-check before offering it
        name = f"labs-{date}.smart-health-card"
        with open(os.path.join(cards_dir, name), "w") as f:
            json.dump({"verifiableCredential": [jws]}, f)
        made.append({"name": name, "date": date,
                     "observations": len(bundle["entry"]) - 1})
    with open(os.path.join(work_dir, "cards.json"), "w") as f:
        json.dump({"cards": made, "kid": kid, "issuer": Config.issuer}, f)
    return redirect(url_for("done", upload_id=upload_id))


@app.route("/done/<upload_id>")
def done(upload_id):
    work_dir = _work_dir(upload_id)
    with open(os.path.join(work_dir, "cards.json")) as f:
        data = json.load(f)
    return render_template("done.html", upload_id=upload_id, data=data)


@app.route("/download/<upload_id>/<name>")
def download(upload_id, name):
    work_dir = _work_dir(upload_id)
    if not (name.endswith(".smart-health-card") and "/" not in name):
        abort(404)
    return send_file(os.path.join(work_dir, "cards", name),
                     mimetype="application/json", as_attachment=True,
                     download_name=name)


@app.route("/delete/<upload_id>", methods=["POST"])
def delete(upload_id):
    work_dir = _work_dir(upload_id)
    shutil.rmtree(work_dir, ignore_errors=True)
    flash("Upload and cards deleted from the server.")
    return redirect(url_for("index"))


if __name__ == "__main__":
    # Localhost only: this app handles health data and a signing key.
    app.run(host="127.0.0.1", port=5000, debug=False)
