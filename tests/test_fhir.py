"""Tests for FHIR bundle building (synthetic data only)."""

from healthcards.fhir import build_bundle, group_by_date
from tests.conftest import PATIENT, sample_components


def test_bundle_has_patient_and_observations():
    bundle = build_bundle(PATIENT, "2026-08-03", sample_components())
    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "collection"
    patient = bundle["entry"][0]["resource"]
    assert patient["resourceType"] == "Patient"
    assert patient["birthDate"] == "2000-01-01"
    obs = [e["resource"] for e in bundle["entry"][1:]]
    assert len(obs) == 3
    assert all(o["resourceType"] == "Observation" for o in obs)
    assert all(o["status"] == "final" for o in obs)
    assert obs[0]["code"]["coding"][0]["code"] == "6690-2"
    assert obs[0]["valueQuantity"]["value"] == 5.0
    assert obs[0]["effectiveDateTime"] == "2026-08-03"


def test_low_flag_and_comparator():
    bundle = build_bundle(PATIENT, "2026-08-03", sample_components())
    hgb = bundle["entry"][2]["resource"]
    assert hgb["interpretation"][0]["coding"][0]["code"] == "L"
    egfr = bundle["entry"][3]["resource"]
    assert egfr["valueQuantity"]["comparator"] == ">"
    assert egfr["valueQuantity"]["value"] == 60
    # eGFR has a low bound only: no "high" key in the range.
    assert "high" not in egfr["referenceRange"][0]


def test_component_without_value_is_dropped():
    rows = sample_components()
    rows.append({"name": "Glucose", "loinc": "2345-7", "display": "Glucose",
                 "unit": "mg/dL", "value": None, "low": 70, "high": 100,
                 "flag": None, "date": "2026-08-03"})
    bundle = build_bundle(PATIENT, "2026-08-03", rows)
    assert len(bundle["entry"]) == 4  # patient + 3 observations


def test_missing_loinc_keeps_text_only_code():
    rows = [{"name": "Mystery Test", "loinc": None, "display": "Mystery Test",
             "unit": "mg/dL", "value": 1.0, "low": None, "high": None,
             "flag": None, "date": "2026-08-03"}]
    bundle = build_bundle(PATIENT, "2026-08-03", rows)
    obs = bundle["entry"][1]["resource"]
    assert obs["code"]["coding"] == []
    assert obs["code"]["text"] == "Mystery Test"


def test_group_by_date_sorts():
    rows = sample_components("2026-08-03") + sample_components("2023-12-26")
    grouped = group_by_date(rows)
    assert list(grouped) == ["2023-12-26", "2026-08-03"]
    assert len(grouped["2023-12-26"]) == 3
