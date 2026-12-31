import math
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw

from skin import Skin

ROOT = "material"
SEED = "#9e9e9e"
SEEDS = (("White", SEED), ("Purple", "#6750a4"), ("Indigo", "#3f51b5"), ("Blue", "#2196f3"), ("Cyan", "#00bcd4"),
         ("Teal", "#009688"), ("Green", "#4caf50"), ("Yellow", "#ffeb3b"), ("Orange", "#ff9800"), ("Red", "#f44336"), ("Pink", "#e91e63"))

SIZE = (800, 428)
FINE, SMOOTH = 2, 4

LINE = 8
SHOULDERS = {"zl": (94, 30), "l": (286, 30), "r": (514, 30), "zr": (706, 30)}
FACES = {"x": (698, 110), "a": (760, 172), "b": (698, 234), "y": (636, 172)}
SMALL = {"-": (322, 112), "+": (478, 112), "capture": (356, 190), "home": (444, 190)}
DPAD, ARMS = (262, 334), {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
STICKS = {"l": (102, 172), "r": (538, 334)}
STYLES = (("Big cap", "cap"), ("Gate", "gate"), ("Gate with big cap", "gate cap"))
STYLE = STYLES[0][1]
CLEAR = ", see-through"
RING, GATE = 90, 93


def _linear(v):
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def _shown(v):
    return 12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055


def _hue_and_chroma(colour):
    r, g, b = (_linear(int(colour[i:i + 2], 16) / 255) for i in (1, 3, 5))
    l, m, s = (max(0, v) ** (1 / 3) for v in (.4122214708 * r + .5363325363 * g + .0514459929 * b,
                                              .2119034982 * r + .6806995451 * g + .1073969566 * b,
                                              .0883024619 * r + .2817188376 * g + .6299787005 * b))
    x = 1.9779984951 * l - 2.4285922050 * m + .4505937099 * s
    y = .0259040371 * l + .7827717662 * m - .8086757660 * s
    return math.atan2(y, x), math.hypot(x, y)


def _rgb(light, hue, chroma):
    x, y = chroma * math.cos(hue), chroma * math.sin(hue)
    l, m, s = ((light + p * x + q * y) ** 3 for p, q in ((.3963377774, .2158037573), (-.1055613458, -.0638541728),
                                                         (-.0894841775, -1.2914855480)))
    return (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s,
            -.0041960863 * l - .7034186147 * m + 1.7076147010 * s)


def tone(hue, chroma, lightness):
    wanted = ((lightness + 16) / 116) ** 3 if lightness > 8 else lightness / 903.3
    while True:
        low, high = 0.0, 1.0
        for _ in range(22):
            middle = (low + high) / 2
            r, g, b = _rgb(middle, hue, chroma)
            if .2126 * r + .7152 * g + .0722 * b < wanted:
                low = middle
            else:
                high = middle
        rgb = _rgb(low, hue, chroma)
        if chroma < .001 or all(-.0005 <= v <= 1.0005 for v in rgb):
            return "#" + "".join(f"{round(255 * _shown(min(1, max(0, v)))):02x}" for v in rgb)
        chroma *= .95


def scheme(seed, dark):
    hue, chroma = _hue_and_chroma(seed)
    if chroma < .02:
        return tone(hue, 0, 100 if dark else 0), tone(hue, 0, 6 if dark else 98)
    return tone(hue, min(.17, max(.11, chroma)), 80 if dark else 40), tone(hue, .010, 6 if dark else 98)


def _arc(x, y, r, start, end, steps=24):
    return [(x + r * math.cos(math.radians(start + (end - start) * i / steps)),
             y + r * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1)]


def _circle(x, y, r):
    return _arc(x, y, r, 0, 360, 180)


def _rounded(x0, y0, x1, y1, *radii):
    a, b, c, d = radii if len(radii) == 4 else radii * 4
    return (_arc(x0 + a, y0 + a, a, 180, 270) + _arc(x1 - b, y0 + b, b, 270, 360) + _arc(x1 - c, y1 - c, c, 0, 90)
            + _arc(x0 + d, y1 - d, d, 90, 180))


class _Picture:

    def __init__(self, *shapes, area=None):
        self.x, self.y, right, bottom = area or self._around(shapes[0][1])
        self.w, self.h = right - self.x, bottom - self.y
        self.image = Image.new("RGBA", (round(self.w * FINE), round(self.h * FINE)), shapes[0][0] + "00")
        k = FINE * SMOOTH
        for colour, outlines in shapes:
            x0, y0, x1, y1 = self._around(outlines)
            mask = Image.new("L", (round((x1 - x0) * k), round((y1 - y0) * k)))
            pen = ImageDraw.Draw(mask)
            for outline in outlines:
                pen.polygon([((x - x0) * k, (y - y0) * k) for x, y in outline], fill=255)
            self.image.paste(colour if len(colour) == 9 else colour + "ff", (round((x0 - self.x) * FINE), round((y0 - self.y) * FINE)), mask.reduce(SMOOTH))

    @staticmethod
    def _around(outlines):
        (x0, x1), (y0, y1) = ((min(p[i] for o in outlines for p in o), max(p[i] for o in outlines for p in o)) for i in (0, 1))
        return math.floor(x0 * FINE) / FINE, math.floor(y0 * FINE) / FINE, math.ceil(x1 * FINE + .01) / FINE, math.ceil(y1 * FINE + .01) / FINE


def _shape(name, inset=0.0):
    if name in SHOULDERS:
        (x, y), w, h = SHOULDERS[name], 90 - inset, 26 - inset
        return [_rounded(x - w, y - h, x + w, y + h, h)]
    if name in FACES:
        return [_circle(*FACES[name], 36 - inset)]
    if name == "dpad":
        return _cross(*DPAD, 84 - inset, 28 - inset, 12 - inset / 2)
    x, y = SMALL[name]
    if name == "+":
        return _cross(x, y, 28 - inset, 13 - inset, 6 - inset / 2)
    if name == "-":
        return [_rounded(x - 28 + inset, y - 13 + inset, x + 28 - inset, y + 13 - inset, 6 - inset / 2)]
    if name == "home":
        return [_circle(x, y, 23 - inset)]
    return [_rounded(x - 21 + inset, y - 21 + inset, x + 21 - inset, y + 21 - inset, 8 - inset / 2)]


def _well(side, octagon, inset=0.0):
    x, y = STICKS[side]
    if not octagon:
        return [_circle(x, y, RING - inset)]
    r = 12
    out = GATE - r / math.cos(math.radians(22.5))
    return [[p for a in range(0, 360, 45) for p in _arc(x + out * math.cos(math.radians(a)), y + out * math.sin(math.radians(a)),
                                                        r - inset, a - 22.5, a + 22.5)]]


def _cross(x, y, end, half, r):
    return [_rounded(x - half, y - end, x + half, y + end, r), _rounded(x - end, y - half, x + end, y + half, r)]


def _filled(name):
    if name in ARMS:
        (x, y), (dx, dy), end, half = DPAD, ARMS[name], 84 - LINE / 2, 28 - LINE / 2
        return [[(x + dx * px - dy * py, y + dy * px + dx * py) for px, py in _rounded(28 - LINE, -half, end, half, 0, 11, 11, 0)]]
    return _shape(name, LINE / 2)


def make(seed, style=STYLE):
    octagon, big = "gate" in style, "cap" in style
    r, travel = (50, 29 if octagon else 32) if big else (22, 56)
    el, images = ET.Element("skin", name="Material", author="", type="switch"), {}

    def add(kind, look, file, picture, target="", **more):
        images[f"{look} {file}"] = picture.image
        ET.SubElement(el, kind, image=f"{look} {file}", target=target or look, x=str(picture.x), y=str(picture.y),
                      width=str(picture.w), height=str(picture.h), **more)

    def background(name, line, inside):
        images[name] = _Picture(*(shape for outer, inner in outlines for shape in ((line, outer), (inside, inner))),
                                area=(0, 0, *SIZE)).image
        ET.SubElement(el, "background", name=name, image=name)

    single = (*SHOULDERS, *FACES, *SMALL)
    outlines = [(_shape(name), _shape(name, LINE)) for name in (*single, "dpad")]
    outlines += [(_well(side, octagon), _well(side, octagon, LINE)) for side in STICKS]
    for look in ("Dark", "Light"):
        line, inside = scheme(seed, look == "Dark")
        clear = look + CLEAR
        background(look, line, inside)
        for name in (*single, *ARMS):
            add("button", look, name, _Picture((line, _filled(name))), f"{look};{clear}", name=name)
        for side, (x, y) in STICKS.items():
            whole, hole = (line, [_circle(x, y, r)]), (inside, [_circle(x, y, r - LINE)])
            usual, clicked = (_Picture(whole, hole), _Picture(whole)) if big else (_Picture(whole), _Picture((inside, whole[1])))
            if not big:
                add("button", look, side + "s", _Picture((line, _well(side, octagon, LINE / 2))), f"{look};{clear}", name=side + "s")
            images[f"{look} {side} clicked"] = clicked.image
            for name, cap in ((look, usual), (clear, _Picture(whole, (line + "00", hole[1])) if big else usual)):
                add("stick", name, side + " cap", cap, xname=side + "stick_x", yname=side + "stick_y", xrange=str(travel),
                    yrange=str(travel), button=side + "s", pressed=f"{look} {side} clicked")
    for look in ("Dark", "Light"):
        line, _ = scheme(seed, look == "Dark")
        background(look + CLEAR, line, line + "00")
    skin = Skin("", el)
    skin.root, skin.images, skin.native = ROOT, images, SIZE
    skin.filter = Image.HAMMING
    return skin
