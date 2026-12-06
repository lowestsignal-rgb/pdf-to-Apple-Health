"""Tests for the MyChart text parser (synthetic text only)."""

from healthcards.parse import find_dates, parse_text
from tests.conftest import MYCHART_TEXT


def test_find_dates_multiple_formats():
    assert find_dates("Collected: Dec 26, 2023   Dec 30, 2024") == [
        "2023-12-26", "2024-12-30"]
    assert find_dates("12/26/2023 and 2024-12-30") == [
        "2023-12-26", "2024-12-30"]


def test_multi_date_row_maps_positionally():
    candidates, unparsed = parse_text(MYCHART_TEXT)
    by_name_date = {(c["name"], c["date"]): c for c in candidates}
    assert by_name_date[("WBC", "2023-12-26")]["value"] == 4.8
    assert by_name_date[("WBC", "2024-12-30")]["value"] == 6.9
    assert by_name_date[("Hemoglobin", "2023-12-26")]["value"] == 13.2
    assert by_name_date[("Hemoglobin", "2024-12-30")]["flag"] == "L"
    assert by_name_date[("Platelets", "2024-12-30")]["value"] == 257
    assert by_name_date[("WBC", "2023-12-26")]["loinc"] == "6690-2"
    assert by_name_date[("WBC", "2023-12-26")]["confidence"] == "high"


def test_single_date_row():
    text = "Collected: Aug 3, 2026\nGlucose 94 mg/dL 70 - 100\n"
    candidates, _ = parse_text(text)
    assert len(candidates) == 1
    assert candidates[0]["name"] == "Glucose"
    assert candidates[0]["value"] == 94
    assert candidates[0]["date"] == "2026-08-03"


def test_unparsed_lines_reported():
    text = "Collected: Aug 3, 2026\nSome Unknown Analyte 12.3 mg/dL 1 - 9\n"
    candidates, unparsed = parse_text(text)
    assert candidates == []
    assert any("Some Unknown Analyte" in line for line in unparsed)
