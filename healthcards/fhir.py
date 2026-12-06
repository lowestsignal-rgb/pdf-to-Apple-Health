"""FHIR R4 Bundle building for the SMART Health Cards laboratory profile.

One Bundle per collection date: one Patient + one Observation per lab
component. Follows SMART Health Cards 1.4.0 laboratory profile.

A component is a dict with keys:
    name, loinc, display, unit, value, date (YYYY-MM-DD),
    low (or None), high (or None), flag ('H'/'L' or None),
    comparator (optional, e.g. '>' for a ">60" eGFR).

Components with no LOINC code get a text-only code entry so the human
reviewer can fill the code in before signing; a component with no value
is dropped (it must not be signed).
"""

LAB_CATEGORY = {
    "system": "http://terminology.hl7.org/CodeSystem/observation-category",
    "code": "laboratory",
    "display": "Laboratory",
}

INTERPRETATION = {
    "H": ("High", "H"),
    "L": ("Low", "L"),
}


def build_bundle(patient, date, components):
    """Build a FHIR R4 collection Bundle for one collection date.

    patient: {"family": str, "given": [str, ...], "birthDate": "YYYY-MM-DD"}
    """
    entries = [{
        "fullUrl": "resource:0",
        "resource": {
            "resourceType": "Patient",
            "name": [{"family": patient["family"], "given": patient["given"]}],
            "birthDate": patient["birthDate"],
        },
    }]
    kept = [c for c in components if c.get("value") is not None]
    for i, c in enumerate(kept):
        obs = {
            "resourceType": "Observation",
            "status": "final",
            "category": [{"coding": [LAB_CATEGORY]}],
            "code": {
                "coding": ([{"system": "http://loinc.org",
                             "code": c["loinc"],
                             "display": c.get("display", c["name"])}]
                           if c.get("loinc") else []),
                "text": c["name"],
            },
            "subject": {"reference": "resource:0"},
            "effectiveDateTime": date,
            "valueQuantity": {
                "value": c["value"],
                "unit": c["unit"],
                "system": "http://unitsofmeasure.org",
                "code": c["unit"],
            },
        }
        if c.get("comparator"):
            obs["valueQuantity"]["comparator"] = c["comparator"]
        if c.get("low") is not None or c.get("high") is not None:
            rr = {}
            if c.get("low") is not None:
                rr["low"] = {"value": c["low"], "unit": c["unit"],
                             "system": "http://unitsofmeasure.org",
                             "code": c["unit"]}
            if c.get("high") is not None:
                rr["high"] = {"value": c["high"], "unit": c["unit"],
                              "system": "http://unitsofmeasure.org",
                              "code": c["unit"]}
            obs["referenceRange"] = [rr]
        flag = c.get("flag")
        if flag in INTERPRETATION:
            display, code = INTERPRETATION[flag]
            obs["interpretation"] = [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": code,
                "display": display,
            }]}]
        entries.append({"fullUrl": f"resource:{i + 1}", "resource": obs})
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}


def group_by_date(components):
    """Group reviewed components by collection date -> {date: [components]}."""
    grouped = {}
    for c in components:
        grouped.setdefault(c["date"], []).append(c)
    return dict(sorted(grouped.items()))
