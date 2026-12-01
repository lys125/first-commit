"""Rasterize one scrolling view of the running Python renderer."""

import ast
import keyword
import os
import tokenize
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


EDITOR = (0, 0, 0)
GUTTER = (5, 6, 8)
LINE_NUMBER = (32, 36, 46)
TEXT = (36, 42, 52)
OPERATOR = (31, 36, 46)
KEYWORD = (48, 37, 59)
STRING = (37, 48, 47)
NUMBER = (35, 45, 60)
CALL = (35, 48, 64)
CLASS = (44, 40, 61)
COMMENT = (31, 38, 44)

# Keep one ordered view of the real file and fold longer implementation details.
ALGORITHMS = (
    ("", ("spectrum",), 6),
    ("", ("wing_surface",), 8),
    ("", ("flight_path",), 17),
    ("", ("flight",), 20),
    ("", ("wing_world",), 14),
    ("Butterfly", ("body_curves",), 18),
    ("Wake", ("samples",), 15),
    ("Vortex", ("positions",), 24),
    ("", ("splat",), 16),
    ("Scene", ("frame",), 12),
)


def mono_font(size):
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for filename in (windows / "consola.ttf", windows / "cour.ttf", "DejaVuSansMono.ttf",
                     "LiberationMono-Regular.ttf", "/System/Library/Fonts/Menlo.ttc"):
        try:
            return ImageFont.truetype(str(filename), size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def highlighted_spans(lines, tokens):
    spans = [[] for _ in lines]
    colors = {
        tokenize.OP: OPERATOR,
        tokenize.STRING: STRING,
        tokenize.NUMBER: NUMBER,
        tokenize.COMMENT: COMMENT,
    }
    for kind in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END"):
        if hasattr(tokenize, kind):
            colors[getattr(tokenize, kind)] = STRING
    for token, following in zip(tokens, tokens[1:]):
        color = colors.get(token.type)
        if token.type == tokenize.NAME:
            if keyword.iskeyword(token.string):
                color = KEYWORD
            elif following.string == "(":
                color = CALL
            elif token.string[:1].isupper():
                color = CLASS
        if color is None:
            continue
        first, start = token.start
        last, end = token.end
        for number in range(first, min(last, len(lines)) + 1):
            left = start if number == first else 0
            right = end if number == last else len(lines[number - 1])
            if left < right:
                spans[number - 1].append((left, right, color))
    return spans


def folded_rows(source, count):
    tree = ast.parse(source)
    classes = {node.name: node.body for node in tree.body if isinstance(node, ast.ClassDef)}
    ranges = []
    for owner, names, height in ALGORITHMS:
        body = classes.get(owner, []) if owner else tree.body
        functions = {node.name: node for node in body if isinstance(node, ast.FunctionDef)}
        node = next((functions[name] for name in names if name in functions), None)
        if node is None:
            continue
        start = node.lineno - 1
        end = min(node.end_lineno, start + height)
        if end < node.end_lineno:
            complete = [line.end_lineno for line in node.body if line.end_lineno <= end]
            if complete and complete[-1] >= start + height // 2:
                end = complete[-1]
        ranges.append((start, end))

    if not ranges:
        return list(range(count))
    rows = []
    last = max(0, min(start for start, _ in ranges) - 2)
    for start, end in sorted(ranges):
        if start > last + 2:
            rows.append(None)
            last = start
        if end > last:
            rows.extend(range(last, end))
            last = end
    rows.extend(range(last, min(count, last + 3)))
    return rows


class PythonEditor:
    def __init__(self, width, height, source_path):
        path = Path(source_path)
        with tokenize.open(path) as stream:
            source = stream.read()
            stream.seek(0)
            tokens = list(tokenize.generate_tokens(stream.readline))
        lines = source.splitlines()
        if not lines:
            raise ValueError(f"Cannot display an empty source file: {path}")
        spans = highlighted_spans(lines, tokens)
        rows = folded_rows(source, len(lines))

        unit = height / 1080
        pitch = max(1, round(29 * unit))
        font = mono_font(max(1, round(21 * unit)))
        tab_font = mono_font(max(1, round(15 * unit)))
        self.top = max(1, round(30 * unit))
        self.pitch = pitch
        self.caret_width = max(1, round(2 * unit))
        self.caret_height = max(1, round(18 * unit))
        self.viewport = height - self.top
        min_rows = (self.viewport + round(12 * 145 * unit)) // pitch + 2
        next_line = next((line + 1 for line in reversed(rows) if line is not None), 0)
        if len(rows) < min_rows:
            rows.extend((next_line + i) % len(lines) for i in range(min_rows - len(rows)))
        self.speed = (pitch * (len(rows) - 1) - self.viewport) / 12
        self.last_offset = len(rows) * pitch - self.viewport

        self.chrome = Image.new("RGB", (width, height), EDITOR)
        chrome = ImageDraw.Draw(self.chrome)
        chrome.rectangle((0, 0, width - 1, self.top - 1), fill=(9, 11, 15))
        chrome.line((0, self.top - 1, width - 1, self.top - 1), fill=(21, 25, 33))
        tab_edge = round(tab_font.getlength(path.name) + 53 * unit)
        chrome.rectangle((0, 0, tab_edge, self.top - 2), fill=(22, 25, 33))
        chrome.line((0, self.top - 2, tab_edge, self.top - 2), fill=(59, 75, 107))
        cx, cy = 17 * unit, (self.top - 1) / 2
        dot = max(1, round(2 * unit))
        chrome.rounded_rectangle((cx - 3 * unit, cy - 4 * unit, cx + 5 * unit, cy + unit),
                                 radius=dot, fill=(67, 100, 135))
        chrome.rounded_rectangle((cx - unit, cy, cx + 7 * unit, cy + 5 * unit),
                                 radius=dot, fill=(102, 91, 132))
        chrome.text((cx + 20 * unit, cy), path.name, fill=(107, 122, 146),
                    font=tab_font, anchor="lm")

        self.atlas = Image.new("RGB", (width, pitch * len(rows)), EDITOR)
        body = ImageDraw.Draw(self.atlas)
        gutter, text_x = round(65 * unit), round(82 * unit)
        body.rectangle((0, 0, gutter - 1, self.atlas.height - 1), fill=GUTTER)
        body.line((gutter, 0, gutter, self.atlas.height - 1), fill=(15, 18, 24))
        self.caret_rows = {}
        cell = font.getlength("0")
        for row, line_no in enumerate(rows):
            baseline = row * pitch + round(21 * unit)
            if line_no is None:
                self.draw_fold(body, baseline, gutter, text_x, cell, unit, font)
                continue
            line = lines[line_no]
            body.text((gutter - round(15 * unit), baseline), str(line_no + 1),
                      fill=LINE_NUMBER, anchor="rs", font=font)
            pos = 0
            for start, end, color in spans[line_no]:
                if start > pos:
                    self.draw_span(body, font, line, pos, start, text_x, baseline, cell, TEXT)
                self.draw_span(body, font, line, start, end, text_x, baseline, cell, color)
                pos = end
            if pos < len(line):
                self.draw_span(body, font, line, pos, len(line), text_x, baseline, cell, TEXT)
            caret_x = round(text_x + len(line.rstrip().expandtabs(4)) * cell)
            if line.strip() and caret_x + self.caret_width < width:
                self.caret_rows[row] = (caret_x, baseline)

    @staticmethod
    def draw_span(draw, font, line, start, end, text_x, baseline, cell, color):
        column = len(line[:start].expandtabs(4))
        segment = line[:end].expandtabs(4)[column:]
        if segment.strip():
            draw.text((text_x + column * cell, baseline), segment,
                      fill=color, anchor="ls", font=font)

    @staticmethod
    def draw_fold(draw, y, gutter, text_x, cell, unit, font):
        x = gutter - 12 * unit
        mid = y - 7 * unit
        draw.line([(x - 2 * unit, mid - 3 * unit), (x + unit, mid),
                   (x - 2 * unit, mid + 3 * unit)], fill=(58, 69, 89))
        draw.rounded_rectangle((text_x - 2 * unit, y - 15 * unit,
                                text_x + 2.1 * cell, y + unit),
                               radius=max(1, round(2 * unit)), fill=(23, 27, 36))
        draw.text((text_x + 1.5 * unit, y), "…", font=font,
                  fill=(68, 78, 99), anchor="ls")

    def frame(self, t):
        frame = self.chrome.copy()
        offset = max(0, min(round(t * self.speed), self.last_offset))
        source = self.atlas.crop((0, offset, frame.width, offset + self.viewport))
        if t % 1.16 < .60:
            caret_time = int(t / 1.16) * 1.16
            row = round((caret_time * self.speed + self.viewport * .61) / self.pitch)
            for candidate in (row, row + 1, row - 1, row + 2, row - 2):
                if candidate in self.caret_rows:
                    x, baseline = self.caret_rows[candidate]
                    y = baseline - offset
                    if self.caret_height < y < self.viewport - 1:
                        ImageDraw.Draw(source).line((x, y - self.caret_height + 2, x, y + 2),
                                                    fill=(70, 94, 126), width=self.caret_width)
                        break
        frame.paste(source, (0, self.top))
        return frame
