"""The place ha.boreale.dev opens on (site/README.md, "The house"): a house on
the shore, cut open. Two of its rooms are lit, where somebody plays, and a line
of light goes from each console to the box under the roof, Home Assistant.
Plain SVG in the landscape's 1440 by 660 drawing (boreale_site.landscape); the
rooms' light is in site.css (h-...).
"""

from boreale_site import landscape

# The outer walls, then the wall between the rooms on each floor.
LEFT, RIGHT, UPPER, LOWER = 548, 900, 690, 752
# The floors' lines, and the ridge.
GROUND, FIRST, ATTIC = 480, 396, 318
RIDGE = 640


def _rect(css: str, x: float, y: float, w: float, h: float, r: float = 0) -> str:
    return f'<rect class="{css}" x="{x}" y="{y}" width="{w}" height="{h}"' + (f' rx="{r}"/>' if r else "/>")


def _shape(css: str, d: str) -> str:
    return f'<path class="{css}" d="{d}"/>'


def _pines(*trees: tuple[int, int]) -> str:
    return "".join(landscape.pine(x, height) for x, height in trees)


def _living() -> str:
    """The television on its bench, the console docked beside it; somebody on the sofa, under a lamp."""
    return (
        _rect("h-screen", 570, 420, 70, 38, 2)
        + _shape("h-frame", "M568 418h74v42h-74z")
        + _rect("s-build", 560, 468, 98, 5, 1)
        + _shape("s-build", "M566 473h4v7h-4zM648 473h4v7h-4zM600 460h10v8h-10z")
        + _rect("s-build", 647, 453, 6, 15, 1.5)
        # The sofa, from its side, and who sits on it.
        + _shape("s-build", "M678 480v-15q0-4 4-4h38l5-22q1-5 6-5t5 5l-3 41z")
        + '<circle class="s-build" cx="708" cy="428" r="6.5"/>'
        + _shape("h-figure", "M711 441L707 459H685L676 476M708 446L696 452")
        # The lamp.
        + _shape("s-build", "M735 426h2v54h-2zM728 426l3-13h10l3 13z")
    )


def _dining() -> str:
    """A table, its chairs and a lamp out: nobody there."""
    return (
        _shape("s-build", "M797 450h58v4h-7v26h-4v-26h-36v26h-4v-26h-7z")
        + _shape("s-build", "M780 442h4v18h14v20h-4v-15h-10v15h-4zM872 442h-4v18h-14v20h4v-15h10v15h4z")
        + _shape("s-build", "M825 404h2v14h-2zM813 428q1-11 13-11t13 11z")
    )


def _bedroom() -> str:
    """A bed, and somebody on it with the console in hand."""
    return (
        _shape("s-build", "M872 350q0-3 3-3t3 3v46h-6v-8h-92v8h-5v-24h97z")
        + _shape("s-build", "M850 372q0-9 8-9h8q6 0 6 6v3z")
        + '<circle class="s-build" cx="846" cy="345" r="6.5"/>'
        + _shape("h-figure", "M850 357L853 369H829L819 358L809 369M849 360L836 357")
        + _shape("s-build", "M820 345l19 5-3 11-19-5z")
        + _shape("h-screen", "M823 348.5l11 2.9-1.6 6-11-2.9z")
        + _rect("s-build", 712, 340, 40, 5, 1)
        + _shape("s-build", "M717 326h5v14h-5zM724 329h5v11h-5zM731 326h5v14h-5zM741 332h8v8h-8z")
        + _shape("s-build", "M716 376h38v20h-4v-4h-30v4h-4z")
    )


def _study() -> str:
    """Shelves, a desk and a plant."""
    return (
        _rect("s-build", 566, 340, 50, 4, 1)
        + _shape("s-build", "M571 327h5v13h-5zM578 324h5v16h-5zM585 327h5v13h-5zM600 330h11v10h-11z")
        + _shape("s-build", "M566 370h56v4h-3v22h-4v-22h-42v22h-4v-22h-3z")
        + _shape("s-build", "M652 396l-3-16h18l-3 16zM657 380q-13-7-14-22 12 4 15 16 1-19 12-26 4 21-13 32z")
    )


_DEFS = (
    '<defs><radialGradient id="h-lamp" cx=".88" cy=".1" r="1.05"><stop class="h-near"/><stop class="h-away" offset="1"/>'
    '</radialGradient><radialGradient id="h-night" cx=".42" cy=".2" r="1"><stop class="h-near"/><stop class="h-away" offset="1"/>'
    "</radialGradient></defs>"
)


def house() -> str:
    """The whole drawing, for landscape.scene()."""
    upper, lower = ATTIC + 2, FIRST + 6
    rooms = (
        _rect("h-dark", LEFT + 7, upper, UPPER - LEFT - 10, FIRST - upper)
        + f'<rect fill="url(#h-night)" x="{UPPER + 3}" y="{upper}" width="{RIGHT - UPPER - 10}" height="{FIRST - upper}"/>'
        + f'<rect fill="url(#h-lamp)" x="{LEFT + 7}" y="{lower}" width="{LOWER - LEFT - 10}" height="{GROUND - lower}"/>'
        + _rect("h-dark", LOWER + 3, lower, RIGHT - LOWER - 10, GROUND - lower)
    )
    return (
        _DEFS
        + _pines(
            (300, 78), (340, 122), (378, 92), (446, 56), (962, 66), (1000, 130), (1040, 100), (1078, 60), (1128, 88)
        )
        + landscape.glow(655, 440, 165)
        + landscape.glow(800, 360, 145)
        + _shape("s-build", "M806 262h20v44h-20z")
        # The cut walls, then the roof over them, its long side to the right.
        + _shape("s-build", f"M{LEFT} 314L{RIDGE} 247 {RIGHT} 312V488H{LEFT}z")
        + _shape("s-build-2", "M522 325L636 242q4-3 9-2L932 316l-2 9L642 251 527 333z")
        + rooms
        + _study()
        + _bedroom()
        + _living()
        + _dining()
        # From each console, along the walls, to the box under the roof.
        + _shape("h-wire", f"M650 452V407q0-8 8-8H{UPPER - 8}q8 0 8-8V316q0-8-8-8H648q-8 0-8-8V292")
        + _shape("h-wire", f"M828 346V316q0-8-8-8H{UPPER - 8}")
        # What each console tells it, a light along its wire (site.css has its way).
        + '<circle class="h-news" cx="650" cy="452" r="3"/><circle class="h-news h-news-up" cx="828" cy="346" r="3"/>'
        + _rect("s-build-2", 622, 272, 36, 20, 5)
        + '<circle class="h-dot" cx="640" cy="282" r="3.5"/>'
    )
