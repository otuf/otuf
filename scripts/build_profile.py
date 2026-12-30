#!/usr/bin/env python3
"""Generate the animated SVG panels used by README.md.

GitHub strips CSS and JavaScript from READMEs, so every section of the profile
is an SVG image that carries its own layout and motion. Text is converted to
outlines because README images cannot load web fonts.

Usage:
    python3 -m venv .venv && .venv/bin/pip install uharfbuzz
    .venv/bin/python scripts/build_profile.py

Edit the CONTENT section below, run the script, and the files in assets/ are
rewritten. If you change any wording, also update the alt text and the
plain-text section in README.md, which are written by hand.
"""

from __future__ import annotations

import math
import re
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

import uharfbuzz as hb

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONT_CACHE = Path(__file__).resolve().parent / ".fonts"

# --------------------------------------------------------------------------
# CONTENT
# --------------------------------------------------------------------------

NAME = ("ABDULLAH", "YASSINE")
# Fully vocalized. The shadda and dagger alif of "الله" are part of the font's
# ligature, so they are not typed here. Alifs and long vowels take no mark.
NAME_ARABIC = "عَبْدُاللهِ يَاسِينُ"

MARQUEE = ["Python", "TypeScript", "Kotlin", "C#", ".NET", "React", "NestJS",
           "PostgreSQL", "Docker", "Azure", "AWS", "PyTorch"]

STATEMENT = ("I build things end to end, from backend APIs and infrastructure "
             "to mobile frontends and the occasional ML model.")
LANGUAGES = ["العربية", "Français", "English"]
ABOUT_NOTES = ["I care a lot about building products for Arabic-speaking markets.",
               "Off the keyboard, you’ll find me playing soccer."]

PROJECT = {
    "name": "HALALIFY",
    "status": "In development",
    "text": ("Tells you whether a food product is Halal, Haram or Doubtful from "
             "its barcode, names the ingredient behind the verdict, and explains why."),
    "stack": "Python, Django, PostgreSQL, Docker",
    "verdicts": [("Water", "Halal"), ("Natural flavors", "Doubtful"),
                 ("Pork gelatin", "Haram")],
}

JOBS = [
    {"org": "Cognizant", "dates": "Aug 2026 – Present", "place": "Englewood, CO",
     "role": "Healthcare Analyst (Software Engineer)",
     "text": ("Build C#/.NET backend services for enterprise healthcare software, "
              "automate build and deployment workflows on Azure across dev, test, and "
              "production, and write T-SQL against large-scale healthcare datasets."),
     "stack": "C#, .NET, Azure, SQL Server"},
    {"org": "7D-Imaging", "dates": "Oct 2025 – Apr 2026", "place": "",
     "role": "Software Engineer Intern, Backend Lead",
     "text": ("Led the backend of ROW-PRO, an Android rowing-analytics app. Built the "
              "Kotlin data layer and a sensor pipeline feeding a YOLO pose-estimation model."),
     "stack": "Kotlin, Express, SQLite, Android"},
]
SCHOOLS = [
    {"org": "Georgia Tech", "dates": "In progress", "role": "M.S. Computer Science"},
    {"org": "CU Boulder", "dates": "Graduated", "role": "B.S. Computer Science"},
]

STACK = [
    ("Languages", ["Python", "TypeScript", "JavaScript", "Kotlin", "Java", "C#",
                   "Swift", "C++", "C"]),
    ("Frontend", ["React", "Vue", "Tailwind CSS"]),
    ("Backend & data", ["Node.js", "NestJS", "Express", "Django", ".NET", "PostgreSQL",
                        "SQL Server", "MySQL", "MongoDB", "Redis"]),
    ("Infra & DevOps", ["AWS", "Azure", "Docker", "Kubernetes", "GitHub Actions"]),
    ("ML / AI", ["PyTorch", "Hugging Face", "scikit-learn", "Pandas"]),
]

CLOSING = ("HIRING", "INTERNS?")
CLOSING_NOTE = ("I’m looking for a software engineering internship: "
                "backend, full-stack or ML-adjacent.")
LINKS = [("email", "Email", "abdullah.m.yassine@gmail.com"),
         ("linkedin", "LinkedIn", "in/abdullahyassine")]

# --------------------------------------------------------------------------
# DESIGN TOKENS
# --------------------------------------------------------------------------

INK = "#0c0c0d"
PAPER = "#f3f3f0"
HOT = "#ff4b1f"
MUTED_ON_INK = "#96969a"
MUTED_ON_PAPER = "#5f5f63"
RULE_ON_INK = "#2c2c30"
RULE_ON_PAPER = "#cfcfca"

# Canvas widths. Desktop is close to GitHub's README column, so units are
# roughly equal to CSS pixels. Mobile is close to a phone's README column.
DESKTOP, MOBILE = 860, 400

FONT_URLS = {
    "archivo": "https://raw.githubusercontent.com/google/fonts/main/ofl/archivo/"
               "Archivo%5Bwdth%2Cwght%5D.ttf",
    "alexandria": "https://raw.githubusercontent.com/google/fonts/main/ofl/alexandria/"
                  "Alexandria%5Bwght%5D.ttf",
}

# A style is (font key, weight, width). Archivo's width axis runs from 62 to 125.
BLACK = ("archivo", 850, 125)
BOLD = ("archivo", 650, 112)
TEXT = ("archivo", 430, 100)
STRONG = ("archivo", 620, 100)
ARABIC = ("alexandria", 600, None)

# Code 128 bar/space run lengths for values 0-105. The stop pattern is separate.
CODE128 = """212222 222122 222221 121223 121322 131222 122213 122312 132212 221213
221312 231212 112232 122132 122231 113222 123122 123221 223211 221132 221231 213212
223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 111323
131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123
113321 133121 313121 211331 231131 213113 213311 213131 311123 311321 331121 312113
312311 332111 314111 221411 431111 111224 111422 121124 121421 141122 141221 112214
112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142
121241 114212 124112 124211 411212 421112 421211 212141 214121 412121 111143 111341
131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 211232""".split()
CODE128_STOP = "2331112"

_faces: dict[str, hb.Face] = {}
_fonts: dict[tuple, hb.Font] = {}


# --------------------------------------------------------------------------
# TEXT ENGINE
# --------------------------------------------------------------------------

def num(value: float, digits: int = 1) -> str:
    """Format a number compactly for SVG output.

    Args:
        value: The number to format.
        digits: Maximum decimal places to keep.

    Returns:
        The number as a string without trailing zeros.
    """
    text = f"{value:.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def get_font(style: tuple) -> hb.Font:
    """Return a HarfBuzz font for a style, downloading the font file if needed.

    Args:
        style: A (font key, weight, width) tuple. Width may be None.

    Returns:
        A cached font with its variation axes set.
    """
    if style in _fonts:
        return _fonts[style]
    key, weight, width = style
    if key not in _faces:
        path = FONT_CACHE / f"{key.capitalize()}.ttf"
        if not path.exists():
            FONT_CACHE.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(FONT_URLS[key], path)
        _faces[key] = hb.Face(hb.Blob.from_file_path(str(path)))
    font = hb.Font(_faces[key])
    axes = {"wght": weight}
    if width is not None:
        axes["wdth"] = width
    font.set_variations(axes)
    _fonts[style] = font
    return font


def shape(text: str, style: tuple) -> list[tuple[int, float, float, float]]:
    """Shape text so kerning and Arabic letter joining are correct.

    Args:
        text: The text to shape.
        style: The style tuple to shape with.

    Returns:
        A list of (glyph id, x offset, y offset, advance) in font units, in
        visual left-to-right order.
    """
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(get_font(style), buffer)
    return [(info.codepoint, pos.x_offset, pos.y_offset, pos.x_advance)
            for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions)]


def outline(gid: int, style: tuple, scale: float = 1, dx: float = 0, dy: float = 0,
            flip: int = 1, digits: int = 0) -> str:
    """Return a glyph's outline as SVG path data.

    Args:
        gid: The glyph id.
        style: The style tuple.
        scale: Multiplier from font units to output units.
        dx: Horizontal offset added after scaling.
        dy: Vertical offset added after scaling.
        flip: Use -1 to flip the y axis for direct use in SVG space.
        digits: Decimal places to keep.

    Returns:
        SVG path data.
    """
    out: list[str] = []

    def emit(command: str, *points: float) -> None:
        """Append one path command, converting its points to output space.

        Args:
            command: The SVG path command letter.
            points: Alternating x and y values in font units.

        Returns:
            None.
        """
        values = [num(p * scale + dx if i % 2 == 0 else p * scale * flip + dy, digits)
                  for i, p in enumerate(points)]
        out.append(command + " ".join(values))

    funcs = hb.DrawFuncs()
    funcs.set_move_to_func(lambda x, y, _: emit("M", x, y))
    funcs.set_line_to_func(lambda x, y, _: emit("L", x, y))
    funcs.set_quadratic_to_func(lambda a, b, x, y, _: emit("Q", a, b, x, y))
    funcs.set_cubic_to_func(lambda a, b, c, d, x, y, _: emit("C", a, b, c, d, x, y))
    funcs.set_close_path_func(lambda _: out.append("Z"))
    get_font(style).draw_glyph(gid, funcs, None)
    return "".join(out)


def measure(text: str, size: float, style: tuple, track: float = 0) -> float:
    """Measure the width of a line of text.

    Args:
        text: The text to measure.
        size: Font size in output units.
        style: The style tuple.
        track: Extra letter spacing in ems.

    Returns:
        The width in output units.
    """
    return sum(g[3] + track * 1000 for g in shape(text, style)) * size / 1000


def fit(text: str, width: float, style: tuple, track: float = 0) -> float:
    """Find the font size at which text exactly fills a width.

    Args:
        text: The text to fit.
        width: Target width in output units.
        style: The style tuple.
        track: Extra letter spacing in ems.

    Returns:
        The font size.
    """
    return width / measure(text, 1, style, track)


def wrap(text: str, size: float, style: tuple, width: float) -> list[str]:
    """Break text into lines that fit a width, avoiding a one-word last line.

    Args:
        text: The text to wrap.
        size: Font size in output units.
        style: The style tuple.
        width: Maximum line width.

    Returns:
        The wrapped lines.
    """
    def greedy(limit: float) -> list[str]:
        """Fill each line up to a limit.

        Args:
            limit: Maximum line width.

        Returns:
            The wrapped lines.
        """
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if line and measure(trial, size, style) > limit:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + [line]

    lines = greedy(width)
    # Narrow the measure slightly until the last line is no longer an orphan.
    limit = width
    while len(lines) > 1 and " " not in lines[-1] and limit > width * 0.75:
        limit -= width * 0.02
        candidate = greedy(limit)
        if len(candidate) > len(lines):
            break
        lines = candidate
    return lines


# --------------------------------------------------------------------------
# PANEL
# --------------------------------------------------------------------------

class Panel:
    """An SVG canvas that stores each glyph once and reuses it."""

    def __init__(self, width: float, background: str, title: str) -> None:
        """Create an empty panel.

        Args:
            width: Canvas width.
            background: Background color.
            title: Accessible title stored in the SVG.

        Returns:
            None.
        """
        self.width = width
        self.background = background
        self.title = title
        self.margin = 28 if width > MOBILE else 18
        self.body: list[str] = []
        self.defs: list[str] = []
        self.css: list[str] = []
        self.glyphs: dict[tuple, str] = {}

    @property
    def inner(self) -> float:
        """Return the width between the left and right margins.

        Returns:
            The usable content width.
        """
        return self.width - 2 * self.margin

    def add(self, markup: str) -> None:
        """Append raw SVG markup.

        Args:
            markup: The markup to append.

        Returns:
            None.
        """
        self.body.append(markup)

    def text(self, text: str, x: float, y: float, size: float, style: tuple,
             fill: str | None, anchor: str = "start", track: float = 0,
             attrs: str = "") -> float:
        """Draw one line of outlined text.

        Args:
            text: The text to draw.
            x: Anchor x position.
            y: Baseline y position.
            size: Font size.
            style: The style tuple.
            fill: Fill color, or None to inherit from a parent group or CSS.
            anchor: "start", "middle" or "end".
            track: Extra letter spacing in ems.
            attrs: Extra attributes for the group element.

        Returns:
            The width of the drawn text.
        """
        width = measure(text, size, style, track)
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        cursor, uses = 0.0, []
        for gid, dx, dy, advance in shape(text, style):
            key = (gid, style)
            if key not in self.glyphs:
                path = outline(gid, style)
                self.glyphs[key] = f"g{len(self.glyphs)}" if path else ""
                if path:
                    self.defs.append(f'<path id="{self.glyphs[key]}" d="{path}"/>')
            if self.glyphs[key]:
                offset = f' y="{num(dy, 0)}"' if dy else ""
                uses.append(f'<use href="#{self.glyphs[key]}" x="{num(cursor + dx, 0)}"{offset}/>')
            cursor += advance + track * 1000
        scale = num(size / 1000, 5)
        color = f' fill="{fill}"' if fill else ""
        # The transform sits on an inner group so CSS animations on the outer
        # group cannot overwrite the position.
        self.add(f'<g{color} {attrs}><g transform="translate({num(x)} {num(y)}) '
                 f'scale({scale} -{scale})">{"".join(uses)}</g></g>')
        return width

    def para(self, text: str, x: float, y: float, size: float, style: tuple,
             fill: str, width: float, leading: float = 1.45) -> float:
        """Draw wrapped text.

        Args:
            text: The text to draw.
            x: Left edge.
            y: Baseline of the first line.
            size: Font size.
            style: The style tuple.
            fill: Fill color.
            width: Maximum line width.
            leading: Line height as a multiple of the font size.

        Returns:
            The baseline of the last line.
        """
        lines = wrap(text, size, style, width)
        for i, line in enumerate(lines):
            self.text(line, x, y + i * size * leading, size, style, fill)
        return y + (len(lines) - 1) * size * leading

    def rule(self, y: float, color: str, x: float | None = None) -> None:
        """Draw a horizontal hairline to the right margin.

        Args:
            y: Vertical position.
            color: Line color.
            x: Left edge. Defaults to the left margin.

        Returns:
            None.
        """
        x = self.margin if x is None else x
        self.add(f'<path d="M{num(x)} {num(y)}H{num(self.width - self.margin)}" '
                 f'stroke="{color}"/>')

    def arrow(self, x: float, y: float, size: float, color: str, attrs: str = "",
              weight: float = 0.13) -> None:
        """Draw a north-east arrow whose bottom-left corner is at (x, y).

        Args:
            x: Left edge.
            y: Bottom edge.
            size: Width and height.
            color: Stroke color.
            attrs: Extra attributes for the group element.
            weight: Stroke width as a fraction of the size.

        Returns:
            None.
        """
        self.add(f'<g {attrs}><path d="M{num(x)} {num(y)}l{num(size)} {num(-size)}'
                 f'm{num(-size * .82)} 0h{num(size * .82)}v{num(size * .82)}" fill="none" '
                 f'stroke="{color}" stroke-width="{num(size * weight, 2)}"/></g>')

    def save(self, name: str, height: float) -> None:
        """Write the panel to assets/.

        Args:
            name: File name without the extension.
            height: Final canvas height.

        Returns:
            None.
        """
        w, h = num(self.width), num(height)
        # SMIL animation ignores CSS, so animated letters (.mo) are swapped for
        # a still copy (.st) when the visitor prefers reduced motion.
        css = (".st{display:none}" + "".join(self.css) +
               "@media(prefers-reduced-motion:reduce){*{animation:none!important}"
               ".mo{display:none}.st{display:inline}}")
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
               f'width="{w}" height="{h}" role="img"><title>{escape(self.title)}</title>'
               f'<style>{css}</style><defs>{"".join(self.defs)}</defs>'
               f'<rect width="{w}" height="{h}" fill="{self.background}"/>'
               f'{"".join(self.body)}</svg>\n')
        path = ASSETS / f"{name}.svg"
        path.write_text(svg, encoding="utf-8")
        print(f"{path.name:24} {w}x{h}  {len(svg) / 1024:.0f} KB")


# --------------------------------------------------------------------------
# KINETIC TYPE
# --------------------------------------------------------------------------
#
# Archivo is a variable font, so one letter can be drawn at any width and its
# outline always has the same points. That makes outlines safe to interpolate.
# A wave travels along the word: the letter at its center is wide and heavy
# while the rest compress. For every keyframe we solve for a shared base width
# so that the word always fills the same line exactly, edge to edge.

def letter_style(amount: float) -> tuple:
    """Map an expansion amount to a font style.

    Args:
        amount: 0 for fully condensed, 1 for fully expanded.

    Returns:
        A style tuple. Values are rounded so that fonts can be cached.
    """
    amount = max(0.0, min(1.0, amount))
    return ("archivo", round(640 + 250 * amount), round(62 + 63 * amount, 2))


def wave_frame(word: str, size: float, width: float, center: float,
               base: float | None = None) -> tuple[list[tuple], float]:
    """Lay out one keyframe of the wave.

    Args:
        word: The word to lay out.
        size: Font size.
        width: Width the ink must fill. Ignored when base is given.
        center: Index of the letter at the crest of the wave.
        base: Fixed base amount, or None to solve for the width.

    Returns:
        A list of (glyph id, style, x) and the total ink width.
    """
    n = len(word)

    def layout(level: float) -> tuple[list[tuple], float]:
        """Place every letter for a given base amount.

        Args:
            level: Base expansion shared by all letters.

        Returns:
            Placed letters and the total ink width.
        """
        x, placed, ink_right = 0.0, [], 0.0
        for i, char in enumerate(word):
            # Distance wraps around so the loop has no visible restart.
            distance = min((i - center) % n, (center - i) % n)
            style = letter_style(level + 0.95 * math.exp(-(distance / 0.95) ** 2))
            font = get_font(style)
            gid = font.get_nominal_glyph(ord(char))
            extents = font.get_glyph_extents(gid)
            scale = size / 1000
            if i == 0:
                x = -extents.x_bearing * scale  # Align the ink, not the side bearing.
            placed.append((gid, style, x))
            ink_right = x + (extents.x_bearing + extents.width) * scale
            x += (font.get_glyph_h_advance(gid) + 8) * scale
        return placed, ink_right

    if base is not None:
        return layout(base)
    low, high = -1.0, 1.0
    for _ in range(22):
        middle = (low + high) / 2
        if layout(middle)[1] < width:
            low = middle
        else:
            high = middle
    return layout(low)


def wave_size(words: tuple[str, ...], width: float) -> float:
    """Find the largest size at which every word fits during the whole wave.

    Args:
        words: Words that share one size.
        width: Available width.

    Returns:
        The font size.
    """
    widest = max(wave_frame(word, 1000, 0, i, base=0.0)[1]
                 for word in words for i in range(len(word)))
    return width / widest * 1000


def kinetic(panel: Panel, word: str, x: float, y: float, size: float, width: float,
            fill: str, reverse: bool = False, step: float = 1.5, begin: float = 0) -> None:
    """Draw a word whose letters stretch in a travelling wave.

    Args:
        panel: The panel to draw on.
        word: The word to draw.
        x: Left ink edge.
        y: Baseline.
        size: Font size.
        width: Width the word always fills.
        fill: Fill color.
        reverse: Whether the wave travels right to left.
        step: Seconds the wave spends on each letter.
        begin: Seconds before the wave starts.

    Returns:
        None.
    """
    n = len(word)
    order = list(range(n))
    if reverse:
        order = [n - 1 - i for i in order]
    frames = [wave_frame(word, size, width, c)[0] for c in order + order[:1]]
    splines = ";".join([".6 0 .2 1"] * n)
    moving, still = [], []
    for i in range(n):
        shapes = [outline(gid, style, size / 1000, x + left, y, -1, 1)
                  for gid, style, left in (frame[i] for frame in frames)]
        # Interpolation only works if every outline uses the same commands.
        assert len({"".join(c for c in s if c.isalpha()) for s in shapes}) == 1, word[i]
        still.append(f'<path d="{shapes[0]}"/>')
        moving.append(f'<path d="{shapes[0]}"><animate attributeName="d" dur="{num(n * step)}s" '
                      f'begin="{num(begin)}s" repeatCount="indefinite" calcMode="spline" '
                      f'keySplines="{splines}" values="{";".join(shapes)}"/></path>')
    panel.add(f'<g class="mo" fill="{fill}">{"".join(moving)}</g>'
              f'<g class="st" fill="{fill}">{"".join(still)}</g>')


# --------------------------------------------------------------------------
# ARABIC CALLIGRAPHY
# --------------------------------------------------------------------------
#
# The harakat are drawn as pen strokes instead of filled outlines, so each one
# can be written and unwritten along its path. The strokes follow the center
# lines of Alexandria's own marks, in font units with y pointing up. Each entry
# starts where a pen would and is matched to a mark's code point.

HARAKAT = {
    0x064E: "M281 599H0",  # Fatha
    0x0650: "M281 -51H0",  # Kasra
    0x0652: "M110 650A77.5 77.5 0 1 1 110 495A77.5 77.5 0 1 1 110 650",  # Sukun
    0x064F: ("M238 560Q169 580 169 627Q169 690 231 690Q285 690 285 629"  # Damma
             "Q285 565 219 531Q178 511 127 511Q75 511 10 531"),
}
SHADDA = ("M960 985Q978 943 978 908Q978 826 915 826Q855 826 855 888V953V888"
          "Q855 826 795 826Q731 826 731 908Q731 943 749 985")
DAGGER_ALIF = "M855 1214V1029"
HARAKAT_WEIGHT = 66  # Stroke width of the font's marks, in font units.


def split_name(text: str) -> tuple[str, list[tuple], list[tuple], float]:
    """Separate a vocalized word into letters, dots and marks.

    Args:
        text: Arabic text with harakat.

    Returns:
        The letter outlines as one path, the letter dots as (x, y, path), the
        marks as (x, y, stroke, is_above) and the total width. Everything is in
        font units. Dots and marks are sorted in reading order, right to left.
    """
    font = get_font(ARABIC)
    strokes = {font.get_nominal_glyph(code): (code, d) for code, d in HARAKAT.items()}
    letters, dots, marks, cursor = [], [], [], 0.0
    for gid, dx, dy, advance in shape(text, ARABIC):
        if gid in strokes:
            code, d = strokes[gid]
            marks.append((cursor + dx, dy, d, code != 0x0650))
            continue
        for contour in re.findall(r"M[^M]+", outline(gid, ARABIC, 1, cursor)):
            values = [float(v) for v in re.findall(r"-?[\d.]+", contour)]
            xs, ys = values[::2], values[1::2]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if min(ys) > 760:
                # Only the ligature's own shadda and dagger alif sit this high.
                # They are redrawn as strokes below.
                continue
            if w < 200 and abs(w - h) < 12:
                dots.append((sum(xs) / len(xs), sum(ys) / len(ys), contour))
            else:
                letters.append(contour)
        if gid == font.get_nominal_glyph(0xFDF2):
            marks.append((cursor, 0, SHADDA, True))
            marks.append((cursor - 1, 0, DAGGER_ALIF, True))
        cursor += advance
    # Sort by the horizontal center of each stroke.
    def center(mark: tuple) -> float:
        """Return the x position of a mark's starting point.

        Args:
            mark: A mark tuple.

        Returns:
            The x position in font units.
        """
        return mark[0] + float(re.match(r"M(\d+)", mark[2]).group(1))

    marks.sort(key=center, reverse=True)
    dots.sort(reverse=True)
    return "".join(letters), dots, marks, cursor


def calligraphy(p: Panel, text: str, right: float, baseline: float, size: float,
                begin: float) -> None:
    """Draw an Arabic name whose harakat are written and lifted off in a loop.

    A band of light crosses the letters from right to left. As it passes, each
    letter's dots hop aside and its mark is written stroke by stroke. After a
    pause the pen runs through every stroke again and takes it away.

    Args:
        p: The panel to draw on.
        text: Arabic text with harakat.
        right: Right edge.
        baseline: Baseline y position.
        size: Font size.
        begin: Seconds before the first stroke.

    Returns:
        None.
    """
    letters, dots, marks, width = split_name(text)
    scale = size / 1000
    loop, travel = 9.0, 1.7  # Seconds for one cycle and for one crossing.

    def delay(x: float) -> str:
        """Return the delay at which the light reaches a position.

        Args:
            x: Horizontal position in font units.

        Returns:
            Seconds as a string.
        """
        return num(begin + (1 - x / width) * travel, 2)

    # The resting state (no animation) shows every mark, which is what visitors
    # who prefer reduced motion see. Offsets slightly over 1 hide the end caps.
    p.css.append(
        "@keyframes pen{0%{stroke-dashoffset:1.03;animation-timing-function:cubic-bezier(.65,0,.15,1)}"
        "11%,60%{stroke-dashoffset:0;animation-timing-function:cubic-bezier(.7,0,.3,1)}"
        "69%,100%{stroke-dashoffset:-1.03}}"
        + "".join(
            f"@keyframes {name}{{0%{{transform:translateY({-far}px);"
            f"animation-timing-function:cubic-bezier(.16,1.25,.3,1)}}"
            f"13%,58%{{transform:none;animation-timing-function:cubic-bezier(.7,0,.6,1)}}"
            f"69%,100%{{transform:translateY({far}px)}}}}"
            for name, far in (("above", 150), ("below", -150)))
        + "@keyframes hop{0%,11%,58%,69%,100%{transform:none;animation-timing-function:"
          "cubic-bezier(.3,0,.2,1)}4%,62%{transform:translateY(var(--h));"
          "animation-timing-function:cubic-bezier(.4,0,.2,1)}}"
        f"@keyframes glow{{0%,58%{{transform:none;animation-timing-function:cubic-bezier(.4,0,.6,1)}}"
        f"26%,84%,100%{{transform:translateX({num(-width - 1600, 0)}px)}}"
        f"26.01%,57.99%{{transform:translateX({num(-width - 1600, 0)}px);animation-timing-function:step-end}}}}"
        f".h{{fill:none;stroke:{HOT};stroke-width:{HARAKAT_WEIGHT};stroke-dasharray:1.03 2}}"
        f".ab{{animation:pen {num(loop)}s infinite both,above {num(loop)}s infinite both}}"
        f".be{{animation:pen {num(loop)}s infinite both,below {num(loop)}s infinite both}}"
        f".d{{animation:hop {num(loop)}s infinite both}}"
        f".gl{{animation:glow {num(loop)}s {num(begin - .35, 2)}s infinite both}}")
    p.defs.append(f'<clipPath id="ar"><path d="{letters}"/></clipPath>'
                  f'<linearGradient id="gg"><stop stop-color="{HOT}" stop-opacity="0"/>'
                  f'<stop offset=".5" stop-color="{HOT}"/>'
                  f'<stop offset="1" stop-color="{HOT}" stop-opacity="0"/></linearGradient>')
    p.add(f'<g transform="translate({num(right - width * scale)} {num(baseline)}) '
          f'scale({num(scale, 5)} -{num(scale, 5)})"><path d="{letters}" fill="{PAPER}"/>'
          f'<g clip-path="url(#ar)"><rect class="gl" x="{num(width, 0)}" y="-400" width="1600" '
          f'height="1400" fill="url(#gg)"/></g>')
    for x, y, contour in dots:
        p.add(f'<path class="d" style="--h:{70 if y > 200 else -70}px;animation-delay:{delay(x)}s" '
              f'd="{contour}" fill="{PAPER}"/>')
    for x, y, stroke, above in marks:
        start = x + float(re.match(r"M(\d+)", stroke).group(1))
        # The dagger alif is written right after the shadda it stands on.
        wait = num(float(delay(start)) + (.22 if stroke == DAGGER_ALIF else 0), 2)
        p.add(f'<g transform="translate({num(x, 0)} {num(y, 0)})"><path class="h {"ab" if above else "be"}" '
              f'style="animation-delay:{wait}s" pathLength="1" d="{stroke}"/></g>')
    p.add("</g>")


# --------------------------------------------------------------------------
# SECTIONS
# --------------------------------------------------------------------------

def suffix(width: int) -> str:
    """Return the file name suffix for a canvas width.

    Args:
        width: DESKTOP or MOBILE.

    Returns:
        "" for desktop or "-mobile" for mobile.
    """
    return "" if width == DESKTOP else "-mobile"


def heading(p: Panel, number: str, label: str, color: str, accent: str) -> None:
    """Draw a section's number and label.

    Args:
        p: The panel to draw on.
        number: Section number, such as "01".
        label: Section name.
        color: Label color.
        accent: Number color.

    Returns:
        None.
    """
    used = p.text(f"({number})", p.margin, 44, 17, STRONG, accent)
    p.text(label, p.margin + used + 9, 44, 17, STRONG, color)


def build_hero(width: int) -> None:
    """Build the opening panel with the kinetic name.

    Args:
        width: Canvas width.

    Returns:
        None.
    """
    p = Panel(width, INK, "Abdullah Yassine, software engineer")
    big = width == DESKTOP
    m = p.margin
    p.css.append("@keyframes up{from{transform:translateY(105%)}to{transform:none}}"
                 "@keyframes fade{from{opacity:0}to{opacity:1}}"
                 "@keyframes pulse{50%{opacity:.25}}"
                 ".r{transform-box:fill-box;animation:up 1.1s cubic-bezier(.16,1,.3,1) both}"
                 ".f{animation:fade .9s ease-out .9s both}"
                 ".p{animation:pulse 2.4s ease-in-out infinite}")
    small = 17 if big else 15
    p.add('<g class="f">')
    p.text("Denver, CO", m, 44, small, STRONG, PAPER)
    status = p.text("Open to SWE internships", width - m, 44, small, STRONG, PAPER, "end")
    p.add(f'<circle class="p" cx="{num(width - m - status - 13)}" cy="{num(44 - small * .34)}" '
          f'r="5" fill="{HOT}"/></g>')

    size = wave_size(NAME, p.inner)
    cap = size * 0.686
    y = 44 + (46 if big else 34) + cap
    for i, word in enumerate(NAME):
        # Each word slides up from behind its own mask.
        p.defs.append(f'<clipPath id="c{i}"><rect x="0" y="{num(y - cap - 6)}" width="{width}" '
                      f'height="{num(cap + 12)}"/></clipPath>')
        p.add(f'<g clip-path="url(#c{i})"><g class="r" style="animation-delay:{num(.1 + i * .14, 2)}s">')
        kinetic(p, word, m, y, size, p.inner, PAPER if i == 0 else HOT, bool(i), begin=1.6)
        p.add("</g></g>")
        y += cap + (18 if big else 11)
    y -= (18 if big else 11) + cap

    p.add('<g class="f">')
    if big:
        ar_width = 476
        ar_size = ar_width / measure(NAME_ARABIC, 1, ARABIC)
        baseline = y + 42 + ar_size * 1.21
        calligraphy(p, NAME_ARABIC, width - m, baseline, ar_size, 1.6)
        low = baseline + ar_size * 0.29
        p.text("Software engineer", m, low - 101, 24, STRONG, PAPER)
        p.text("Backend, full-stack and ML", m, low - 73, 17, TEXT, MUTED_ON_INK)
        p.text("M.S. Computer Science", m, low - 28, 24, STRONG, PAPER)
        p.text("Georgia Tech, in progress", m, low, 17, TEXT, MUTED_ON_INK)
        height = low + 36
    else:
        ar_size = p.inner / measure(NAME_ARABIC, 1, ARABIC)
        baseline = y + 24 + ar_size * 1.21
        calligraphy(p, NAME_ARABIC, width - m, baseline, ar_size, 1.6)
        base = baseline + ar_size * 0.29 + 46
        p.text("Software engineer", m, base, 19, STRONG, PAPER)
        p.text("Backend, full-stack, ML", m, base + 23, 15, TEXT, MUTED_ON_INK)
        p.text("M.S. Computer Science", m, base + 62, 19, STRONG, PAPER)
        p.text("Georgia Tech, in progress", m, base + 85, 15, TEXT, MUTED_ON_INK)
        height = base + 113
    p.add("</g>")
    p.save("hero" + suffix(width), height)


def build_marquee(width: int) -> None:
    """Build the scrolling technology strip.

    Args:
        width: Canvas width.

    Returns:
        None.
    """
    p = Panel(width, HOT, "Main technologies: " + ", ".join(MARQUEE))
    size = 30 if width == DESKTOP else 23
    height = size * 2.1
    baseline = height / 2 + size * 0.343
    gap = size * 0.75
    x = 0.0
    start = len(p.body)
    for item in MARQUEE:
        x += p.text(item, x, baseline, size, BLACK, INK) + gap
        p.add(f'<path d="M{num(x)} {num(baseline)}l{num(size * .3)} {num(-size * .686)}" '
              f'stroke="{INK}" stroke-width="{num(size * .11)}"/>')
        x += size * 0.3 + gap
    strip = "".join(p.body[start:])
    del p.body[start:]
    p.defs.append(f'<g id="s">{strip}</g>')
    # Two copies move by exactly one strip length, so the loop has no seam.
    p.css.append(f"@keyframes go{{to{{transform:translateX(-{num(x)}px)}}}}"
                 f".go{{animation:go {num(x / 48)}s linear infinite}}")
    p.add(f'<g class="go"><use href="#s"/><use href="#s" x="{num(x)}"/></g>')
    p.save("marquee" + suffix(width), height)


def build_about(width: int) -> None:
    """Build the introduction with the three spoken languages.

    Args:
        width: Canvas width.

    Returns:
        None.
    """
    p = Panel(width, INK, "About: " + STATEMENT)
    big = width == DESKTOP
    m = p.margin
    heading(p, "01", "About", PAPER, HOT)
    y = p.para(STATEMENT, m, 112 if big else 92, 40 if big else 26,
               ("archivo", 560, 106), PAPER, p.inner, 1.16)
    # Each language takes a third of the loop as the highlighted one. The
    # resting color stays readable, so the panel is complete at any moment.
    p.css.append(f"@keyframes say{{0%,30%{{fill:{HOT}}}36%,94%{{fill:{PAPER}}}100%{{fill:{HOT}}}}}"
                 f".l{{fill:{PAPER};animation:say 9s ease-in-out infinite}}")
    y += 44 if big else 34
    p.rule(y, RULE_ON_INK)
    if big:
        y += 72
        spots = [(m, "start"), (width / 2, "middle"), (width - m, "end")]
        for i, (word, (x, anchor)) in enumerate(zip(LANGUAGES, spots)):
            style = ARABIC if i == 0 else ("archivo", 700, 112)
            p.text(word, x, y, 54, style, None, anchor,
                   attrs=f'class="l" style="animation-delay:{i * 3 - 9}s"')
        y += 46
        p.rule(y, RULE_ON_INK)
        p.para(ABOUT_NOTES[0], m, y + 40, 18, TEXT, MUTED_ON_INK, 350)
        y = p.para(ABOUT_NOTES[1], width / 2 + 20, y + 40, 18, TEXT, MUTED_ON_INK, 350)
        height = y + 44
    else:
        for i, word in enumerate(LANGUAGES):
            y += 56
            style = ARABIC if i == 0 else ("archivo", 700, 112)
            p.text(word, m, y, 44, style, None,
                   attrs=f'class="l" style="animation-delay:{i * 3 - 9}s"')
        y += 32
        p.rule(y, RULE_ON_INK)
        y = p.para(ABOUT_NOTES[0], m, y + 34, 16, TEXT, MUTED_ON_INK, p.inner)
        y = p.para(ABOUT_NOTES[1], m, y + 34, 16, TEXT, MUTED_ON_INK, p.inner)
        height = y + 30
    p.save("about" + suffix(width), height)


def barcode(text: str) -> tuple[list[tuple[int, int]], int]:
    """Encode text as a real, scannable Code 128-B barcode.

    Args:
        text: Printable ASCII text.

    Returns:
        A list of (x, width) bars in modules and the total module count.

    Example:
        bars, total = barcode("HALALIFY")
    """
    values = [104] + [ord(c) - 32 for c in text]
    checksum = (104 + sum(i * v for i, v in enumerate(values) if i)) % 103
    runs = "".join(CODE128[v] for v in values + [checksum]) + CODE128_STOP
    bars, x = [], 0
    for i, run in enumerate(runs):
        if i % 2 == 0:
            bars.append((x, int(run)))
        x += int(run)
    return bars, x


def build_work(width: int) -> None:
    """Build the Halalify feature with its barcode scan.

    Args:
        width: Canvas width.

    Returns:
        None.
    """
    p = Panel(width, PAPER, f"Selected work: Halalify. {PROJECT['text']}")
    big = width == DESKTOP
    m = p.margin
    heading(p, "02", "Selected work", INK, "#c93204")
    p.text(PROJECT["status"], width - m, 44, 17, STRONG, MUTED_ON_PAPER, "end")
    # Fit the ink rather than the advance widths, so both edges meet the margins.
    first, last = (get_font(BLACK).get_glyph_extents(g[0]) for g in
                   (shape(PROJECT["name"], BLACK)[0], shape(PROJECT["name"], BLACK)[-1]))
    last_advance = shape(PROJECT["name"], BLACK)[-1][3]
    left_gap = first.x_bearing / 1000
    right_gap = (last_advance - last.x_bearing - last.width) / 1000 + 0.006
    size = p.inner / (measure(PROJECT["name"], 1, BLACK, 0.006) - left_gap - right_gap)
    y = (74 if big else 66) + size * 0.686
    p.text(PROJECT["name"], m - left_gap * size, y, size, BLACK, INK, track=0.006)

    top = y + (44 if big else 28)
    code_x, code_w = (440, width - m - 440) if big else (m, p.inner)
    code_h = 112 if big else 92
    bars, modules = barcode(PROJECT["name"])
    unit = code_w / modules
    path = "".join(f"M{num(code_x + x * unit, 2)} {num(top)}h{num(w * unit, 2)}v{code_h}"
                   f"h-{num(w * unit, 2)}z" for x, w in bars)
    p.add(f'<path d="{path}" fill="{INK}"/>')

    # One 8 s loop: the beam sweeps the code, then each verdict row is flagged.
    p.css.append(
        f"@keyframes scan{{0%{{transform:none;opacity:0}}3%{{opacity:1}}"
        f"27%{{opacity:1}}30%,100%{{transform:translateX({num(code_w)}px);opacity:0}}}}"
        "@keyframes flag{0%,3%{transform:scaleX(0);transform-origin:0 0}"
        "8%,40%{transform:scaleX(1);transform-origin:0 0}"
        "40.01%{transform:scaleX(1);transform-origin:100% 0}"
        "46%,100%{transform:scaleX(0);transform-origin:100% 0}}"
        ".scan{animation:scan 8s cubic-bezier(.5,0,.5,1) infinite;opacity:0}"
        ".flag{transform-box:fill-box;transform:scaleX(0);"
        "animation:flag 8s cubic-bezier(.16,1,.3,1) infinite}")
    p.add(f'<rect class="scan" x="{num(code_x - 2)}" y="{num(top - 10)}" width="4" '
          f'height="{code_h + 20}" fill="{HOT}"/>')

    row_h = 46 if big else 44
    row_y = top + code_h + 20
    for i, (ingredient, verdict) in enumerate(PROJECT["verdicts"]):
        p.add(f'<rect class="flag" style="animation-delay:{num(2.2 + i * .45 - 8, 2)}s" '
              f'x="{num(code_x)}" y="{num(row_y)}" width="{num(code_w)}" height="{row_h}" '
              f'fill="{HOT if verdict == "Haram" else "#dcdcd6"}"/>')
        p.rule(row_y, RULE_ON_PAPER, code_x)
        p.text(ingredient, code_x + 10, row_y + row_h / 2 + 6, 18, TEXT, INK)
        p.text(verdict, code_x + code_w - 10, row_y + row_h / 2 + 6, 18,
               ("archivo", 750, 108), INK, "end")
        row_y += row_h
    p.rule(row_y, RULE_ON_PAPER, code_x)

    p.css.append("@keyframes nudge{0%,60%,100%{transform:none}80%{transform:translate(4px,-4px)}}"
                 ".n{animation:nudge 3s ease-in-out infinite}")
    if big:
        text_y = p.para(PROJECT["text"], m, top + 16, 21, TEXT, INK, 360, 1.42)
        p.text(PROJECT["stack"], m, text_y + 42, 17, TEXT, MUTED_ON_PAPER)
        used = p.text("View the repo", m, row_y - 6, 21, STRONG, INK)
        p.arrow(m + used + 11, row_y - 6, 13, "#c93204", 'class="n"', .17)
        height = row_y + 34
    else:
        text_y = p.para(PROJECT["text"], m, row_y + 40, 18, TEXT, INK, p.inner, 1.42)
        text_y = p.para(PROJECT["stack"], m, text_y + 34, 16, TEXT, MUTED_ON_PAPER, p.inner)
        used = p.text("View the repo", m, text_y + 44, 19, STRONG, INK)
        p.arrow(m + used + 10, text_y + 44, 12, "#c93204", 'class="n"', .17)
        height = text_y + 72
    p.save("work" + suffix(width), height)


def build_experience(width: int) -> None:
    """Build the jobs and education timeline.

    Args:
        width: Canvas width.

    Returns:
        None.
    """
    p = Panel(width, INK, "Experience and education")
    big = width == DESKTOP
    m = p.margin
    heading(p, "03", "Experience", PAPER, HOT)
    line_x = 236 if big else m + 4
    x = line_x + (34 if big else 22)
    text_w = width - m - x
    top = 86
    y = top
    dots = []
    for entry in JOBS + SCHOOLS:
        job = "text" in entry
        size = (46 if job else 32) if big else (30 if job else 25)
        cap = size * 0.686
        if not big:
            p.text(entry["dates"], x, y + 11, 15, TEXT, MUTED_ON_INK)
            y += 26
        dots.append(y + cap / 2 if big else y - 20)
        p.text(entry["org"], x - size * .04, y + cap, size, ("archivo", 760, 118), PAPER)
        if big:
            p.text(entry["dates"], m, y + cap / 2 + 6, 17, STRONG, PAPER)
            if entry.get("place"):
                p.text(entry["place"], m, y + cap / 2 + 30, 16, TEXT, MUTED_ON_INK)
        y += cap + ((36 if job else 31) if big else 29)
        y = p.para(entry["role"], x, y, 19 if big else 17, STRONG, HOT if job else PAPER, text_w, 1.3)
        if job:
            y = p.para(entry["text"], x, y + (31 if big else 27), 18 if big else 16, TEXT,
                       "#cfcfcc", text_w)
            y = p.para(entry["stack"], x, y + 31, 16 if big else 15, TEXT, MUTED_ON_INK, text_w)
        y += 58 if job else 44
    bottom = y - 44
    length = bottom - top
    p.add(f'<path d="M{line_x} {top}V{num(bottom)}" stroke="{RULE_ON_INK}" stroke-width="2"/>')
    # The accent segment runs down the line, clipped so it enters and leaves cleanly.
    p.defs.append(f'<clipPath id="t"><rect x="{line_x - 2}" y="{top}" width="4" '
                  f'height="{num(length)}"/></clipPath>')
    p.css.append(f"@keyframes run{{from{{transform:translateY(-120px)}}"
                 f"to{{transform:translateY({num(length)}px)}}}}"
                 ".run{animation:run 7s cubic-bezier(.45,0,.55,1) infinite}")
    p.add(f'<g clip-path="url(#t)"><rect class="run" x="{line_x - 1}" y="{top}" width="2" '
          f'height="120" fill="{HOT}"/></g>')
    for i, dot in enumerate(dots):
        p.add(f'<circle cx="{line_x}" cy="{num(dot)}" r="5" fill="{HOT if i == 0 else PAPER}" '
              f'stroke="{INK}" stroke-width="5" paint-order="stroke"/>')
    p.save("experience" + suffix(width), bottom + 38)


def build_stack(width: int) -> None:
    """Build the full technology list, set as large type.

    Args:
        width: Canvas width.

    Returns:
        None.
    """
    p = Panel(width, INK, "Stack: " + "; ".join(f"{g}: {', '.join(i)}" for g, i in STACK))
    big = width == DESKTOP
    m = p.margin
    heading(p, "04", "Stack", PAPER, HOT)
    size, leading = (31, 43) if big else (23, 33)
    left = 236 if big else m
    style = ("archivo", 640, 108)
    total = sum(len(items) for _, items in STACK)
    loop = total * 0.4
    # A single highlight visits every item in turn.
    p.css.append(f"@keyframes hit{{0%{{fill:{HOT}}}5%,99%{{fill:{PAPER}}}100%{{fill:{HOT}}}}}"
                 f".i{{fill:{PAPER};animation:hit {num(loop)}s linear infinite}}")
    y, index = 74, 0
    for group, items in STACK:
        p.rule(y, RULE_ON_INK)
        if big:
            p.text(group, m, y + 41, 17, TEXT, MUTED_ON_INK)
            y += 43
        else:
            p.text(group, m, y + 28, 16, TEXT, MUTED_ON_INK)
            y += 62
        x = left
        for i, item in enumerate(items):
            label = item + ("," if i < len(items) - 1 else "")
            w = measure(label, size, style)
            if x > left and x + w > width - m:
                x = left
                y += leading
            p.text(label, x, y, size, style, None,
                   attrs=f'class="i" style="animation-delay:{num(index * .4 - loop, 1)}s"')
            x += w + size * 0.3
            index += 1
        y += 26 if big else 22
    p.save("stack" + suffix(width), y + 10)


def build_contact(width: int) -> None:
    """Build the closing panel.

    Args:
        width: Canvas width.

    Returns:
        None.
    """
    p = Panel(width, HOT, "Hiring interns? " + CLOSING_NOTE)
    big = width == DESKTOP
    m = p.margin
    size = wave_size(CLOSING, p.inner)
    cap = size * 0.686
    y = (36 if big else 26) + cap
    for i, word in enumerate(CLOSING):
        kinetic(p, word, m, y, size, p.inner, INK, bool(i), step=1.7)
        y += cap + (18 if big else 11)
    y -= cap + (18 if big else 11)
    y = p.para(CLOSING_NOTE, m, y + (50 if big else 40), 21 if big else 18,
               ("archivo", 540, 100), INK, p.inner, 1.35)
    p.save("contact" + suffix(width), y + (32 if big else 26))


def build_links(width: int) -> None:
    """Build the half-width link panels that sit side by side.

    Args:
        width: Canvas width of a full panel. Each link takes half.

    Returns:
        None.
    """
    big = width == DESKTOP
    for i, (name, label, detail) in enumerate(LINKS):
        p = Panel(width // 2, INK, f"{label}: {detail}")
        p.margin = m = 28 if big else 16
        p.css.append("@keyframes out{0%,55%{transform:none}70%{transform:translate(110%,-110%)}"
                     "70.01%{transform:translate(-110%,110%)}85%,100%{transform:none}}"
                     ".o{transform-box:fill-box;animation:out 4s cubic-bezier(.6,0,.2,1) infinite}")
        size = 40 if big else 25
        y = 66 if big else 44
        p.text(label, m - size * .04, y, size, ("archivo", 760, 118), PAPER)
        a = 24 if big else 15
        ax = p.width - m - a
        # The arrow leaves through the corner of its box and re-enters behind itself.
        p.defs.append(f'<clipPath id="a"><rect x="{num(ax - 3)}" y="{num(y - a - 3)}" '
                      f'width="{a + 6}" height="{a + 6}"/></clipPath>')
        p.add('<g clip-path="url(#a)">')
        p.arrow(ax, y, a, HOT, f'class="o" style="animation-delay:{num(i * .5)}s"', .15)
        p.add("</g>")
        # A half-width phone panel is too narrow for an email address on one line.
        parts = [detail] if big or "@" not in detail else detail.replace("@", " @").split()
        for j, part in enumerate(parts):
            p.text(part, m, y + (34 if big else 25) + j * 18, 17 if big else 14, TEXT, MUTED_ON_INK)
        if i:
            p.add(f'<path d="M.5 0V200" stroke="{RULE_ON_INK}"/>')
        p.save(f"link-{name}" + suffix(width), 132 if big else 104)


def main() -> None:
    """Build every panel at both sizes.

    Returns:
        None.
    """
    ASSETS.mkdir(exist_ok=True)
    for width in (DESKTOP, MOBILE):
        for build in (build_hero, build_marquee, build_about, build_work,
                      build_experience, build_stack, build_contact, build_links):
            build(width)


if __name__ == "__main__":
    main()
