"""Chamber names and survey keywords (plan §5.2-§5.3, §17.1-§17.2).

Names: ``HH|MH - R<route> - L|R - <number>``, e.g. ``HH-R01-L-001``.
Harmless formatting is normalised and reported as INFO (§17.2):
- NFKC
- surrounding whitespace removed
- upper case
- ``_`` or a space as the separator becomes ``-``
- the number is zero-padded to 3 digits

Anything still outside plain ASCII after that is refused as INVALID_NAMING
(test plan M11): look-alike letters (``00l``), Unicode dashes (U+2010) and
zero-width characters. Such a name is never silently read as a different,
valid chamber.

Keywords are read from the description as exact upper-case tokens (P1-S17).
Ordinary prose such as "confirmed by the team" is not an instruction. Values
are bounded integers (M14).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

MAX_WAYS = 64

_NAME = re.compile(r"^(HH|MH)-R(\d{1,4})-(L|R)-(\d{1,4})$")
_ZERO_WIDTH = {"​", "‌", "‍", "⁠", "﻿"}

FLAGS = frozenset({
    "BREAK", "END", "CONFIRMED", "UNKNOWN", "FULL", "TRANSIT", "DAMAGED", "NO_CROSS", "NO_DIG", "NO_ACCESS",
    "DRAINAGE", "WALL", "GATE", "ENTRY",
})
INT_KEYS = frozenset({"WAYS", "NEXT_WAYS", "OCCUPIED", "BLOCKED"})
SIZES = frozenset({"SMALL", "MEDIUM", "LARGE", "UNKNOWN"})
LINK_KEYS = frozenset({"CONNECT", "CROSS"})
_TOKEN = re.compile(r"[A-Z][A-Z_]*(?:=[^\s;,]+)?")


@dataclass(frozen=True)
class ChamberName:
    kind: str        # "HH" | "MH"
    route: str       # "R01"
    side: str        # "L" | "R"
    number: int

    @property
    def code(self) -> str:
        return f"{self.kind}-{self.route}-{self.side}-{self.number:03d}"

    @property
    def sequence(self) -> Tuple[str, str]:
        return (self.route, self.side)


@dataclass
class NameResult:
    name: Optional[ChamberName]
    normalised: bool = False          # a harmless fix was applied (INFO)
    problem: Optional[str] = None     # why it is not a chamber name (INVALID_NAMING)


def parse_chamber_name(raw: str) -> NameResult:
    if any(ch in _ZERO_WIDTH for ch in raw):
        return NameResult(None, problem="contains an invisible (zero-width) character")
    text = unicodedata.normalize("NFKC", raw).strip()
    if not text.isascii():
        return NameResult(None, problem="contains characters outside plain ASCII (look-alike letters or dashes)")
    fixed = re.sub(r"[_ ]+", "-", text.upper())
    m = _NAME.match(fixed)
    if not m:
        return NameResult(None, problem="does not follow HH|MH-R<route>-L|R-<number>, e.g. HH-R01-L-001")
    kind, route, side, number = m.groups()
    name = ChamberName(kind, f"R{int(route):02d}", side, int(number))
    return NameResult(name, normalised=(name.code != raw))


def looks_like_chamber(raw: str) -> bool:
    """A placemark that is meant to be a chamber (so a bad name is an error, not a non-chamber point)."""
    head = unicodedata.normalize("NFKC", raw).strip().upper()[:2]
    return head in ("HH", "MH")


@dataclass
class Link:
    target: str      # normalised chamber code
    ways: int
    crossing: bool


@dataclass
class Keywords:
    flags: set = field(default_factory=set)
    ints: Dict[str, int] = field(default_factory=dict)
    targeted: Dict[str, Dict[str, int]] = field(default_factory=dict)   # OCCUPIED=HH-..:n -> {"OCCUPIED": {code: n}}
    size: Optional[str] = None
    links: List[Link] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)


def parse_keywords(description: str) -> Keywords:
    kw = Keywords()
    for token in _TOKEN.findall(description or ""):
        key, _, value = token.partition("=")
        if not value:
            if key in FLAGS:
                kw.flags.add(key)
            continue                      # an upper-case word that is not a flag is just text
        if key in INT_KEYS:
            target, _, count = value.rpartition(":")
            number = _bounded_int(count)
            if number is None:
                kw.problems.append(f"{key}={value} is not a whole number from 0 to {MAX_WAYS}")
            elif target:
                parsed = parse_chamber_name(target).name
                if parsed is None or key in ("WAYS", "NEXT_WAYS"):
                    kw.problems.append(f"{key}={value} names an invalid connection")
                else:
                    kw.targeted.setdefault(key, {})[parsed.code] = number
            elif key in ("WAYS", "NEXT_WAYS") and number == 0:
                kw.problems.append(f"{key}={value}: a duct has at least one way")
            else:
                kw.ints[key] = number
        elif key == "SIZE":
            if value in SIZES:
                kw.size = value
            else:
                kw.problems.append(f"SIZE={value} is not one of {sorted(SIZES)}")
        elif key in LINK_KEYS:
            target, _, count = value.rpartition(":")
            parsed = parse_chamber_name(target).name if target else None
            ways = _bounded_int(count)
            if parsed is None or not ways:
                kw.problems.append(f"{key}={value} must name a chamber and its ways, e.g. {key}=HH-R01-L-005:4")
            else:
                kw.links.append(Link(parsed.code, ways, crossing=(key == "CROSS")))
        else:
            kw.problems.append(f"{key}={value[:40]} is not a survey keyword")
    return kw


def _bounded_int(text: str) -> Optional[int]:
    if not text.isdigit():
        return None
    value = int(text)
    return value if value <= MAX_WAYS else None
