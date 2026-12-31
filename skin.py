import math
import os
import xml.etree.ElementTree as ET
from collections import Counter

from PIL import Image

MANIFEST = "skin.xml"
BUTTON_ON = 0.5
SECTION = "switch"


class SkinError(Exception):
    pass


def _num(el, attr, default=0.0):
    try:
        return float(el.get(attr, default))
    except (TypeError, ValueError):
        return float(default)


def _rel(root, raw):
    return os.path.join(root, *raw.replace("\\", "/").split("/"))


class Skin:

    def __init__(self, root, el):
        self.root = root
        self.images = {}
        self.filter = Image.LANCZOS
        self.native = None
        self.name = el.get("name") or os.path.basename(root)
        self.author = el.get("author", "")
        self.type = el.get("type", "")

        def types(e):
            return [t.strip().lower() for t in e.get("type", "").split(";")]
        parts, sections = [el], el.findall("section")
        if sections:
            self.type = SECTION if any(SECTION in types(e) for e in sections) else types(sections[0])[0]
            parts += [e for e in sections if self.type in types(e)]

        def find(kind):
            return [e for part in parts for e in part.findall(kind)]

        self.backgrounds = []
        for b in el.findall("background"):
            img = b.get("image")
            self.backgrounds.append((b.get("name") or "default",
                                     _rel(root, img) if img else None,
                                     b.get("color") or None))
        if not self.backgrounds:
            raise SkinError(f"{MANIFEST} has no <background>")

        def only_on(e):
            target, ignore = ([n.strip() for n in e.get(a, "").split(";") if n.strip()] for a in ("target", "ignore"))
            if not target and not ignore:
                return None
            return {i for i, b in enumerate(self.backgrounds) if (not target or b[0] in target) and b[0] not in ignore}

        self.buttons, self.sticks, self.analogs, self.ranges, self.details = [], [], [], [], []
        for b in find("button"):
            self.buttons.append({
                "name": b.get("name", ""), "image": _rel(root, b.get("image", "")), "on": only_on(b),
                "x": _num(b, "x"), "y": _num(b, "y"),
                "w": _num(b, "width"), "h": _num(b, "height")})
        for s in find("stick"):
            self.sticks.append({
                "xname": s.get("xname", ""), "yname": s.get("yname", ""), "on": only_on(s),
                "image": _rel(root, s.get("image", "")),
                "x": _num(s, "x"), "y": _num(s, "y"),
                "w": _num(s, "width"), "h": _num(s, "height"),
                "xrange": _num(s, "xrange", 10), "yrange": _num(s, "yrange", 10),
                "button": s.get("button", ""), "pressed": _rel(root, s.get("pressed", ""))})
        for a in find("analog"):
            self.analogs.append({
                "name": a.get("name", ""), "image": _rel(root, a.get("image", "")), "on": only_on(a),
                "x": _num(a, "x"), "y": _num(a, "y"),
                "w": _num(a, "width"), "h": _num(a, "height"),
                "direction": (a.get("direction") or "right").lower(),
                "reverse": (a.get("reverse") or "false").lower() == "true"})
        for r in find("rangebutton"):
            self.ranges.append({
                "name": r.get("name", ""), "image": _rel(root, r.get("image", "")), "on": only_on(r),
                "x": _num(r, "x"), "y": _num(r, "y"),
                "w": _num(r, "width"), "h": _num(r, "height"),
                "from": _num(r, "from", -1.0), "to": _num(r, "to", 1.0)})
        for d in find("detail"):
            self.details.append({
                "image": _rel(root, d.get("image", "")), "on": only_on(d),
                "x": _num(d, "x"), "y": _num(d, "y"),
                "w": _num(d, "width"), "h": _num(d, "height")})

    @classmethod
    def load(cls, folder):
        path = os.path.join(folder, MANIFEST)
        if not os.path.isfile(path):
            raise SkinError(f"no {MANIFEST} in {folder}")
        try:
            el = ET.parse(path).getroot()
        except ET.ParseError as e:
            raise SkinError(f"{MANIFEST} will not parse: {e}") from e
        return cls(folder, el)

    def source_names(self):
        names = [b["name"] for b in self.buttons]
        for s in self.sticks:
            names += [s["xname"], s["yname"], s["button"]]
        names += [a["name"] for a in self.analogs]
        names += [r["name"] for r in self.ranges]
        return sorted({n for n in names if n})


class Renderer:

    SNAP = 1.03

    def __init__(self, skin, background=0):
        self.skin = skin
        self.background = background
        self._raw = dict(skin.images)
        self._scaled = {}
        self._size = None
        self._base = None
        base_img = self._load(skin.backgrounds[self._bg_index()][1])
        self.native = skin.native or (base_img.size if base_img else (640, 480))
        self._buttons, self._ranges, self._analogs, self._sticks, self._details = (
            [e for e in elements if e["on"] is None or self._bg_index() in e["on"]]
            for elements in (skin.buttons, skin.ranges, skin.analogs, skin.sticks, skin.details))

    def _bg_index(self):
        n = len(self.skin.backgrounds)
        return max(0, min(n - 1, self.background))

    def fit(self, width, height):
        nw, nh = self.native
        scale = min(width / nw, height / nh)
        if 1 <= int(scale) and scale < int(scale) * self.SNAP:
            scale = int(scale)
        return max(1, round(nw * scale)), max(1, round(nh * scale))

    def _load(self, path):
        if not path:
            return None
        if path not in self._raw:
            try:
                self._raw[path] = Image.open(path).convert("RGBA")
            except Exception:
                self._raw[path] = None
        return self._raw[path]

    def _at(self, path, x, y, w, h):
        key = (path, x, y, w, h)
        if key not in self._scaled:
            img = self._load(path)
            sx, sy = self._size[0] / self.native[0], self._size[1] / self.native[1]
            left, top, width, height = self._pixels(x, y, w, h, sx, sy)
            ix, iy = img.width / w, img.height / h
            box = ((left / sx - x) * ix, (top / sy - y) * iy,
                   ((left + width) / sx - x) * ix, ((top + height) / sy - y) * iy)
            pad = max(0, math.ceil(max(-box[0], -box[1], box[2] - img.width, box[3] - img.height)))
            if pad:
                padded = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad))
                padded.paste(img, (pad, pad))
                img, box = padded, tuple(v + pad for v in box)
            self._scaled[key] = img.resize((width, height), self.skin.filter, box=box)
        return self._scaled[key]

    @staticmethod
    def _pixels(x, y, w, h, sx, sy):
        near = 1e-6
        left, top = math.floor(x * sx + near), math.floor(y * sy + near)
        return (left, top, max(1, math.ceil((x + w) * sx - near) - left), max(1, math.ceil((y + h) * sy - near) - top))

    @staticmethod
    def _whole(size):
        return max(1, int(size[0])), max(1, int(size[1]))

    def layout(self, state, size):
        tw, th = self._whole(size)
        sx, sy = tw / self.native[0], th / self.native[1]
        parts = []

        for b in self._buttons:
            if self._pressed(state.get(b["name"])):
                parts.append(self._place(b, sx, sy))

        for r in self._ranges:
            v = state.get(r["name"])
            numeric = isinstance(v, (int, float)) and not isinstance(v, bool)
            if numeric and r["from"] <= v <= r["to"]:
                parts.append(self._place(r, sx, sy))

        for a in self._analogs:
            parts.append(self._place_analog(a, state.get(a["name"], 0.0), sx, sy))

        for s in self._sticks:
            dx = float(state.get(s["xname"], 0.0) or 0.0) * s["xrange"]
            dy = float(state.get(s["yname"], 0.0) or 0.0) * s["yrange"]
            if s["button"] and self._pressed(state.get(s["button"])):
                s = {**s, "image": s["pressed"]}
            parts.append(self._place(s, sx, sy, dx, -dy))

        return [part for part in parts if part]

    def render(self, layout, size, fill="#000000"):
        tw, th = self._whole(size)
        if self._size != (tw, th):
            self._size = (tw, th)
            self._base = None
            self._scaled.clear()

        if self._base is None:
            frame = Image.new("RGBA", (tw, th), fill)
            path = self.skin.backgrounds[self._bg_index()][1]
            if self._load(path):
                frame.alpha_composite(self._at(path, 0, 0, *self.native))
            for d in self._details:
                self._paste(frame, self._place(d, tw / self.native[0], th / self.native[1]))
            self._base = frame
        frame = self._base.copy()
        for part in layout:
            self._paste(frame, part)
        return frame

    def pictures(self, size):
        base = self.render([], size, (0, 0, 0, 0))
        specs = [*self._buttons, *self._ranges, *self._analogs, *self._sticks]
        specs += [{**s, "image": s["pressed"]} for s in self._sticks if s["button"]]
        return base, {key: self._at(*key) for key in map(self._area, specs) if key}

    def changes(self, before, after):
        areas = []
        before, after = Counter(before), Counter(after)
        for part in (before - after) + (after - before):
            key, box, (x, y) = part
            w, h = (box[2] - box[0], box[3] - box[1]) if box else self._at(*key).size
            area = (max(0, x), max(0, y), min(self._size[0], x + w), min(self._size[1], y + h))
            if area[0] >= area[2] or area[1] >= area[3]:
                continue
            while hit := next((a for a in areas if self._overlap(a, area)), None):
                areas.remove(hit)
                area = (min(hit[0], area[0]), min(hit[1], area[1]), max(hit[2], area[2]), max(hit[3], area[3]))
            areas.append(area)
        return areas

    def render_area(self, layout, area):
        left, top, right, bottom = area
        tile = self._base.crop(area)
        for key, box, (x, y) in layout:
            w, h = (box[2] - box[0], box[3] - box[1]) if box else self._at(*key).size
            if self._overlap(area, (x, y, x + w, y + h)):
                self._paste(tile, (key, box, (x - left, y - top)))
        return tile

    @staticmethod
    def _overlap(a, b):
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

    @staticmethod
    def _pressed(v):
        return v >= BUTTON_ON if isinstance(v, float) else bool(v)

    def _paste(self, frame, part):
        if part is None:
            return
        key, box, (x, y) = part
        img = self._at(*key)
        left, top, right, bottom = box or (0, 0, *img.size)
        left, top, x, y = left + max(0, -x), top + max(0, -y), max(0, x), max(0, y)
        if left < right and top < bottom:
            frame.alpha_composite(img, (x, y), (left, top, right, bottom))

    def _area(self, spec):
        img = self._load(spec["image"])
        if not img or spec["w"] < 0 or spec["h"] < 0:
            return None
        return spec["image"], spec["x"], spec["y"], spec["w"] or img.width, spec["h"] or img.height

    def _place(self, spec, sx, sy, dx=0.0, dy=0.0):
        key = self._area(spec)
        if not key:
            return None
        left, top, _, _ = self._pixels(*key[1:], sx, sy)
        return key, None, (left + round(dx * sx), top + round(dy * sy))

    def _place_analog(self, spec, value, sx, sy):
        try:
            v = float(value)
        except (TypeError, ValueError):
            return None
        v = max(0.0, min(1.0, v))
        if spec["reverse"]:
            v = 1.0 - v
        key = self._area(spec)
        if v <= 0.0 or not key:
            return None
        left, top, w, h = self._pixels(*key[1:], sx, sy)
        d = spec["direction"]
        if d in ("left", "right"):
            cw = max(1, round(w * v))
            box = (w - cw, 0, w, h) if d == "left" else (0, 0, cw, h)
        else:
            ch = max(1, round(h * v))
            box = (0, h - ch, w, h) if d == "up" else (0, 0, w, ch)
        return key, box, (left + box[0], top + box[1])
