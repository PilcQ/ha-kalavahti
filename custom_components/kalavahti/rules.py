"""National fishing rules of Finland as a structured table.

Source: Valtioneuvoston asetus kalastuksesta (1360/2015) as summarised by
Suomenkalat.fi /api/v1/saannot.json (checked 25.7.2026). The API serves the
rules as free text, so they are coded here and the API text is shown next to
them. When the API text changes, a repair issue tells the user (see
`changed_species`), so this table never goes stale silently.

These are national MINIMUM rules. Regional restrictions are often stricter:
always check kalastusrajoitus.fi.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from .const import WATER_LAKE, WATER_RIVER, WATER_SEA

# The date and texts this table was written against.
RULES_VERIFIED = "25.7.2026"

LAT_PERAMERI = 63.5  # 63°30′N
LAT_64 = 64.0
LAT_67 = 67.0


@dataclass(frozen=True, slots=True)
class Place:
    """What the rules need to know about a fishing location."""

    latitude: float
    water_type: str = WATER_LAKE
    vuoksi: bool = False
    lake_name: str | None = None

    @property
    def inland(self) -> bool:
        """Lakes and rivers are inland waters."""
        return self.water_type != WATER_SEA

    @property
    def river(self) -> bool:
        """River or brook."""
        return self.water_type == WATER_RIVER

    @property
    def inarijarvi(self) -> bool:
        """Inarijärvi has its own char size limit."""
        return bool(self.lake_name) and "inarijärvi" in self.lake_name.casefold()


@dataclass(frozen=True, slots=True)
class Closure:
    """A closed season or total protection that applies to a place."""

    reason: str
    start: tuple[int, int] | None = None  # (day, month); None = all year
    end: tuple[int, int] | None = None
    only: str | None = None  # e.g. "rasvaevällinen": applies to part of the catch

    def active(self, day: date) -> bool:
        """Is the closure in force on this day."""
        if self.start is None or self.end is None:
            return True
        return _in_window(day, self.start, self.end)

    def ends(self, day: date) -> date | None:
        """Last day of the closure that is active on `day`."""
        if self.end is None or not self.active(day):
            return None
        end = date(day.year, self.end[1], self.end[0])
        return end if end >= day else date(day.year + 1, self.end[1], self.end[0])

    def starts(self, day: date) -> date | None:
        """Next first day of this closure after `day`."""
        if self.start is None:
            return None
        start = date(day.year, self.start[1], self.start[0])
        return (
            start if start > day else date(day.year + 1, self.start[1], self.start[0])
        )


def _in_window(day: date, start: tuple[int, int], end: tuple[int, int]) -> bool:
    d = (day.month, day.day)
    s = (start[1], start[0])
    e = (end[1], end[0])
    if s <= e:
        return s <= d <= e
    return d >= s or d <= e  # window over the new year, e.g. 1.8.–30.6.


@dataclass(frozen=True, slots=True)
class SpeciesRule:
    """How one species is regulated."""

    slug: str
    name: str
    min_size: Callable[[Place], tuple[int | None, str | None]]
    closures: Callable[[Place], list[Closure]]
    notes: Callable[[Place], list[str]] = field(default=lambda p: [])


def _none(_: Place) -> tuple[int | None, str | None]:
    return None, None


def _no_closures(_: Place) -> list[Closure]:
    return []


# --- species ----------------------------------------------------------------


def _ankerias_closures(p: Place) -> list[Closure]:
    if not p.inland:
        return [Closure("merialueella vapaa-ajankalastus kielletty ympäri vuoden")]
    return [Closure("rauhoitusaika", (1, 8), (30, 6))]


def _harjus_size(p: Place) -> tuple[int | None, str | None]:
    if not p.inland:
        return None, None
    return (30, "67°N pohjoispuolella") if p.latitude >= LAT_67 else (35, None)


def _harjus_closures(p: Place) -> list[Closure]:
    if not p.inland:
        return [Closure("rauhoitettu kokonaan meressä")]
    if p.latitude < LAT_67:
        return [Closure("rauhoitusaika", (1, 4), (31, 5))]
    return []


def _jarvilohi_closures(p: Place) -> list[Closure]:
    out: list[Closure] = []
    if p.vuoksi:
        out.append(
            Closure("rauhoitettu kokonaan Vuoksen vesistössä", only="rasvaevällinen")
        )
    if p.river:
        out.append(Closure("rauhoitusaika joessa ja purossa", (1, 8), (30, 11)))
    return out


def _lohi_size(p: Place) -> tuple[int | None, str | None]:
    if not p.inland and p.latitude >= LAT_PERAMERI:
        return 50, "Perämeri 63°30′N pohjoispuolella"
    return 60, None


def _river_autumn(p: Place) -> list[Closure]:
    if p.river:
        return [Closure("rauhoitusaika joessa ja purossa", (1, 9), (30, 11))]
    return []


def _nieria_size(p: Place) -> tuple[int | None, str | None]:
    if p.inarijarvi:
        return 45, "Inarijärvi"
    if p.vuoksi:
        return 60, "Vuoksen vesistö"
    return None, None


def _nieria_closures(p: Place) -> list[Closure]:
    if p.vuoksi:
        return [Closure("rauhoitusaika Vuoksen vesistössä", (1, 9), (30, 11))]
    return []


def _nieria_notes(p: Place) -> list[str]:
    if p.vuoksi:
        return [
            "Kokonaan rauhoitettu Kuolimossa sekä Saimaalla Puumalansalmen ja "
            "Vuoksenniskan välisellä alueella."
        ]
    return []


def _siika_closures(p: Place) -> list[Closure]:
    if p.river:
        return [
            Closure(
                "rauhoitusaika mereen laskevassa joessa ja purossa", (1, 9), (30, 11)
            )
        ]
    return []


def _taimen_size(p: Place) -> tuple[int | None, str | None]:
    if p.latitude >= LAT_67:
        return 50, "rasvaevällinen 50 cm (67°N pohjoispuolella), eväleikattu 50 cm"
    return 60, "rasvaevällinen 60 cm, eväleikattu 50 cm"


def _taimen_closures(p: Place) -> list[Closure]:
    out: list[Closure] = []
    if not p.inland or p.latitude < LAT_64:
        out.append(
            Closure(
                "rasvaevällinen rauhoitettu kokonaan"
                + (" meressä" if not p.inland else " 64°N eteläpuolella"),
                only="rasvaevällinen",
            )
        )
    out.extend(_river_autumn(p))
    return out


def _sea_only_note(text: str) -> Callable[[Place], list[str]]:
    return lambda p: [] if p.inland else [text]


RULES: list[SpeciesRule] = [
    SpeciesRule("ankerias", "Ankerias", _none, _ankerias_closures),
    SpeciesRule("harjus", "Harjus", _harjus_size, _harjus_closures),
    SpeciesRule("jarvilohi", "Järvilohi", lambda p: (60, None), _jarvilohi_closures),
    SpeciesRule("kuha", "Kuha", lambda p: (42, None), _no_closures),
    SpeciesRule("lohi", "Lohi", _lohi_size, _river_autumn),
    SpeciesRule(
        "nahkiainen",
        "Nahkiainen",
        _none,
        lambda p: [Closure("rauhoitusaika", (1, 4), (15, 8))],
    ),
    SpeciesRule("nieria", "Nieriä", _nieria_size, _nieria_closures, _nieria_notes),
    SpeciesRule(
        "piikkikampela",
        "Piikkikampela",
        _none,
        _no_closures,
        _sea_only_note("Alamitta: EU:n Itämeren vähimmäiskoot."),
    ),
    SpeciesRule(
        "punakampela",
        "Punakampela",
        _none,
        _no_closures,
        _sea_only_note("Alamitta: EU:n Itämeren vähimmäiskoot."),
    ),
    SpeciesRule("siika", "Siika", _none, _siika_closures),
    SpeciesRule("taimen", "Taimen", _taimen_size, _taimen_closures),
    SpeciesRule(
        "turska",
        "Turska",
        _none,
        _no_closures,
        _sea_only_note(
            "Kohdennettu turskan kalastus on EU-asetuksin kielletty tai tarkoin rajoitettu Itämerellä."
        ),
    ),
]


# --- evaluation ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Protection:
    """A species that is protected today at a place."""

    slug: str
    name: str
    reason: str
    partial: str | None
    until: date | None


@dataclass(frozen=True, slots=True)
class SizeLimit:
    """A minimum size in force at a place."""

    slug: str
    name: str
    cm: int
    note: str | None


@dataclass(frozen=True, slots=True)
class Evaluation:
    """Rules for one place on one day."""

    day: date
    protected: list[Protection]
    sizes: list[SizeLimit]
    notes: dict[str, list[str]]
    next_change: date | None


def evaluate(place: Place, day: date) -> Evaluation:
    """Work out what is protected today and which sizes apply."""
    protected: list[Protection] = []
    sizes: list[SizeLimit] = []
    notes: dict[str, list[str]] = {}
    changes: list[date] = []

    for rule in RULES:
        for closure in rule.closures(place):
            if closure.active(day):
                until = closure.ends(day)
                protected.append(
                    Protection(
                        rule.slug, rule.name, closure.reason, closure.only, until
                    )
                )
                if until:
                    changes.append(until + timedelta(days=1))
            elif start := closure.starts(day):
                changes.append(start)
        cm, note = rule.min_size(place)
        if cm:
            sizes.append(SizeLimit(rule.slug, rule.name, cm, note))
        if rule_notes := rule.notes(place):
            notes[rule.slug] = rule_notes

    return Evaluation(
        day=day,
        protected=protected,
        sizes=sizes,
        notes=notes,
        next_change=min(changes) if changes else None,
    )


def changed_species(api_rows: list[dict[str, str]]) -> list[str]:
    """Species whose API summary no longer matches the coded table.

    Compares the API's size and season texts to the texts captured when the
    table was written. A species that gains national rules is reported too.
    """
    changed: list[str] = []
    for row in api_rows:
        slug = row.get("slug", "")
        current = (row.get("pyyntimitta", ""), row.get("rauhoitusaika", ""))
        if slug in API_TEXT_AT_VERIFY:
            if API_TEXT_AT_VERIFY[slug] != current:
                changed.append(slug)
        elif current != (NO_SIZE, NO_SEASON):
            changed.append(slug)
    return changed


NO_SIZE = "ei valtakunnallista pyyntimittaa"
NO_SEASON = "ei valtakunnallista rauhoitusaikaa"

# The API's (pyyntimitta, rauhoitusaika) texts at RULES_VERIFIED, verbatim.
API_TEXT_AT_VERIFY: dict[str, tuple[str, str]] = {
    "ankerias": (
        NO_SIZE,
        "1.8.–30.6. Kalastus on sallittu vain heinäkuussa, ja merialueella vapaa-ajankalastus on kielletty ympäri vuoden",
    ),
    "harjus": (
        "35 cm leveyspiirin 67°00′N eteläpuolisissa sisävesissä; 30 cm sen pohjoispuolella",
        "meressä rauhoitettu kokonaan; sisävesissä leveyspiirin 67°00′N eteläpuolella 1.4.–31.5.",
    ),
    "jarvilohi": (
        "60 cm",
        "rasvaevällinen järvilohi on rauhoitettu kokonaan Vuoksen ja Hiitolanjoen vesistöissä; joessa ja purossa 1.8.–30.11.",
    ),
    "kuha": ("42 cm vapaa-ajankalastuksessa", NO_SEASON),
    "lohi": (
        "60 cm; Perämerellä leveyspiirin 63°30′N pohjoispuolella 50 cm",
        "joessa ja purossa 1.9.–30.11.",
    ),
    "nahkiainen": (NO_SIZE, "1.4.–15.8."),
    "nieria": (
        "Vuoksen vesistössä 60 cm; Inarijärvessä 45 cm",
        "kokonaan rauhoitettu Kuolimossa sekä Saimaalla Puumalansalmen ja Vuoksenniskan välisellä alueella; muualla Vuoksen vesistössä 1.9.–30.11.",
    ),
    "piikkikampela": ("ks. EU:n Itämeren vähimmäiskoot", NO_SEASON),
    "punakampela": ("ks. EU:n Itämeren vähimmäiskoot", NO_SEASON),
    "siika": (NO_SIZE, "mereen laskevassa joessa ja purossa 1.9.–30.11."),
    "taimen": (
        "rasvaeväleikattu 50 cm; rasvaevällinen 60 cm, leveyspiirin 67°00′N pohjoispuolella 50 cm",
        "rasvaevällinen taimen on rauhoitettu kokonaan meressä ja sisävesissä leveyspiirin 64°00′N eteläpuolella; joessa ja purossa 1.9.–30.11.",
    ),
    "turska": (
        "ks. kalastusrajoitus.fi ja EU:n voimassa olevat Itämeren säännöt",
        "kohdennettu turskan kalastus on EU-asetuksin kielletty tai tarkoin rajoitettu Itämerellä",
    ),
}
