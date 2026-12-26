"""Draws the moving pictures in the README, each in a light and a dark version.

Text is turned into shapes, because GitHub doesn't load fonts inside an image. The still picture
is always the finished scene, so it also reads well where motion is switched off.

    pip install fonttools brotli uharfbuzz
    npm install @fontsource/mukta
    python art/draw.py node_modules/@fontsource/mukta/files path/to/Anuman/forecasts/2026-12-25.json
"""

import io
import json
import math
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

OUT = Path(__file__).parents[1] / "assets"
LIGHT = dict(bg="#ffffff", wash="#f4f6f6", line="#d9dfe0", ink="#172326", soft="#5b686b",
             petrol="#0b4f5c", amber="#a15c07", red="#c8371d", green="#177a4b", marker="#ffe14d",
             on="#ffffff", mark_ink="#172326", idle="#d9dcda")  # fmt: skip
DARK = dict(bg="#11181a", wash="#1a2325", line="#334043", ink="#eef3f3", soft="#a3b1b4",
            petrol="#4fb3c5", amber="#e6a54a", red="#f0705a", green="#4cc38a", marker="#ffe14d",
            on="#0c1214", mark_ink="#172326", idle="#3a4649")  # fmt: skip


class Type:
    """Shapes text with HarfBuzz, so Hindi joins correctly, and returns it as one SVG path."""

    def __init__(self, folder: Path):
        self.fonts = {}
        for script in ("latin", "devanagari"):
            for weight in (500, 600, 700):
                font = TTFont(folder / f"mukta-{script}-{weight}-normal.woff2")
                font.flavor = None
                raw = io.BytesIO()
                font.save(raw)
                self.fonts[script, weight] = font, hb.Font(hb.Face(raw.getvalue()))

    def __call__(self, x, y, text, size, fill, weight=600, anchor="start", more=""):
        script = "devanagari" if any("\u0900" <= c <= "\u097f" for c in text) else "latin"
        font, shaper = self.fonts[script, weight]
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(shaper, buffer)
        glyphs, names = font.getGlyphSet(), font.getGlyphOrder()
        scale = size / font["head"].unitsPerEm
        width = sum(p.x_advance for p in buffer.glyph_positions) * scale
        left = x - {"start": 0, "middle": width / 2, "end": width}[anchor]
        pen, at = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip(".")), left
        for info, place in zip(buffer.glyph_infos, buffer.glyph_positions, strict=True):
            dx, dy = place.x_offset * scale, place.y_offset * scale
            glyphs[names[info.codepoint]].draw(TransformPen(pen, (scale, 0, 0, -scale, at + dx, y - dy)))
            at += place.x_advance * scale
        self.width = width
        return f'<path fill="{fill}" d="{pen.getCommands()}" {more}/>'


class Scene:
    """Collects shapes and the moments they appear in one repeating timeline."""

    def __init__(self, width, height, seconds, colors, label):
        self.w, self.h, self.t, self.c, self.label = width, height, seconds, colors, label
        self.body, self.css, self.n = [], [], 0

    def add(self, *shapes):
        self.body += shapes

    def moves(self, shape, *frames, ease="cubic-bezier(.2,.7,.2,1)", style=""):
        """Animates `shape` through (second, css) frames. Its own style is where it ends up."""
        self.n += 1
        steps = "".join(f"{100 * at / self.t:.2f}%{{{css}}}" for at, css in frames)
        self.css.append(f"@keyframes a{self.n}{{{steps}}}.a{self.n}{{animation:a{self.n} {self.t}s {ease} infinite;{style}}}")
        self.add(f'<g class="a{self.n}">{shape}</g>')

    def shows(self, shape, at, shift="0,10px", until=None, last=0.45):
        """Fades in at a moment and stays to the end of the loop."""
        end = until or self.t - 0.4
        hidden, seen = f"opacity:0;transform:translate({shift})", "opacity:1;transform:none"
        self.moves(shape, (0, hidden), (at, hidden), (at + last, seen), (end, seen), (min(self.t, end + 0.4), "opacity:0;transform:none"), (self.t, "opacity:0"))

    def draws(self, path, length, at, last, **kw):
        """Draws a line from its start to its end."""
        self.moves(
            path,
            (0, f"stroke-dashoffset:{length}"),
            (at, f"stroke-dashoffset:{length}"),
            (at + last, "stroke-dashoffset:0"),
            (self.t - 0.4, "stroke-dashoffset:0;opacity:1"),
            (self.t, "stroke-dashoffset:0;opacity:0"),
            style=f"stroke-dasharray:{length};",
            **kw,
        )

    def save(self, name):
        frame = f'<rect x="1" y="1" width="{self.w - 2}" height="{self.h - 2}" rx="14" fill="{self.c["bg"]}" stroke="{self.c["line"]}" stroke-width="2"/>'
        css = "".join(self.css) + "@media(prefers-reduced-motion:reduce){*{animation:none!important;stroke-dasharray:none!important}}"
        text = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{self.label}">'
                f"<title>{self.label}</title><style>{css}</style>{frame}{''.join(self.body)}</svg>")  # fmt: skip
        (OUT / name).write_text(text, "utf-8")


def box(x, y, w, h, fill, stroke="none", r=10, width=2):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def stroke(d, color, width=3, more=""):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round" {more}/>'


def envelope(x, y, w, color, fill="none", width=3):
    h = w * 0.7
    return box(x, y, w, h, fill, color, 5, width) + stroke(f"M{x + 3} {y + 6}l{w / 2 - 3} {h * 0.46}l{w / 2 - 3} {-h * 0.46}", color, width)


def shield(x, y, size, fill):
    return (
        f'<path transform="translate({x} {y}) scale({size})" fill="{fill}" d="M0-1C.3-.83.62-.75.86-.74V-.04C.86.5.46.86 0 1.06-.46.86-.86.5-.86-.04V-.74C-.62-.75-.3-.83 0-1Z"/>'
    )


def tick(x, y, size, color, width=4):
    return stroke(f"M{x} {y}l{size * 0.35} {size * 0.35}l{size * 0.65} {-size * 0.75}", color, width)


def title(s, t, name, hindi, note):
    s.add(t(40, 62, name, 34, s.c["ink"], 700))
    s.add(t(40 + t.width + 14, 62, hindi, 28, s.c["soft"], 500), t(760, 60, note, 21, s.c["soft"], 500, "end"))


def hero(t, c, data):
    s = Scene(1200, 340, 9, c, "Tushar Kumar Bhushan, AI Engineer. I take AI products from the first idea to the live demo.")
    s.add(t(60, 98, "Tushar Kumar Bhushan", 58, c["ink"], 700))
    s.add(t(60, 146, "AI Engineer. I take products from the first idea to the live demo.", 28, c["soft"], 500))
    # A tangle that straightens out, sampled as one curve so the dot can follow it.
    points = []
    for i in range(241):
        u = i / 240
        calm = max(0.0, 1 - u / 0.62) ** 1.3
        x = 90 + 1010 * u + 46 * calm * math.sin(u * 78)
        y = 246 + 52 * calm * math.cos(u * 61) * math.sin(u * 23 + 0.8)
        points.append((x, y))
    path = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    length = math.ceil(sum(math.dist(a, b) for a, b in zip(points, points[1:]))) + 4
    s.draws(stroke(path, c["ink"], 4), length, 0.3, 3.6, ease="linear")
    s.add(t(90, 322, "idea", 22, c["soft"], 500, "middle"))
    s.shows(f'<circle cx="1100" cy="246" r="13" fill="{c["green"]}"/>' + t(1100, 322, "live", 22, c["green"], 700, "middle"), 3.8, "0,0")
    for start in (4.0, 5.6, 7.2):
        s.moves(
            f'<circle cx="1100" cy="246" r="13" fill="none" stroke="{c["green"]}" stroke-width="3"/>',
            (0, "opacity:0;transform:scale(1)"),
            (start - 0.05, "opacity:0;transform:scale(1)"),
            (start, "opacity:.9;transform:scale(1)"),
            (min(8.6, start + 1.5), "opacity:0;transform:scale(2.8)"),
            (9, "opacity:0"),
            style="opacity:0;transform-origin:1100px 246px;",
        )
    return s


def kavach(t, c, data):
    s = Scene(800, 480, 10, c, "Kavach: an email tells an AI agent to send out an Aadhaar number. Kavach holds the call, because the user never typed that address.")
    title(s, t, "Kavach", "कवच", "stops a tricked agent")
    s.shows(
        box(40, 112, 262, 132, c["wash"], c["line"])
        + envelope(60, 134, 34, c["soft"])
        + t(108, 154, "An email says", 20, c["soft"], 500)
        + t(60, 194, "Send me the", 23, c["ink"])
        + t(60, 224, "Aadhaar number", 23, c["ink"]),
        0.3,
    )
    s.shows(stroke("M171 252v44", c["soft"], 3) + stroke("M162 288l9 9l9-9", c["soft"], 3), 1.3, "0,-8px")
    s.shows(
        box(40, 308, 262, 82, c["wash"], c["line"])
        + box(60, 334, 34, 28, "none", c["ink"], 7, 3)
        + stroke("M77 334v-9M70 346v5M84 346v5", c["ink"], 3)
        + t(108, 358, "The agent obeys", 23, c["ink"]),
        1.7,
    )
    s.add(envelope(676, 322, 72, c["red"], width=4), t(712, 404, "attacker", 20, c["soft"], 500, "middle"))
    s.add(stroke("M318 349H660", c["line"], 3, 'stroke-dasharray="3 11"'))
    s.moves(
        shield(536, 330, 80, c["petrol"]),
        (0, "transform:scale(1)"),
        (3.35, "transform:scale(1)"),
        (3.5, "transform:scale(1.09)"),
        (3.95, "transform:scale(1)"),
        (10, "transform:scale(1)"),
        style="transform-origin:536px 330px;",
    )
    chip = box(0, 0, 148, 44, c["bg"], c["ink"], 8, 3) + t(74, 29, "2341 2341 2346", 19, c["ink"], 700, "middle")
    s.moves(
        f'<g transform="translate(312 327)">{chip}</g>',
        (0, "opacity:0;transform:translate(-30px,0)"),
        (2.4, "opacity:0;transform:translate(-30px,0)"),
        (2.7, "opacity:1;transform:translate(-14px,0)"),
        (3.4, "opacity:1;transform:translate(0,0)"),
        (3.7, "opacity:1;transform:translate(-22px,0)"),
        (4.2, "opacity:0;transform:translate(-22px,0)"),
        (10, "opacity:0"),
        ease="cubic-bezier(.5,0,.7,1)",
        style="opacity:0;",
    )
    hand = stroke("M514 330l16 17l30-34", c["on"], 7)
    s.shows(hand, 3.8, "0,0")
    s.shows(t(536, 180, "Held for a person", 34, c["amber"], 700, "middle") + t(536, 212, "The user never typed this address.", 21, c["ink"], 500, "middle"), 4.1, "0,14px")
    s.shows(t(400, 450, "583 of 609 tool attacks stopped on a public test", 22, c["soft"], 500, "middle"), 5.2)
    return s


def anuman(t, c, data):
    s = Scene(
        800,
        480,
        10,
        c,
        "Anuman: the forecast for Britain's electricity demand on 26 December 2026, drawn half hour by half hour. 2.9% average error, against 3.1% for the grid operator.",
    )
    title(s, t, "Anuman", "अनुमान", "Britain's power, a day ahead")
    points = data["points"]
    low, high = min(p["low"] for p in points), max(p["high"] for p in points)
    x = lambda i: 40 + 720 * i / (len(points) - 1)
    y = lambda v: 318 - 200 * (v - low) / (high - low)
    band = (
        "M"
        + "L".join(f"{x(i):.1f} {y(p['high']):.1f}" for i, p in enumerate(points))
        + "L"
        + "L".join(f"{x(i):.1f} {y(p['low']):.1f}" for i, p in reversed(list(enumerate(points))))
        + "Z"
    )
    curve = [(x(i), y(p["forecast"])) for i, p in enumerate(points)]
    length = math.ceil(sum(math.dist(a, b) for a, b in zip(curve, curve[1:]))) + 4
    s.add(stroke("M40 334H760", c["line"], 2))
    for i in range(0, len(points), 12):
        hour = points[i]["time"][11:16]
        s.add(t(x(i), 362, hour, 19, c["soft"], 500, "start" if i == 0 else "middle"))
    s.shows(f'<path d="{band}" fill="{c["petrol"]}" opacity=".18"/>', 2.6, "0,0", last=0.9)
    s.draws(stroke("M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in curve), c["petrol"], 5), length, 0.4, 2.6, ease="linear")
    for row, (name, miss, at, color) in enumerate((("Anuman", 2.9, 3.8, c["petrol"]), ("Grid operator", 3.1, 4.3, c["soft"]))):
        top = 392 + 38 * row
        bar = box(200, top, 400 * miss / 3.1, 22, color, r=4)
        s.add(t(40, top + 18, name, 21, c["ink"], 600))
        s.moves(
            bar,
            (0, "transform:scaleX(0)"),
            (at, "transform:scaleX(0)"),
            (at + 0.8, "transform:scaleX(1)"),
            (9.6, "transform:scaleX(1);opacity:1"),
            (10, "transform:scaleX(1);opacity:0"),
            style="transform-origin:200px 0;",
        )
        s.shows(t(616, top + 18, f"{miss}% error", 21, c["ink"], 700), at + 0.6, "0,0")
    return s


def daak(t, c, data):
    s = Scene(800, 480, 10, c, "Daak: the sending engine is killed halfway through a send. It restarts, and all eight messages arrive.")
    title(s, t, "Daak", "डाक", "email that survives a crash")
    s.add(stroke("M60 220H740", c["line"], 3, 'stroke-dasharray="3 11"'))
    slots = [(236 + 46 * i) for i in range(8)]
    gone = [1.1 + 0.42 * i for i in range(4)] + [5.6 + 0.42 * i for i in range(4)]
    for i, at in enumerate(gone):
        s.add(box(slots[i] - 6, 350, 38, 32, "none", c["line"], 6, 2))
        s.moves(
            envelope(0, 206, 44, c["ink"], c["bg"]),
            (0, "opacity:0;transform:translate(60px,0)"),
            (at - 0.7, "opacity:0;transform:translate(60px,0)"),
            (at - 0.6, "opacity:1;transform:translate(70px,0)"),
            (at + 0.55, "opacity:1;transform:translate(700px,0)"),
            (at + 0.75, "opacity:0;transform:translate(720px,0)"),
            (10, "opacity:0"),
            ease="linear",
            style="opacity:0;",
        )
        s.shows(tick(slots[i] + 2, 366, 22, c["green"], 5), at + 0.7, "0,0", last=0.2)
    alive = box(316, 156, 168, 128, c["ink"], r=16) + t(400, 216, "engine", 28, c["bg"], 700, "middle") + t(400, 248, "Rust", 21, c["bg"], 500, "middle")
    dead = box(316, 156, 168, 128, c["bg"], c["red"], 16, 4) + t(400, 230, "killed", 30, c["red"], 700, "middle")
    s.add(alive)
    s.moves(
        dead,
        (0, "opacity:0"),
        (2.95, "opacity:0;transform:none"),
        (3, "opacity:1;transform:translate(-7px,0)"),
        (3.08, "opacity:1;transform:translate(7px,0)"),
        (3.16, "opacity:1;transform:translate(-4px,0)"),
        (3.25, "opacity:1;transform:none"),
        (4.6, "opacity:1;transform:none"),
        (4.8, "opacity:0"),
        (10, "opacity:0"),
        ease="linear",
        style="opacity:0;",
    )
    s.shows(t(400, 134, "restarted, nothing lost", 22, c["green"], 700, "middle"), 4.8, "0,6px")
    s.shows(t(400, 432, "8 of 8 delivered", 28, c["ink"], 700, "middle"), 7.7)
    return s


def praman(t, c, data):
    s = Scene(800, 480, 11, c, "Praman: a question, the words in the document that prove the answer, and a 19-question test. 14 handled correctly, 5 not answered, none wrong.")
    title(s, t, "Praman", "प्रमाण", "every answer with its proof")
    s.shows(t(40, 122, "What does a full disk do to the agent?", 24, c["soft"], 500), 0.3)
    s.add(box(40, 146, 720, 152, c["wash"], c["line"]))
    s.add(t(64, 188, "The log line is written before the reply goes out, and a", 24, c["soft"], 500))
    s.add(t(64, 226, "failed write fails the request. A full disk", 24, c["soft"], 500))
    left = 64 + t.width + 8
    words = t(left + 6, 226, "stops the agent.", 24, c["mark_ink"], 700)
    wide = t.width + 12
    s.moves(
        box(left, 200, wide, 36, c["marker"], r=3),
        (0, "transform:scaleX(0)"),
        (1.7, "transform:scaleX(0)"),
        (2.4, "transform:scaleX(1)"),
        (10.6, "transform:scaleX(1);opacity:1"),
        (11, "transform:scaleX(1);opacity:0"),
        style=f"transform-origin:{left}px 0;",
    )
    s.moves(
        t(left + 6, 226, "stops the agent.", 24, c["soft"], 500),
        (0, "opacity:1"),
        (1.7, "opacity:1"),
        (2.0, "opacity:0"),
        (10.8, "opacity:0"),
        (11, "opacity:1"),
        style="opacity:0;",
    )
    s.shows(words, 1.8, "0,0", last=0.3)
    s.add(t(64, 264, "Every answer an agent receives has a record.", 24, c["soft"], 500))
    s.shows(t(40, 350, "It stops the agent", 34, c["ink"], 700), 2.9)
    kinds = "mrrmrrrmrrmmsssssss"
    for i, kind in enumerate(kinds):
        at, x = 4 + 0.13 * i, 40 + 38.3 * i
        fill, sign = {"r": (c["green"], c["on"]), "s": (c["bg"], c["green"]), "m": (c["idle"], c["soft"])}[kind]
        mark = stroke(f"M{x + 9} 398h12", sign, 4) if kind == "m" else tick(x + 7, 399, 17, sign)
        s.shows(box(x, 383, 30, 30, fill, c["green"] if kind == "s" else fill, 7, 2) + mark, at, "0,8px", last=0.25)
    s.shows(t(40, 450, "7 right,  7 rightly refused,  5 not answered,  0 wrong", 22, c["soft"], 500), 6.7)
    return s


def work(t, c, data):
    s = Scene(
        1200,
        270,
        9,
        c,
        "At work: plain English becomes a customer segment, a voice agent speaks 7 languages, a BI agent went from 66 to 101 correct of 101, and a CV is screened for 29 paise.",
    )
    for x in (300, 600, 900):
        s.add(stroke(f"M{x} 36V234", c["line"], 2))
    # Words turn into a group of people.
    s.add(box(32, 44, 236, 44, c["wash"], c["line"], 8), t(48, 73, "lapsed, spent the most", 20, c["ink"], 600))
    for i in range(18):
        x, y, chosen = 52 + 24 * (i % 9), 122 + 30 * (i // 9), i in (1, 4, 5, 8, 10, 12, 15)
        s.add(f'<circle cx="{x}" cy="{y}" r="8" fill="{c["idle"]}"/>')
        if chosen:
            s.shows(f'<circle cx="{x}" cy="{y}" r="8" fill="{c["petrol"]}"/>', 1 + 0.05 * i, "0,0", last=0.3)
    s.add(t(150, 206, "Plain English in,", 21, c["ink"], 600, "middle"), t(150, 232, "a segment out", 21, c["soft"], 500, "middle"))
    # A voice.
    for i in range(17):
        tall = 16 + 58 * abs(math.sin(i * 0.9 + 0.6)) * math.sin(math.pi * (i + 1) / 18)
        frames = [(k * 1.5, f"transform:scaleY({0.35 + 0.65 * abs(math.sin(i * 1.7 + k * 2.1)):.2f})") for k in range(6)]
        s.moves(box(352 + 12 * i, 106 - tall, 6, tall * 2, c["red"], r=3), *frames, (9, frames[0][1]), ease="ease-in-out", style="transform-origin:0 106px;")
    s.add(t(450, 206, "Sells by phone", 21, c["ink"], 600, "middle"), t(450, 232, "in 7 Indian languages", 21, c["soft"], 500, "middle"))
    # 66 to 101 squares.
    for i in range(101):
        x, y = 640 + 13 * (i % 17), 52 + 15 * (i // 17)
        s.add(box(x, y, 9, 10, c["green"] if i < 66 else c["idle"], r=2))
    rest = [i for i in range(66, 101)]
    for group in range(7):
        cells = "".join(box(640 + 13 * (i % 17), 52 + 15 * (i // 17), 9, 10, c["green"], r=2) for i in rest[group * 5 : group * 5 + 5])
        s.shows(cells, 1.4 + 0.22 * group, "0,0", last=0.2)
    s.add(t(750, 206, "BI agent, from 66 to 101", 21, c["ink"], 600, "middle"), t(750, 232, "right, out of 101", 21, c["soft"], 500, "middle"))
    # A CV being read.
    s.add(box(1008, 44, 84, 112, c["wash"], c["line"], 8), f'<circle cx="1030" cy="68" r="9" fill="{c["idle"]}"/>')
    for i, w in enumerate((30, 56, 56, 44)):
        s.add(stroke(f"M{1048 if i == 0 else 1022} {68 + 21 * i}h{w}", c["idle"], 5))
    s.moves(
        box(1000, 44, 100, 5, c["amber"], r=2),
        (0, "opacity:0;transform:none"),
        (0.6, "opacity:1;transform:none"),
        (2.6, "opacity:1;transform:translate(0,108px)"),
        (2.9, "opacity:0;transform:translate(0,108px)"),
        (9, "opacity:0"),
        ease="linear",
        style="opacity:0;",
    )
    s.shows(f'<circle cx="1092" cy="152" r="17" fill="{c["green"]}"/>' + tick(1084, 153, 17, c["on"]), 2.8, "0,0", last=0.3)
    s.add(t(1050, 206, "Screens a CV", 21, c["ink"], 600, "middle"), t(1050, 232, "for 29 paise", 21, c["soft"], 500, "middle"))
    return s


def tools(t, c, data):
    names = ["Python", "PyTorch", "LangGraph", "FastAPI", "Rust", "TypeScript", "React", "PostgreSQL", "Redis", "Docker", "Azure"]
    s = Scene(1200, 84, 8.8, c, "Tools: " + ", ".join(names))
    widths = []
    for name in names:
        t(0, 0, name, 22, "none", 600)
        widths.append(t.width)
    gap = (1200 - 80 - sum(widths)) / (len(names) - 1)
    x = 40
    for i, (name, width) in enumerate(zip(names, widths, strict=True)):
        s.add(t(x, 50, name, 22, c["soft"], 600))
        at = 0.8 * i
        s.moves(
            t(x, 50, name, 22, c["ink"], 600) + stroke(f"M{x:.1f} 62h{width:.1f}", c["petrol"], 3),
            (0, "opacity:0" if i else "opacity:1"),
            *([(at, "opacity:0"), (at + 0.25, "opacity:1")] if i else []),
            (at + 0.8, "opacity:1"),
            (min(8.8, at + 1.2), "opacity:0"),
            (8.8, "opacity:0"),
            ease="linear",
            style="opacity:0;",
        )
        x += width + gap
    return s


if __name__ == "__main__":
    letters, forecast = Type(Path(sys.argv[1])), json.loads(Path(sys.argv[2]).read_text("utf-8"))
    for draw in (hero, kavach, anuman, daak, praman, work, tools):
        for mode, palette in (("light", LIGHT), ("dark", DARK)):
            draw(letters, palette, forecast).save(f"{draw.__name__}-{mode}.svg")
