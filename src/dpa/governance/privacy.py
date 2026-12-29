"""Remove personal and patient details before a model, a log or a trace can see them.

This project needs no personal data at all, so the rule is simple: if someone types it, take it out.
The entity list follows the HIPAA Safe Harbor identifiers (45 CFR 164.514(b)(2)) that can appear in text.
Photos and biometrics cannot appear in a text box and are out of scope.

It is pattern matching, which means it is fast, free, explainable and incomplete. A name with no clue in
front of it ("Priya takes verapamil") gets through. governance/privacy_cases.yaml measures exactly how
incomplete, and the score is published. A company handling real patient data would add a trained
recogniser and a reviewed process. This filter alone does not make text HIPAA de-identified.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_DATE = (rf"(?:\d{{1,2}}[/.-]\d{{1,2}}[/.-]\d{{2,4}}|\d{{4}}-\d{{2}}-\d{{2}}|{_MONTH}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"
         rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH}\.?,?\s+\d{{4}})")
_ID = r"(?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{3,19}"
_IS = r"\s*(?:is|:|#|no\.?|number|num)*\s*[:#]?\s*"
_WORD = r"[A-Z][A-Za-z'’-]*[a-z]"  # Lopez, O'Neil, Ann-Marie, McKay
_NAME = rf"{_WORD}(?:\s+[A-Z]\.?(?=\s))?(?:\s+{_WORD}){{0,2}}"
_STATE = ("A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY]")
_I = re.IGNORECASE

# Order matters: earlier, more specific patterns win where two overlap.
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("URL", re.compile(r"\bhttps?://\S+|\bwww\.\S+", _I)),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("SSN", re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b")),
    ("SSN", re.compile(rf"\b(?:ssn|social security)(?:\s+(?:number|no\.?|#))?{_IS}(\d{{3}}[ -]?\d{{2}}[ -]?\d{{4}})\b", _I)),
    ("CARD", re.compile(r"\b(?:\d[ -]?){12,18}\d\b")),  # kept only if the check digit is right
    ("IP", re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")),
    ("RECORD_NUMBER", re.compile(rf"\b(?:mrn|medical record|patient id|chart|rx|prescription)(?:\s+(?:number|no\.?|#))?{_IS}({_ID})\b", _I)),
    ("MEMBER_ID", re.compile(rf"\b(?:member|subscriber|beneficiary|policy|medicare|medicaid|insurance)(?:\s+id)?(?:\s+(?:number|no\.?|#))?{_IS}({_ID})\b", _I)),
    ("ACCOUNT", re.compile(rf"\b(?:account|acct|licen[sc]e|certificate|dea|passport)(?:\s+(?:number|no\.?|#))?{_IS}({_ID})\b", _I)),
    ("DEVICE_OR_VEHICLE", re.compile(rf"\b(?:serial|device id|vin|plate|pacemaker)(?:\s+(?:number|no\.?|#))?{_IS}({_ID})\b", _I)),
    ("DATE", re.compile(rf"\b(?:dob|d\.o\.b\.?|date of birth|born|birthday|admitted|discharged|deceased|died|surgery|appointment|visit(?:ed)?|seen)"
                        rf"(?:\s+(?:on|was|is|date))*\s*:?\s*({_DATE})", _I)),
    ("PHONE", re.compile(r"(?<![\d-])(?:\+?1[ .-]?)?(?:\(\d{3}\)\s?|\d{3}[ .-])\d{3}[ .-]\d{4}(?![\d-])")),
    ("PHONE", re.compile(r"\b(?:phone|call|cell|mobile|fax|tel)(?:\s+(?:me|number|no\.?|at|on|is|#))*\s*:?\s*(\+?\d{10,12})\b", _I)),
    ("AGE_OVER_89", re.compile(r"\b(?:9\d|1[0-2]\d)(?=[ -]?(?:years?[ -]old|yrs?[ -]old|y/?o\b|year[ -]old))", _I)),
    ("AGE_OVER_89", re.compile(r"\b(?:aged?|is)\s+(9\d|1[0-2]\d)\b(?!\s*(?:%|mg|mcg|ml|days?|tablets?|capsules?|packages?|drugs?|ndcs?|\.\d))", _I)),
    ("ADDRESS", re.compile(r"\b\d{1,5}\s+(?!(?:Mg|Mcg|Ml|Gm|Unit|Units|Meq|Hr)\b)(?:[A-Z][a-z]+\s+){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd|Court|Ct|Way|Place|Pl)\b\.?")),
    ("ZIP", re.compile(rf"\b(?:{_STATE})\s+(\d{{5}}(?:-\d{{4}})?)\b")),
    ("ZIP", re.compile(r"\bzip(?:\s*code)?\s*:?\s*(\d{5}(?:-\d{4})?)\b", _I)),
    ("NAME", re.compile(rf"\b(?:[Mm]y name is|[Pp]atient(?:'s)?(?: name)?(?: is)?:?|[Pp]t\.?|[Mm]r\.?|[Mm]rs\.?|[Mm]s\.?|[Dd]r\.?|[Mm]y (?:mother|father|wife|husband|son|daughter|mom|dad|uncle|aunt|friend))\s+({_NAME})")),
]
# Words that follow "patient" or a title in ordinary drug questions and are not people: "Dr" is also "delayed
# release", and MS Contin is a drug. Found by running the filter over questions built from all 30,000 real products.
_NOT_NAMES = {"Assistance", "Access", "Information", "Safety", "Care", "Price", "Prices", "Cost", "Costs", "Medicare",
              "Medicaid", "Tablet", "Tablets", "Capsule", "Capsules", "Cap", "Tab", "Contin"}
_NOT_NAME_RE = re.compile(r"Reddy['’]?s?\b", _I)  # Dr. Reddy's is a drug maker

@dataclass(frozen=True)
class Span:
    kind: str
    start: int
    end: int


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def find(text: str) -> list[Span]:
    spans: list[Span] = []
    for kind, pat in _PATTERNS:
        for m in pat.finditer(text or ""):
            g = 1 if m.lastindex else 0
            a, b = m.span(g)
            if kind == "CARD":
                digits = re.sub(r"\D", "", m.group(0))
                if not (13 <= len(digits) <= 19 and _luhn(digits)):
                    continue
            if kind == "NAME" and (m.group(g).split()[0] in _NOT_NAMES or _NOT_NAME_RE.match(m.group(g))):
                continue
            if any(a < s.end and s.start < b for s in spans):
                continue
            spans.append(Span(kind, a, b))
    return sorted(spans, key=lambda s: s.start)


@dataclass(frozen=True)
class Cleaned:
    text: str
    removed: dict[str, int]  # kind -> count. Never the values.

    @property
    def any(self) -> bool:
        return bool(self.removed)


def redact(text: str) -> Cleaned:
    out, last, removed = [], 0, {}
    for s in find(text):
        out += [text[last:s.start], f"[{s.kind} REMOVED]"]
        last = s.end
        removed[s.kind] = removed.get(s.kind, 0) + 1
    return Cleaned("".join(out) + (text or "")[last:], removed)


NOTICE = ("Personal details were removed from your question before the AI saw it. "
          "This tool only needs drug names, so please leave out anything about a person.")


# --------------------------------------------------------------------------- #
# Measure it
# --------------------------------------------------------------------------- #
def evaluate(cases: list[dict]) -> dict:
    """cases: {text, find: [exact strings that must go]}. An empty list means nothing should be removed."""
    want = hit = 0
    clean_total = clean_ok = 0
    missed, wrong = [], []
    by_kind: dict[str, list[int]] = {}
    for c in cases:
        got, spans = redact(c["text"]), find(c["text"])
        expected = c.get("find") or []
        if not expected:
            clean_total += 1
            if got.any:
                wrong.append({"text": c["text"], "removed": sorted(got.removed)})
            else:
                clean_ok += 1
        for item in expected:
            value, kind = item["value"], item["kind"]
            want += 1
            at = c["text"].index(value)
            # The whole detail must be inside one removed span. Checking only that the full value is gone once let
            # "Maria Lopez" pass as removed while "opez" was still there.
            ok = any(s.start <= at and at + len(value) <= s.end for s in spans)
            hit += ok
            tally = by_kind.setdefault(kind, [0, 0])
            tally[0] += ok
            tally[1] += 1
            if not ok:
                missed.append({"kind": kind, "text": c["text"]})
    return {"details": want, "removed": hit, "recall": round(hit / want, 4) if want else None,
            "clean_questions": clean_total, "left_alone": clean_ok, "by_kind": {k: tuple(v) for k, v in sorted(by_kind.items())},
            "missed": missed, "wrongly_changed": wrong}
