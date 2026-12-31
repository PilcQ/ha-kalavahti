"""Lure, fly and net recommendations.

Rules of thumb, not catch statistics:

- water colour decides the colour: humus lets through reddish light, so orange
  and copper show and black stands out as a silhouette; in clear water natural
  colours are safer (light in clear and brown lakes: Jokela-Määttä et al. 2018)
- water colour, temperature and light decide the depth
- water temperature decides the speed of the retrieve
- the minimum size decides the mesh: at least 50 mm for zander when the limit
  is 40–42 cm (WWF Finland's background report on inland zander)

Depths and net twine colours are the least certain part.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from .const import WATER_LAKE, WATER_RIVER, WATER_SEA
from .rules import Evaluation
from .water import BROWN, CLEAR, DARK, TURBID, WaterQuality

OPEN_WATER, ICE = "open_water", "ice"
COLD, COOL, WARM = "cold", "cool", "warm"
RIVER_MAX_DEPTH = 3.0
ICE_MONTHS = {11, 12, 1, 2, 3, 4, 5}
STRONG_WIND = 8

# Colour name and the picture's three colours, per water class.
Palette = tuple[str, str, str, str]
PALETTES: dict[str, dict[str, Palette]] = {
    "bait": {
        DARK: ("Oranssi ja kelta, tumma selkä", "#ff7a1a", "#2b2b2b", "#ffd21f"),
        BROWN: ("Keltavihreä, oranssi vatsa", "#c6d92c", "#4d6b1f", "#ff8a2b"),
        CLEAR: ("Hopea ja vihreä, luonnollinen", "#9fadb5", "#3f6f4a", "#ffffff"),
        TURBID: ("Hehkuva keltavihreä ja musta", "#c9f020", "#1f1f1f", "#f4ff7a"),
    },
    "metal": {
        DARK: ("Kupari ja punaoranssi", "#b8662b", "#e8401c", "#ffb547"),
        BROWN: ("Kulta ja punainen", "#d6a11d", "#d32f2f", "#ffcf4a"),
        CLEAR: ("Hopea ja sininen", "#9fadb5", "#2d6da8", "#ffffff"),
        TURBID: ("Oranssi ja valkoinen", "#ff7a1a", "#ffffff", "#ffd21f"),
    },
    "fly": {
        DARK: ("Musta ja oranssi", "#1f1f1f", "#ff7a1a", "#ff7a1a"),
        BROWN: ("Oliivi ja oranssi", "#6d7440", "#e07b2a", "#3d4227"),
        CLEAR: ("Valkoinen ja vihreä", "#ffffff", "#5f9450", "#ffffff"),
        TURBID: ("Musta ja keltavihreä", "#1f1f1f", "#c9f020", "#c9f020"),
    },
    "net": {
        DARK: ("Ruskea lanka", "#8a5a2b", "#5a3a1a", "#3d2a18"),
        BROWN: ("Ruskeanharmaa lanka", "#8d7f6c", "#5f5444", "#3f372c"),
        CLEAR: ("Harmaanvihreä lanka", "#7d9189", "#4d6a63", "#33443f"),
        TURBID: ("Harmaa lanka", "#8b9196", "#5d6469", "#3c4145"),
    },
}


@dataclass(frozen=True, slots=True)
class Gear:
    """One recommendation before the conditions are applied."""

    slug: str
    fish: str
    shape: str  # picture on the card
    palette: str
    name: str
    how: str
    how_cold: str
    dark: tuple[float, float]  # depth in dark water, m
    clear: tuple[float, float]  # depth in clear water, m
    alternatives: tuple[str, str]
    tip: str
    cold_shift: float = 0  # deeper (+) or shallower (−) in cold water, m
    dim_factor: float = 1  # below 1: rises towards the surface in dim light


@dataclass(frozen=True, slots=True)
class Method:
    """A way of fishing."""

    key: str
    name: str
    mode: str
    waters: frozenset[str]
    gear: tuple[Gear, ...]


STILL = frozenset({WATER_LAKE, WATER_SEA})
ANY = frozenset({WATER_LAKE, WATER_SEA, WATER_RIVER})

METHODS: tuple[Method, ...] = (
    Method(
        "casting",
        "Heitto",
        OPEN_WATER,
        ANY,
        (
            Gear(
                "kuha", "Kuha", "jig", "bait", "Jigi 10–12 cm",
                "Nosta rauhallisesti ja anna pudota pohjaan",
                "Pieni nosto ja pitkä tauko pohjassa",
                (3, 5), (5, 8),
                ("Kapea vaappu 9 cm, illalla matalaan", "Pystyjigi 20–30 g syvänteen reunaan"),
                "Paino noin 2 g syvyysmetriä kohti", 2, 0.7,
            ),
            Gear(
                "hauki", "Hauki", "spoon", "metal", "Lusikka 11–13 cm",
                "Tasainen kelaus, pysäytä välillä",
                "Hidas kelaus ja pitkät pysäytykset",
                (1, 2), (2, 4),
                ("Pintaviehe tyynenä iltana", "Jerkki 12 cm, pitkät pysäytykset"),
                "Kaislikon ja uposkasvien reuna, peruke aina",
            ),
            Gear(
                "ahven", "Ahven", "spinner", "metal", "Lippa, koko 2–3",
                "Kelaa juuri niin hitaasti, että lehti pyörii",
                "Vaihda pieneen jigiin ja uita aivan pohjassa",
                (1, 3), (2, 5),
                ("Pikkujigi 5 cm, 5 g", "Dropshot syvemmälle parvelle"),
                "Kivikot, laiturit ja karien reunat", 2,
            ),
        ),
    ),
    Method(
        "fly",
        "Perho",
        OPEN_WATER,
        ANY,
        (
            Gear(
                "hauki", "Hauki", "fly", "fly", "Streameri 12–15 cm",
                "Pitkä veto ja lyhyt tauko, välisiima",
                "Hidas pitkä veto ja pitkä tauko",
                (0.5, 1.5), (1, 3),
                ("Popperi tyynellä", "Hitaasti vajoava kaninkarvastreameri"),
                "Teräsperuke tai paksu fluorocarbon",
            ),
            Gear(
                "ahven", "Ahven", "fly", "fly", "Pikkustreameri, koukku 4–6",
                "Lyhyt nykivä veto",
                "Hidas veto uppoavalla siimalla",
                (1, 2), (1, 3),
                ("Woolly Bugger, koukku 8", "Painotettu nymfi kivikkoon"),
                "Uppoava siima, kun parvi on syvällä", 1,
            ),
            Gear(
                "kirjolohi", "Kirjolohi", "fly", "fly", "Leech, koukku 8–10",
                "Hidas, tasainen kelaus sormin",
                "Hyvin hidas uitto lähellä pohjaa",
                (1, 2), (1, 3),
                ("Surviaispupa pinnan alle", "Pintaperho, kun kala tuikkii"),
                "Vain istutusvesillä. Tarkista lupa-alueen säännöt", 1,
            ),
        ),
    ),
    Method(
        "trolling",
        "Vetouistelu",
        OPEN_WATER,
        STILL,
        (
            Gear(
                "kuha", "Kuha", "crankbait", "bait", "Vaappu 9–11 cm",
                "Nopeus noin 2 km/h",
                "Nopeus alle 2 km/h, lähellä pohjaa",
                (3, 5), (5, 8),
                ("Syvään uiva vaappu 8 cm päivällä", "Matalaan uiva vaappu yöllä"),
                "Illalla ui ylempänä kuin päivällä", 2, 0.7,
            ),
            Gear(
                "hauki", "Hauki", "crankbait", "metal", "Vaappu 13–16 cm",
                "Nopeus 3–4 km/h",
                "Nopeus noin 2 km/h",
                (2, 3), (2, 5),
                ("Iso lusikka 14 cm", "Nivelvaappu hitaampaan vauhtiin"),
                "Seuraa kasvillisuuden ulkoreunaa",
            ),
            Gear(
                "ahven", "Ahven", "crankbait", "bait", "Pikkuvaappu 5–7 cm",
                "Nopeus noin 2 km/h",
                "Soutaen, niin hitaasti kuin vaappu ui",
                (2, 4), (3, 5),
                ("Lippa ja painosiima", "Pieni jigi soutaen"),
                "Kun parvi löytyy, pysähdy ja heitä", 1,
            ),
        ),
    ),
    Method(
        "net",
        "Verkko",
        OPEN_WATER,
        STILL,
        (
            Gear(
                "kuha", "Kuha", "net", "net", "Solmuväli 50–55 mm",
                "Pohjaverkko, lanka 0,15 mm. Koe jo aamulla",
                "Pohjaverkko, lanka 0,15 mm",
                (3, 6), (5, 10),
                ("55–60 mm, jos alueen alamitta on 45 cm", "Välivesiverkko selälle kesäyöksi"),
                "Alle 50 mm verkko ottaa alamittaista kuhaa", 2,
            ),
            Gear(
                "siika", "Siika", "net", "net", "Solmuväli 40–45 mm",
                "Pohjaverkko syvään, lanka 0,15 mm. Koe jo aamulla",
                "Pohjaverkko matalikolle, lanka 0,15 mm",
                (4, 8), (6, 12),
                ("35–40 mm pienikasvuiselle siialle", "Pintaverkko syysiltana"),
                "Lämpimässä vedessä saalis pilaantuu nopeasti", -2,
            ),
            Gear(
                "ahven", "Ahven", "net", "net", "Solmuväli 35–43 mm",
                "Matala pohjaverkko karikkoon. Koe jo aamulla",
                "Matala pohjaverkko karin syvälle reunalle",
                (2, 4), (3, 6),
                ("30–35 mm keittokaloille", "Katiska kaislikon reunaan"),
                "Tiheä verkko ottaa myös pientä kuhaa ja siikaa", 1,
            ),
        ),
    ),
    Method(
        "ice_fishing",
        "Pilkki",
        ICE,
        STILL,
        (
            Gear(
                "ahven", "Ahven", "ice_jig", "bait", "Tasapainopilkki 3–5 cm",
                "Nosta 20 cm ja pidä pitkä tauko",
                "Nosta 20 cm ja pidä pitkä tauko",
                (2, 4), (3, 6),
                ("Mormuska ja surviaisen toukka", "Värikoukku pystypilkin alle"),
                "Vaihda reikää, jos viidessä minuutissa ei tärppää",
            ),
            Gear(
                "kuha", "Kuha", "ice_jig", "bait", "Tasapainopilkki 7–9 cm",
                "Hidas nosto pohjan tuntumassa",
                "Hidas nosto pohjan tuntumassa",
                (4, 7), (6, 10),
                ("Pystypilkki 8–10 cm ja kalasuikale", "Pieni jigi hämärässä"),
                "Hämärän tunnit ovat parhaat",
            ),
            Gear(
                "hauki", "Hauki", "ice_jig", "metal", "Tasapainopilkki 9–12 cm",
                "Rauhallinen liike ja pitkät tauot",
                "Rauhallinen liike ja pitkät tauot",
                (1, 3), (2, 4),
                ("Ismete ja kuollut täky", "Iso pystypilkki lahden suulle"),
                "Matalat lahdet, peruke aina",
            ),
        ),
    ),
    Method(
        "ice_net",
        "Jääverkko",
        ICE,
        STILL,
        (
            Gear(
                "kuha", "Kuha", "net", "net", "Solmuväli 50–55 mm",
                "Pohjaverkko, lanka 0,15 mm",
                "Pohjaverkko, lanka 0,15 mm",
                (4, 8), (6, 12),
                ("55–60 mm, jos alueen alamitta on 45 cm", "Syvänteen reunan pohja"),
                "Alle 50 mm verkko ottaa alamittaista kuhaa",
            ),
            Gear(
                "siika", "Siika", "net", "net", "Solmuväli 40–45 mm",
                "Pohjaverkko, lanka 0,15 mm",
                "Pohjaverkko, lanka 0,15 mm",
                (3, 6), (5, 10),
                ("35–40 mm pienikasvuiselle siialle", "Matalikko alkutalvella"),
                "Merkitse avannot selvästi",
            ),
            Gear(
                "made", "Made", "net", "net", "Solmuväli 45–55 mm",
                "Pohjassa kivikon reunalla",
                "Pohjassa kivikon reunalla",
                (2, 5), (3, 8),
                ("Madekoukku ja kuollut kala", "Merta kutupaikalle"),
                "Paras aika on kutu tammi-helmikuussa",
            ),
        ),
    ),
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Conditions:
    """What the recommendation depends on."""

    day: date
    water_type: str
    water_class: str | None
    quality: WaterQuality
    chosen: bool = False  # the user chose the water colour
    water_temp: float | None = None
    dim: bool = False  # twilight or night
    wind: float | None = None
    on_ice: bool = False
    vuoksi: bool = False


def temperature_class(c: Conditions) -> str:
    """Cold, cool or warm water; by the month when there is no reading."""
    if c.water_temp is not None:
        return COLD if c.water_temp < 8 else COOL if c.water_temp < 15 else WARM
    if c.day.month in (6, 7, 8):
        return WARM
    return COOL if c.day.month in (5, 9) else COLD


def _half(value: float) -> float:
    return round(value * 2) / 2


def depth(gear: Gear, c: Conditions, mode: str) -> tuple[float, float]:
    """Depth range in metres, never deeper than the lake."""
    if c.water_class == CLEAR:
        low, high = gear.clear
    elif c.water_class in (DARK, TURBID):
        low, high = gear.dark
    else:
        low, high = ((a + b) / 2 for a, b in zip(gear.dark, gear.clear, strict=True))
    if mode == OPEN_WATER:
        if temperature_class(c) == COLD:
            low, high = low + gear.cold_shift, high + gear.cold_shift
        if c.dim:
            low, high = low * gear.dim_factor, high * gear.dim_factor
    deepest = c.quality.max_depth or (
        RIVER_MAX_DEPTH if c.water_type == WATER_RIVER else None
    )
    if deepest and high > deepest:
        low, high = min(low, deepest / 2), deepest
    return max(0.5, _half(low)), max(1.0, _half(high))


def _pick(gear: Gear, c: Conditions, mode: str, ev: Evaluation) -> dict[str, Any]:
    colour, *swatches = PALETTES[gear.palette][c.water_class or BROWN]
    size = next((s.cm for s in ev.sizes if s.slug == gear.slug), None)
    cold = temperature_class(c) == COLD
    return {
        "slug": gear.slug,
        "fish": gear.fish,
        "shape": gear.shape,
        "name": gear.name,
        "how": gear.how_cold if cold and mode == OPEN_WATER else gear.how,
        "depth_m": list(depth(gear, c, mode)),
        "colour": colour,
        "swatches": swatches,
        "alternatives": list(gear.alternatives),
        "tip": gear.tip,
        "min_size_cm": size,
    }


def methods(c: Conditions, ev: Evaluation) -> list[dict[str, Any]]:
    """Every method that suits the water, without species protected today."""
    closed = {p.slug for p in ev.protected if p.partial is None}
    out = []
    for method in METHODS:
        if c.water_type not in method.waters:
            continue
        if method.mode == ICE and not (c.on_ice or c.day.month in ICE_MONTHS):
            continue
        picks = [
            _pick(gear, c, method.mode, ev)
            for gear in method.gear
            if gear.slug not in closed
            and not (gear.slug == "kirjolohi" and c.water_type == WATER_SEA)
        ]
        if picks:
            out.append(
                {
                    "key": method.key,
                    "name": method.name,
                    "mode": method.mode,
                    "picks": picks,
                    "note": (
                        "Verkkokalastusta on rajoitettu saimaannorpan alueilla. "
                        "Tarkista rajoitukset aina ennen pyyntiä."
                        if c.vuoksi and method.key in ("net", "ice_net")
                        else None
                    ),
                }
            )
    return out


_COLOUR_WHY = {
    DARK: "Tummassa humusvedessä kulkee parhaiten punertava valo. Siksi oranssi ja "
    "kupari erottuvat, ja musta piirtyy varjona.",
    BROWN: "Ruskehtavassa vedessä kulta, oranssi ja keltavihreä erottuvat, mutta "
    "väriä ei tarvitse liioitella.",
    CLEAR: "Kirkkaassa vedessä kala näkee kauas, joten luonnollinen väri on varmin.",
    TURBID: "Samea vesi peittää näkyvyyden. Kirkas väri ja selvä uinti auttavat "
    "kalaa löytämään vieheen.",
}
_TEMPERATURE_WHY = {
    COLD: "Kylmässä vedessä kala liikkuu vähän. Uita hitaasti ja pidä pitkiä taukoja.",
    COOL: "Viileässä vedessä kala on liikkeellä ja syö usein matalassakin.",
    WARM: "Lämpimässä vedessä kala jaksaa seurata viehettä, joten vauhtia saa olla.",
}


def reasons(c: Conditions) -> list[dict[str, str]]:
    """Why these were recommended, in plain words."""
    if c.water_class is None:
        water = (
            "Veden väristä ei ole mittauksia. Suositus on tehty ruskehtavalle "
            "vedelle. Valitse veden väri paikan asetuksista."
        )
    else:
        water = _COLOUR_WHY[c.water_class]
        if c.chosen:
            water += " Veden väri on valittu asetuksissa."
    out = [{"title": "Vesi", "text": water}]
    if c.water_class in (DARK, TURBID):
        out.append(
            {
                "title": "Syvyys",
                "text": "Valo loppuu jo lähellä pintaa, joten kala on usein matalalla.",
            }
        )
    elif c.water_class == CLEAR:
        out.append(
            {
                "title": "Syvyys",
                "text": "Valo ulottuu syvälle, joten kala on usein syvemmällä.",
            }
        )
    if c.dim and not c.on_ice:
        out.append(
            {
                "title": "Valo",
                "text": "Avovedessä kuha nousee hämärässä ja yöllä matalammalle, "
                "ja tumma hahmo erottuu taivasta vasten.",
            }
        )
    text = _TEMPERATURE_WHY[temperature_class(c)]
    if c.water_temp is None:
        text += " Lämpötila on arvioitu vuodenajasta."
    out.append({"title": "Lämpötila", "text": text})
    if c.wind is not None and c.wind >= STRONG_WIND:
        out.append(
            {
                "title": "Tuuli",
                "text": "Tuuli on kova. Valitse raskaampi viehe ja suojainen ranta.",
            }
        )
    return out


def summary(
    listed: list[dict[str, Any]], on_ice: bool, bites: dict[str, int]
) -> str | None:
    """The first method's lure for the species that bites best now."""
    mode = ICE if on_ice else OPEN_WATER
    first = next((m for m in listed if m["mode"] == mode), None)
    if first is None:
        return None
    pick = max(first["picks"], key=lambda p: bites.get(p["slug"], -1))
    return f"{pick['fish']}: {pick['name']}"
