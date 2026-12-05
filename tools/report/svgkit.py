"""Tiny dependency-free SVG helpers for the report (axes, line/scatter plots, arrows)."""
from __future__ import annotations

import math
from html import escape

# colour palette (colour-blind friendly)
BLUE, ORANGE, GREEN, RED, PURPLE, GREY, DARK = "#2563eb", "#ea580c", "#16a34a", "#dc2626", "#7c3aed", "#94a3b8", "#0f172a"
SERIES = [BLUE, ORANGE, GREEN, RED, PURPLE, "#0891b2", "#a16207"]


def fmt(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


class Svg:
    def __init__(self, w: float, h: float, label: str = ""):
        self.w, self.h = w, h
        self.parts: list[str] = []
        self.label = label

    def add(self, s: str) -> None:
        self.parts.append(s)

    # --- primitives -------------------------------------------------------------------------
    def line(self, x1, y1, x2, y2, stroke=DARK, sw=1.0, dash=None, marker=None, opacity=1.0):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        m = f' marker-end="url(#{marker})"' if marker else ""
        self.add(f'<line x1="{fmt(x1)}" y1="{fmt(y1)}" x2="{fmt(x2)}" y2="{fmt(y2)}" stroke="{stroke}" '
                 f'stroke-width="{sw}" opacity="{opacity}"{d}{m}/>')

    def rect(self, x, y, w, h, fill="none", stroke=DARK, sw=1.0, rx=0, dash=None, opacity=1.0):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" rx="{rx}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="{sw}" opacity="{opacity}"{d}/>')

    def circle(self, x, y, r, fill=BLUE, stroke="white", sw=1.5):
        self.add(f'<circle cx="{fmt(x)}" cy="{fmt(y)}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def text(self, x, y, s, size=12, anchor="middle", fill=DARK, weight="normal", rotate=None, italic=False):
        rot = f' transform="rotate({rotate} {fmt(x)} {fmt(y)})"' if rotate is not None else ""
        it = ' font-style="italic"' if italic else ""
        self.add(f'<text x="{fmt(x)}" y="{fmt(y)}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
                 f'font-weight="{weight}"{it}{rot}>{escape(str(s))}</text>')

    def path(self, d, stroke=DARK, sw=1.5, fill="none", dash=None):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<path d="{d}" stroke="{stroke}" stroke-width="{sw}" fill="{fill}"{da}/>')

    def dim_h(self, x1, x2, y, label, size=11, color=DARK):
        """Horizontal dimension arrow with a centred label above it."""
        self.line(x1, y, x2, y, color, 1, marker="arr")
        self.line(x2, y, x1, y, color, 1, marker="arr")
        self.line(x1, y - 4, x1, y + 4, color, 1)
        self.line(x2, y - 4, x2, y + 4, color, 1)
        self.text((x1 + x2) / 2, y - 5, label, size, fill=color)

    def dim_v(self, x, y1, y2, label, size=11, color=DARK):
        self.line(x, y1, x, y2, color, 1, marker="arr")
        self.line(x, y2, x, y1, color, 1, marker="arr")
        self.line(x - 4, y1, x + 4, y1, color, 1)
        self.line(x - 4, y2, x + 4, y2, color, 1)
        self.text(x - 6, (y1 + y2) / 2 + 4, label, size, anchor="end", fill=color)

    def render(self) -> str:
        defs = ('<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" '
                'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker>'
                '<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                '<line x1="0" y1="0" x2="0" y2="6" stroke="#94a3b8" stroke-width="2"/></pattern></defs>')
        return (f'<svg viewBox="0 0 {fmt(self.w)} {fmt(self.h)}" role="img" aria-label="{escape(self.label)}" '
                f'xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Helvetica, Arial, sans-serif">'
                f'{defs}{"".join(self.parts)}</svg>')


# ------------------------------------------------------------------------------------------ axes

def nice_ticks(lo: float, hi: float, n: int = 6) -> list[float]:
    span = hi - lo
    raw = span / max(n, 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    first = math.ceil(lo / step - 1e-9) * step
    out, v = [], first
    while v <= hi + 1e-9:
        out.append(round(v, 10))
        v += step
    return out


class Axes:
    """Plot area inside an Svg. Supports linear and log10 axes."""

    def __init__(self, svg: Svg, left, top, width, height, xlim, ylim, xlabel="", ylabel="",
                 xlog=False, ylog=False, xticks=None, yticks=None, title=""):
        self.s, self.l, self.t, self.w, self.h = svg, left, top, width, height
        self.xlim, self.ylim, self.xlog, self.ylog = xlim, ylim, xlog, ylog
        s = svg
        if title:
            s.text(left + width / 2, top - 12, title, 13, weight="bold")
        s.rect(left, top, width, height, fill="white", stroke="#cbd5e1")
        xt = xticks if xticks is not None else (self._logticks(xlim) if xlog else nice_ticks(*xlim, 7))
        yt = yticks if yticks is not None else (self._logticks(ylim) if ylog else nice_ticks(*ylim, 6))
        for v in xt:
            x = self.px(v)
            s.line(x, top, x, top + height, "#e2e8f0", 1)
            s.text(x, top + height + 15, fmt(v), 11, fill="#475569")
        for v in yt:
            y = self.py(v)
            s.line(left, y, left + width, y, "#e2e8f0", 1)
            s.text(left - 6, y + 4, fmt(v), 11, anchor="end", fill="#475569")
        if xlabel:
            s.text(left + width / 2, top + height + 34, xlabel, 12, fill="#334155")
        if ylabel:
            s.text(left - 44, top + height / 2, ylabel, 12, fill="#334155", rotate=-90)

    @staticmethod
    def _logticks(lim):
        a, b = math.floor(math.log10(lim[0])), math.ceil(math.log10(lim[1]))
        return [10.0 ** k for k in range(a, b + 1)]

    def px(self, v):
        lo, hi = self.xlim
        f = (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) if self.xlog else (v - lo) / (hi - lo)
        return self.l + f * self.w

    def py(self, v):
        lo, hi = self.ylim
        f = (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) if self.ylog else (v - lo) / (hi - lo)
        return self.t + self.h - f * self.h

    def polyline(self, pts, color=BLUE, sw=2.2, dash=None):
        d = "M" + " L".join(f"{fmt(self.px(x))},{fmt(self.py(y))}" for x, y in pts)
        self.s.path(d, color, sw, dash=dash)

    def hline(self, y, color=RED, dash="5 4", label="", sw=1.3):
        py = self.py(y)
        self.s.line(self.l, py, self.l + self.w, py, color, sw, dash=dash)
        if label:
            self.s.text(self.l + self.w - 4, py - 4, label, 11, anchor="end", fill=color)

    def vline(self, x, color=RED, dash="5 4", label="", sw=1.3):
        px = self.px(x)
        self.s.line(px, self.t, px, self.t + self.h, color, sw, dash=dash)
        if label:
            self.s.text(px + 4, self.t + 12, label, 11, anchor="start", fill=color)
