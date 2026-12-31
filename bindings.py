from link import BUTTONS

RSTICK_ON = 0.5
SOURCES = ([""] + [f"btn:{n}" for n in BUTTONS] + ["trig:ZL", "trig:ZR", "axis:lx", "axis:ly", "axis:rx", "axis:ry"]
           + [f"rstick:{d}" for d in ("up", "down", "left", "right")])

LABELS = {"": "(never)", **{f"btn:{n}": {"UP": "D-pad up", "DOWN": "D-pad down", "LEFT": "D-pad left",
                                         "RIGHT": "D-pad right", "PLUS": "+", "MINUS": "-", "L3": "Left stick click",
                                         "R3": "Right stick click", "HOME": "Home", "CAPTURE": "Capture"}.get(n, n)
                            for n in BUTTONS},
          "trig:ZL": "ZL", "trig:ZR": "ZR", "axis:lx": "Left stick across", "axis:ly": "Left stick up/down",
          "axis:rx": "Right stick across", "axis:ry": "Right stick up/down",
          **{f"rstick:{d}": f"Right stick pushed {d}" for d in ("up", "down", "left", "right")}}

PADDLES = ("GL", "GR")
PADDLE_CHOICES = [f"btn:{n}" for n in ("A", "B", "X", "Y", "L", "R")] + ["trig:ZL", "trig:ZR"] + [
    f"btn:{n}" for n in ("PLUS", "MINUS", "UP", "DOWN", "LEFT", "RIGHT", "L3", "R3")]

_SHARED = {"a": "btn:A", "b": "btn:B", "x": "btn:X", "y": "btn:Y",
           "up": "btn:UP", "down": "btn:DOWN", "left": "btn:LEFT", "right": "btn:RIGHT"}
_START = {"start": "btn:PLUS", "select": "btn:MINUS"}
_STICKS = {"lstick_x": "axis:lx", "lstick_y": "axis:ly"}
DEFAULTS = {
    "n64": {**_SHARED, **_START, "z": "trig:ZL", "l": "btn:L", "r": "btn:R",
            "stick_x": "axis:lx", "stick_y": "axis:ly",
            "cup": "rstick:up", "cdown": "rstick:down", "cleft": "rstick:left", "cright": "rstick:right"},
    "gamecube": {**_SHARED, **_START, **_STICKS, "trig_l": "trig:ZL", "trig_r": "trig:ZR", "z": "btn:R",
                 "cstick_x": "axis:rx", "cstick_y": "axis:ry"},
    "classiccontroller": {**_SHARED, **_STICKS, "l": "btn:L", "r": "btn:R", "zl": "trig:ZL", "zr": "trig:ZR",
                          "minus": "btn:MINUS", "plus": "btn:PLUS", "home": "btn:HOME",
                          "rstick_x": "axis:rx", "rstick_y": "axis:ry"},
    "nes": {**_SHARED, **_START},
    "snes": {**_SHARED, **_START, "l": "btn:L", "r": "btn:R"},
    "switch": {**_SHARED, **_STICKS, "rstick_x": "axis:rx", "rstick_y": "axis:ry", "l": "btn:L", "r": "btn:R",
               "zl": "trig:ZL", "zr": "trig:ZR", "+": "btn:PLUS", "-": "btn:MINUS", "home": "btn:HOME",
               "capture": "btn:CAPTURE", "ls": "btn:L3", "rs": "btn:R3"},
    "xbox": {**_SHARED, **_STICKS, "rstick_x": "axis:rx", "rstick_y": "axis:ry", "start": "btn:PLUS", "back": "btn:MINUS",
             "guide": "btn:HOME", "l": "btn:L", "r": "btn:R", "lb": "btn:L", "rb": "btn:R", "white": "btn:L",
             "black": "btn:R", "trig_l": "trig:ZL", "trig_r": "trig:ZR", "trig_l_d": "trig:ZL", "trig_r_d": "trig:ZR",
             "l3": "btn:L3", "r3": "btn:R3"},
    "playstation": {**_STICKS, "rstick_x": "axis:rx", "rstick_y": "axis:ry",
                    "up": "btn:UP", "down": "btn:DOWN", "left": "btn:LEFT", "right": "btn:RIGHT",
                    "x": "btn:B", "circle": "btn:A", "square": "btn:Y", "triangle": "btn:X", "l1": "btn:L", "r1": "btn:R",
                    "l2": "trig:ZL", "r2": "trig:ZR", "l_trig": "trig:ZL", "r_trig": "trig:ZR",
                    "lstick": "btn:L3", "rstick": "btn:R3", "l3": "btn:L3", "r3": "btn:R3", "select": "btn:MINUS",
                    "start": "btn:PLUS", "share": "btn:MINUS", "options": "btn:PLUS", "ps": "btn:HOME"},
    "generic": {"up": "btn:UP", "down": "btn:DOWN", "left": "btn:LEFT", "right": "btn:RIGHT",
                "b0": "btn:B", "b1": "btn:A", "b2": "btn:Y", "b3": "btn:X", "b4": "btn:L", "b5": "btn:R",
                "b6": "trig:ZL", "b7": "trig:ZR", "b8": "btn:MINUS", "b9": "btn:PLUS", "b10": "btn:L3", "b11": "btn:R3",
                "b12": "btn:HOME", "b13": "btn:CAPTURE", "x": "axis:lx", "y": "axis:ly", "rx": "axis:rx", "ry": "axis:ry"},
}
SAME_AS = {"xbox360": "xbox", "pc360": "xbox", "pocket": "xbox", "playstation2": "playstation", "playstation3": "playstation",
           "playstation4": "playstation", "playstation5": "playstation", "linuxjoystick": "generic",
           "wii": "classiccontroller"}


def defaults_for(skin):
    names = skin.source_names()
    kinds = [k.strip().lower() for k in (skin.type or "").split(";")]
    kinds = [SAME_AS.get(k, k) for k in sorted(kinds, key=lambda k: k != "switch")]
    kind = next((k for k in kinds if k in DEFAULTS), kinds[0])
    if kind in DEFAULTS:
        found = dict(DEFAULTS[kind])
    else:
        found = {}
        for known in DEFAULTS.values():
            found = {**known, **found}
    if kind == "gamecube":
        for bar, click in (("trig_l", "l"), ("trig_r", "r")):
            if bar not in names:
                found[click] = found[bar]
        found.setdefault("l", "btn:L")
    elif kind == "classiccontroller":
        for bar, click in (("trig_l", "l"), ("trig_r", "r")):
            if click not in names:
                found[bar] = found[click]
    used, result = set(), {}
    for name in names:
        source = found.get(name, "")
        result[name] = "" if source in used else source
        used.add(source)
    return result


def shared_sources(mapping):
    by = {}
    for name, source in mapping.items():
        if source:
            by.setdefault(source, []).append(name)
    return {source: names for source, names in by.items() if len(names) > 1}


def press_paddles(state, paddles):
    held = state.buttons
    for paddle, source in paddles.items():
        if held & BUTTONS[paddle]:
            kind, _, name = source.partition(":")
            if kind == "btn":
                state.buttons |= BUTTONS[name]
            elif name == "ZL":
                state.zl = 1.0
            else:
                state.zr = 1.0


def resolve(source, state):
    kind, _, arg = source.partition(":")
    if kind == "btn":
        return bool(state.buttons & BUTTONS.get(arg, 0))
    if kind == "trig":
        return state.zl if arg == "ZL" else state.zr
    if kind == "axis":
        return getattr(state, arg, 0.0)
    if kind == "rstick":
        return {"up": state.ry > RSTICK_ON, "down": state.ry < -RSTICK_ON,
                "left": state.rx < -RSTICK_ON, "right": state.rx > RSTICK_ON}.get(arg, False)
    return False
