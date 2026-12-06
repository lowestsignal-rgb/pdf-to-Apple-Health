"""Shared synthetic fixtures. All values here are made up for tests —
never real lab results.
"""

import pytest

# Synthetic patient: clearly fake identity, used only in tests.
PATIENT = {"family": "Doe", "given": ["Jane"], "birthDate": "2000-01-01"}

ISSUER = "https://example.org"


def sample_components(date="2026-08-03"):
    return [
        {"name": "WBC", "loinc": "6690-2",
         "display": "Leukocytes [#/volume] in Blood by Automated count",
         "unit": "10*3/uL", "value": 5.0, "low": 4.0, "high": 10.5,
         "flag": None, "date": date},
        {"name": "Hemoglobin", "loinc": "718-7",
         "display": "Hemoglobin [Mass/volume] in Blood",
         "unit": "g/dL", "value": 13.2, "low": 13.8, "high": 17.2,
         "flag": "L", "date": date},
        {"name": "eGFR", "loinc": "33914-3",
         "display": "Glomerular filtration rate [Volume Rate/Area] in Serum or Plasma by Creatinine-based formula (MDRD)/1.73 sq M",
         "unit": "mL/min/1.73.m2", "value": 60, "low": 60, "high": None,
         "flag": None, "comparator": ">", "date": date},
    ]


# Synthetic MyChart-style "Result Trends" text: 2 collection dates.
MYCHART_TEXT = """\
Result Trends - CBC W/ PLAT AUTOMATED DIFF
Collected: Dec 26, 2023   Dec 30, 2024
WBC 4.8 6.9 10*3/uL 4.0 - 10.5
Hemoglobin 13.2 13.6 g/dL 13.8 - 17.2 L
Platelets 221 257 10*3/uL 130 - 400
"""
