"""Parse MyChart "Result Trends" text into candidate lab rows.

MyChart trend exports print one row per test with one value column per
collection date, roughly:

    WBC  4.8  6.9  5.0  10*3/uL  4.0 - 10.5

The parser finds the collection dates in the header, then matches each
row against the LOINC table and maps the values to dates positionally.
Anything it cannot match is reported as an unparsed line so the human
can add it by hand at review time — the parser is a convenience, the
review step is the source of truth.

Candidate row shape:
    {"name", "loinc", "display", "unit", "value", "low", "high",
     "flag", "comparator", "date", "source": "text",
     "confidence": "high" | "medium" | "low"}
"""

import re

from .loinc import lookup, all_names

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

_DATE_PATTERNS = [
    # Dec 26, 2023 / December 26, 2023
    re.compile(r"\b([A-Za-z]{3,9})\s+(\d{1,2}),\s+(\d{4})\b"),
    # 12/26/2023 or 12-26-2023
    re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b"),
    # 2023-12-26
    re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"),
]

_NUM = re.compile(r"[<>]?\d+(?:\.\d+)?")


def find_dates(text: str):
    """Find collection dates in the text, returned sorted, de-duplicated."""
    dates = set()
    for pat in _DATE_PATTERNS:
        for m in pat.finditer(text):
            groups = m.groups()
            try:
                if pat is _DATE_PATTERNS[0]:
                    mon = _MONTHS[groups[0][:3].lower()]
                    dates.add(f"{int(groups[2]):04d}-{mon:02d}-{int(groups[1]):02d}")
                elif pat is _DATE_PATTERNS[1]:
                    dates.add(f"{int(groups[2]):04d}-{int(groups[0]):02d}-{int(groups[1]):02d}")
                else:
                    dates.add(f"{int(groups[0]):04d}-{int(groups[1]):02d}-{int(groups[2]):02d}")
            except (KeyError, ValueError):
                continue
    return sorted(dates)


def _flag_from_text(fragment: str):
    """Detect a High/Low flag marker in a row fragment."""
    if re.search(r"\bH\b|\bHigh\b", fragment):
        return "H"
    if re.search(r"\bL\b|\bLow\b", fragment):
        return "L"
    return None


def _numbers_before_unit(line: str, unit: str):
    """Numbers appearing in the line before the unit token."""
    idx = line.lower().find(unit.lower())
    segment = line[:idx] if idx > 0 else line
    return _NUM.findall(segment)


def parse_text(text: str, dates=None):
    """Parse extracted PDF text into (candidates, unparsed_lines).

    ``dates`` may be supplied (e.g. from the upload form); otherwise
    dates are detected from the text itself.
    """
    dates = dates or find_dates(text)
    candidates = []
    unparsed = []
    names = sorted(all_names(), key=len, reverse=True)  # longest first
    matched_lines = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        matched = None
        for name in names:
            # Whole-word match: short aliases like "Na"/"K" must not
            # fire inside other words ("Analyte" is not sodium).
            if re.search(r"\b" + re.escape(name) + r"\b", line,
                         re.IGNORECASE):
                matched = name
                break
        if matched is None:
            continue
        matched_lines.add(line)
        entry = lookup(matched)
        unit = entry["unit"]
        # Strip the test name; the remainder holds values, unit, range.
        rest = re.sub(re.escape(matched), "", line, count=1,
                      flags=re.IGNORECASE).strip()
        tokens = _numbers_before_unit(rest, unit)
        values = []
        for tok in tokens:
            comparator = ">" if tok.startswith(">") else "<" if tok.startswith("<") else None
            try:
                values.append((float(tok.lstrip("<>")), comparator))
            except ValueError:
                continue
        if not values:
            unparsed.append(line)
            continue
        # Map values to dates positionally; fall back to the single date.
        if len(dates) >= len(values):
            pairs = list(zip(dates, values))
            confidence = "high" if len(dates) == len(values) else "medium"
        elif len(dates) == 1:
            pairs = [(dates[0], values[0])]
            confidence = "medium"
        else:
            pairs = [(None, values[0])]
            confidence = "low"
        for date, (value, comparator) in pairs:
            candidates.append({
                "name": entry["name"],
                "loinc": entry["code"],
                "display": entry["display"],
                "unit": unit,
                "value": value,
                "low": entry["low"],
                "high": entry["high"],
                "flag": _flag_from_text(rest),
                "comparator": comparator,
                "date": date,
                "source": "text",
                "confidence": confidence,
            })
    # Lines that look like lab rows (contain a number and a unit-like
    # token) but matched no known test name are surfaced for manual entry.
    known_units = {"mg/dL", "g/dL", "mmol/L", "U/L", "ng/dL", "pg/mL",
                   "nmol/L", "uIU/mL", "%", "fL", "10*3/uL", "10*6/uL"}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line in matched_lines:
            continue
        if _NUM.search(line) and any(u in line for u in known_units):
            unparsed.append(line)
    return candidates, sorted(set(unparsed))
