#!/usr/bin/env python3
"""Draws the pictures of the README, each for light and dark pages. Python only. Run: python3 assets/draw.py"""

from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
LOOKS = {"light": {"ink": "#1b2421", "soft": "#5a6560", "line": "#c9d0cc", "card": "#ffffff", "gold": "#e9c45c", "other": "#a9b2ad"},
         "dark": {"ink": "#eef1ef", "soft": "#a4aea9", "line": "#46514c", "card": "#1b2421", "gold": "#e9c45c", "other": "#6b7671"}}
FONT = "font-family=\"-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\""
MONO = "font-family=\"ui-monospace, 'SF Mono', Menlo, Consolas, monospace\""

STEPS = [
    ("Read", ["all of it, and list each", "fault with its case"], "check", ["what documents name and", "isn't there any more"]),
    ("Decide", ["take out, join, leave,", "or ask: one by one"], "DECISIONS.md", ["what you decided earlier,", "and for which files"]),
    ("Change it", ["small changes, each in", "all of its places"], "prove same", ["runs old against new and", "shows every difference"]),
    ("Could it tell?", ["what the probe missed", "gets a better probe"], "breaks it", ["small faults in the changed", "lines: does it notice?"]),
    ("Report", ["what is better, what is", "different, what stays"], "receipts", ["what ran, on which", "versions, with what result"]),
]


def text(x, y, words, size, color, weight=400, anchor="start", font=FONT):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}" {font}>{escape(words)}</text>'


def picture(width, height, title, parts):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{escape(title)}">'
            f"<title>{escape(title)}</title>" + "".join(parts) + "</svg>\n")


def how(look):
    wide, gap, high, parts = 178, 18, 92, []
    parts.append(text(0, 16, "The agent", 14, look["soft"], 600))
    parts.append(text(0, 172, "The program", 14, look["soft"], 600))
    for i, (step, words, command, checks) in enumerate(STEPS):
        x = i * (wide + gap)
        parts.append(f'<rect x="{x + .75}" y="28.75" width="{wide - 1.5}" height="{high}" rx="10" fill="{look["card"]}" stroke="{look["line"]}" stroke-width="1.5"/>')
        parts.append(text(x + 14, 56, step, 16, look["ink"], 650))
        parts += [text(x + 14, 78 + 18 * n, w, 12.5, look["soft"]) for n, w in enumerate(words)]
        parts.append(f'<rect x="{x}" y="184" width="{wide}" height="{high}" rx="10" fill="{look["gold"]}"/>')
        parts.append(text(x + 14, 211, command, 15, "#1b2421", 700, font=MONO))
        parts += [text(x + 14, 233 + 18 * n, w, 12.5, "#1b2421") for n, w in enumerate(checks)]
        if i:
            parts.append(f'<path d="M{x - gap + 3} 75 h{gap - 8} m-5 -4.5 l5 4.5 l-5 4.5" fill="none" stroke="{look["soft"]}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
    left, right = 2.5 * wide + 2 * gap, 3.5 * wide + 3 * gap
    parts.append(f'<path d="M{right} 122 v18 h{left - right} v-13 m-4.5 5 l4.5 -5 l4.5 5" fill="none" stroke="{look["soft"]}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
    parts.append(text((left + right) / 2, 157, "again after a correction", 12.5, look["soft"], anchor="middle"))
    return picture(5 * wide + 4 * gap, 278, "How a clean-up works: read, decide, change it, run old against new, break it on purpose, report.", parts)


def main():
    for name, look in LOOKS.items():
        (HERE / f"how-{name}.svg").write_text(how(look), "utf-8")
    print("drawn")


if __name__ == "__main__":
    main()
