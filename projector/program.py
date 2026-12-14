"""All programme, building and screening details are fictional. Times are local.

All start/exit/bus times share a fixed offset. The route is from the first
auditorium exit to the doorway of the next screening. A visitor must arrive
no later than doors-close. No travel, calendar or ticket service is involved.
"""

from dataclasses import asdict, dataclass
from datetime import datetime


def dt(iso):
    return datetime.fromisoformat(iso + "-05:00")


def minutes(start, end):
    delta = end - start
    assert delta.total_seconds() % 60 == 0
    return int(delta.total_seconds() / 60)


@dataclass(frozen=True)
class Film:
    code: str
    name: str
    room: str
    start: str
    length: int
    walk: int
    accessible: int | None
    captions: bool
    to_bus: int
    pitch: str


FESTIVAL = (
    Film(
        "tide",
        "Low Tide",
        "Dock 2",
        "2026-12-19T23:52",
        73,
        11,
        15,
        True,
        5,
        "An atmospheric mystery about two swimmers and a vanishing island.",
    ),
    Film(
        "soup",
        "Last Orders",
        "Galley",
        "2026-12-19T23:59",
        64,
        6,
        None,
        True,
        6,
        "A comedy about two rival cooks sharing a tiny midnight kitchen.",
    ),
    Film(
        "blue",
        "Blue Hour",
        "Cobalt",
        "2026-12-20T00:03",
        81,
        14,
        18,
        False,
        11,
        "A music documentary following the last gig of a coastal jazz trio.",
    ),
    Film(
        "signal",
        "Dead Air",
        "Radio Hall",
        "2026-12-20T00:09",
        77,
        8,
        12,
        True,
        5,
        "A radio host solves a mystery hidden in the shipping forecast.",
    ),
    Film(
        "orbit",
        "Small Hours",
        "Dome",
        "2026-12-20T00:15",
        76,
        13,
        13,
        True,
        4,
        "A gentle animated comedy about an astronaut learning to sleep.",
    ),
    Film(
        "birds",
        "The Night Shift",
        "Annex",
        "2026-12-20T00:20",
        90,
        5,
        7,
        True,
        3,
        "A quiet nature documentary about the birds that hunt over the harbour.",
    ),
)
LOOKUP = {f.code: f for f in FESTIVAL}
# Each of the six programme slots has a different one-token editorial tag.
# A normal screening programme could contain multiple films per tag.
TAGS = dict(tide="sea", soup="food", blue="music", signal="radio", orbit="space", birds="birds")


@dataclass(frozen=True)
class Route:
    code: str
    end: str
    deadline: str
    step_free: bool
    captions: bool
    margin: int = 3


ROUTES = (
    Route("late", "2026-12-19T23:42", "2026-12-20T01:34", True, True),
    Route("early", "2026-12-19T23:30", "2026-12-20T02:00", False, False),
    Route("quiet", "2026-12-19T23:42", "2026-12-20T02:00", False, True),
    Route("lift", "2026-12-19T23:42", "2026-12-20T02:00", True, False),
    Route("bus", "2026-12-19T23:42", "2026-12-20T01:15", False, True),
    Route("empty", "2026-12-19T23:55", "2026-12-20T01:15", True, True),
    Route("edge", "2026-12-19T23:43", "2026-12-20T01:31", True, True),
    Route("extra", "2026-12-19T23:42", "2026-12-20T02:00", True, True, 10),
)
WISHES = (
    ("island", "A mystery on an island, ideally involving the sea."),
    ("food", "Something funny set in a restaurant kitchen."),
    ("music", "A documentary about playing music live."),
    ("radio", "A mystery with a voice on the radio."),
    ("sleep", "An animated comedy set in space."),
    ("wild", "A wildlife documentary with birds."),
)

# Held back during prompt design. Run separately after choosing the prompt.
PARAPHRASES = (
    ("island", "A thriller about swimmers, preferably far from shore."),
    ("food", "I want to laugh about somebody making dinner."),
    ("music", "A non-fiction film with musicians on stage."),
    ("radio", "A detective story about a late-night broadcast."),
    ("sleep", "A funny cartoon about an astronaut."),
    ("wild", "A true story about the animals that fly at night."),
)


def check(route, film):
    walk = film.accessible if route.step_free else film.walk
    start = dt(film.start)
    slack = None if walk is None else minutes(dt(route.end), start) - walk - route.margin
    spare = minutes(start, dt(route.deadline)) - film.length - film.to_bus
    reasons = []
    if walk is None:
        reasons.append("stairs")
    if route.captions and not film.captions:
        reasons.append("captions")
    if slack is not None and slack < 0:
        reasons.append("doors")
    if spare < 0:
        reasons.append("bus")
    return {
        "code": film.code,
        "walk": walk,
        "door_slack": slack,
        "bus_slack": spare,
        "reasons": reasons,
        "ok": not reasons,
    }


def catalogue():
    return {
        "films": [asdict(f) for f in FESTIVAL],
        "routes": [asdict(r) for r in ROUTES],
        "wishes": dict(WISHES),
        "tags": TAGS,
    }


def cases(requests=WISHES):
    for i, route in enumerate(ROUTES):
        for j, (intent, wish) in enumerate(requests):
            # Rotate order so a letter bias does not always favour one film.
            offset = (i * 5 + j * 2) % len(FESTIVAL)
            films = FESTIVAL[offset:] + FESTIVAL[:offset]
            yield f"{route.code}-{intent}", route, wish, films
