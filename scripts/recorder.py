"""Records a terminal session using only the Python standard library.

It captures what the program prints, what the person types, and when. It writes:
  .cast  the untouched timing, playable with asciinema
  .svg   an animated replay that GitHub can show in a README
  .txt   a plain transcript

Long pauses are shortened in the .svg only.
"""

import builtins
import html
import json
import re
import sys
import time

COLUMNS = 92
ROWS = 32
MAX_PAUSE = 3.0  # seconds, in the .svg
END_HOLD = 8.0
CHAR_WIDTH, LINE_HEIGHT, MARGIN, HEADER = 8.4, 19, 18, 40
STYLE = re.compile(r"\033\[([0-9;]*)m")
CLASSES = {"1": "b", "2": "d", "31": "r", "32": "g", "33": "y", "36": "c"}


class Recorder:
    """Use as a context manager around the code to record."""

    def __init__(self):
        self.events = []  # (seconds, text)

    def __enter__(self):
        self.start, self.started_at = time.monotonic(), int(time.time())
        self.stdout, self.input = sys.stdout, builtins.input
        sys.stdout, builtins.input = self, self._read
        return self

    def __exit__(self, *error):
        sys.stdout, builtins.input = self.stdout, self.input

    def _add(self, text):
        if text:
            self.events.append((time.monotonic() - self.start, text))

    def write(self, text):
        self._add(text)
        return self.stdout.write(text)

    def __getattr__(self, name):  # flush, isatty, encoding and so on
        return getattr(self.stdout, name)

    def _read(self, prompt=""):
        self._add(prompt)
        sys.stdout = self.stdout  # lets the real terminal handle editing keys
        try:
            answer = self.input(prompt)
        finally:
            sys.stdout = self
        self._add("".join(c for c in answer if c.isprintable()) + "\n")
        return answer

    # --- Output -------------------------------------------------------------
    def transcript(self):
        return STYLE.sub("", "".join(text for _, text in self.events))

    def cast(self, title):
        header = {"version": 2, "width": COLUMNS, "height": ROWS, "timestamp": self.started_at, "title": title}
        lines = [json.dumps(header)]
        for seconds, text in self.events:
            lines.append(json.dumps([round(seconds, 3), "o", text.replace("\n", "\r\n")]))
        return "\n".join(lines) + "\n"

    def _frames(self):
        """Group events printed together, and shorten long pauses."""
        frames, clock, previous = [], 0.0, 0.0
        for seconds, text in self.events:
            gap = seconds - previous
            previous = seconds
            if frames and gap < 0.05:
                frames[-1][1] += text
            else:
                clock += min(gap, MAX_PAUSE)
                frames.append([clock, text])
        return frames

    def svg(self, title):
        frames = self._frames()
        rows, spans, bottoms, css_class = 1, [], [], ""
        column = 0
        for number, (_, text) in enumerate(frames):
            for index, part in enumerate(STYLE.split(text)):
                if index % 2:  # a style code
                    codes = part.split(";")
                    css_class = "" if part in ("", "0") else " ".join(CLASSES.get(c, "") for c in codes)
                    continue
                for piece in re.findall(r"\n|[^\n]+", part):
                    if piece == "\n":
                        rows, column = rows + 1, 0
                        continue
                    while piece:
                        if column == COLUMNS:
                            rows, column = rows + 1, 0
                        chunk, piece = piece[: COLUMNS - column], piece[COLUMNS - column :]
                        spans.append((number, rows - 1, column, css_class, chunk))
                        column += len(chunk)
            bottoms.append(rows)
        total = (frames[-1][0] if frames else 0) + END_HOLD
        width = COLUMNS * CHAR_WIDTH + 2 * MARGIN
        height = ROWS * LINE_HEIGHT + HEADER + MARGIN

        def offset(bottom):
            return -max(0, bottom - ROWS) * LINE_HEIGHT

        css, scroll = [], []
        for number, (when, _) in enumerate(frames):
            percent = 100 * when / total
            scroll.append(f"{percent:.3f}%{{transform:translateY({offset(bottoms[number])}px)}}")
            if percent > 0:
                css.append(
                    f"@keyframes f{number}{{0%{{opacity:0}}{percent:.3f}%,100%{{opacity:1}}}}"
                    f".f{number}{{animation:f{number} {total:.2f}s step-end infinite}}"
                )
        body = []
        for number, row, column, css_class, text in spans:
            lead = len(text) - len(text.lstrip(" "))
            text = text.strip(" ")
            if not text:
                continue
            x = MARGIN + (column + lead) * CHAR_WIDTH
            y = HEADER + (row + 1) * LINE_HEIGHT - 5
            body.append(
                f'<text class="f{number} {css_class}" x="{x:.1f}" y="{y}" '
                f'textLength="{len(text) * CHAR_WIDTH:.1f}">{html.escape(text)}</text>'
            )
        final = offset(bottoms[-1] if bottoms else 0)
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height}" role="img" aria-label="{html.escape(title, quote=True)}">
<style>
text{{font:14px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;fill:#d7dde5;white-space:pre}}
.b{{font-weight:700}}.d{{fill:#8b96a5}}.r{{fill:#ff8f87}}.g{{fill:#7ddb8f}}.y{{fill:#f2c55c}}.c{{fill:#7cc7f5}}
.t{{fill:#aeb8c4;font-size:13px}}
.scroll{{transform:translateY({final}px);animation:scroll {total:.2f}s step-end infinite}}
@keyframes scroll{{{''.join(scroll)}100%{{transform:translateY({final}px)}}}}
{''.join(css)}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<rect width="100%" height="100%" rx="10" fill="#12161c"/>
<text class="t" x="{MARGIN}" y="24">{html.escape(title)}</text>
<line x1="0" x2="100%" y1="35" y2="35" stroke="#2a323d"/>
<clipPath id="v"><rect x="0" y="{HEADER}" width="100%" height="{ROWS * LINE_HEIGHT + 4}"/></clipPath>
<g clip-path="url(#v)"><g class="scroll">
{chr(10).join(body)}
</g></g>
</svg>
"""
