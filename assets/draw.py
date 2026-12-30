#!/usr/bin/env python3
"""Draws the pictures of the README, each for light and dark pages. Python only. Run: python3 assets/draw.py"""

from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
# Charcoal is the Grayy Labs colour. "with" and "alone" are the bars of the results.
CHARCOAL = "#3a3a3a"
LOOKS = {"light": {"ink": "#1f2328", "soft": "#59636e", "line": "#d1d9e0", "card": "none", "with": CHARCOAL, "other": "#7d858e", "alone": "#adb3ba"},
         "dark": {"ink": "#f0f6fc", "soft": "#9198a1", "line": "#3d444d", "card": "none", "with": "#ffffff", "other": "#8b929b", "alone": "#59616a"}}
FONT = "font-family=\"-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\""
MONO = "font-family=\"ui-monospace, 'SF Mono', Menlo, Consolas, monospace\""

STEPS = [
    ("Read", ["all of it, and list each", "fault with its case"], "check", ["what documents name and", "isn't there any more"]),
    ("Decide", ["take out, join, leave,", "or ask: one by one"], "DECISIONS.md", ["what you decided earlier,", "and for which files"]),
    ("Change it", ["small changes, each in", "all of its places"], "prove same", ["runs old against new and", "shows every difference"]),
    ("Could it tell?", ["what the probe missed", "gets a better probe"], "breaks it", ["small faults in the changed", "lines: does it notice?"]),
    ("Report", ["what is better, what is", "different, what stays"], "receipts", ["what ran, on which", "versions, with what result"]),
]

# From docs/EVALS.md: how many of how many, by Claude Code alone, Superpowers and Watchdawg. Two runs are added up.
WHO = ["Claude Code alone", "Superpowers", "Watchdawg"]
RESULTS = [
    ("Drifted copies repaired", "two runs, 6 in each", 12, [10, 7, 12]),
    ("Hidden errors brought to light", "two runs, 5 in each", 10, [0, 0, 10]),
    ("Unused code removed", "two runs, 8 in each", 16, [10, 10, 11]),
    ("Problems found in code reviews", "eight real changes", 98, [33, 37, 38]),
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
        parts.append(f'<rect x="{x}" y="184" width="{wide}" height="{high}" rx="10" fill="{CHARCOAL}" stroke="#5a5a5a"/>')
        parts.append(text(x + 14, 211, command, 15, "#ffffff", 700, font=MONO))
        parts += [text(x + 14, 233 + 18 * n, w, 12.5, "#c8c8c8") for n, w in enumerate(checks)]
        if i:
            parts.append(f'<path d="M{x - gap + 3} 75 h{gap - 8} m-5 -4.5 l5 4.5 l-5 4.5" fill="none" stroke="{look["soft"]}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
    left, right = 2.5 * wide + 2 * gap, 3.5 * wide + 3 * gap
    parts.append(f'<path d="M{right} 122 v18 h{left - right} v-13 m-4.5 5 l4.5 -5 l4.5 5" fill="none" stroke="{look["soft"]}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
    parts.append(text((left + right) / 2, 157, "again after a correction", 12.5, look["soft"], anchor="middle"))
    return picture(5 * wide + 4 * gap, 278, "How a clean-up works: read, decide, change it, run old against new, break it on purpose, report.", parts)


def results(look):
    left, plot, parts = 250, 530, []
    fills = [look["alone"], look["other"], look["with"]]
    x = left
    for who, fill in zip(WHO, fills):
        parts.append(f'<rect x="{x}" y="6" width="12" height="12" rx="3" fill="{fill}"/>')
        parts.append(text(x + 19, 17, who, 13, look["ink"]))
        x += 47 + 7 * len(who)
    y = 44
    for title, note, of, counts in RESULTS:
        parts.append(text(left - 16, y + 25, title, 14, look["ink"], 600, "end"))
        parts.append(text(left - 16, y + 44, note, 12, look["soft"], anchor="end"))
        for i, (count, fill) in enumerate(zip(counts, fills)):
            top, wide = y + 20 * i, max(plot * count / of, 4)
            parts.append(f'<rect x="{left}" y="{top}" width="{wide:.1f}" height="16" rx="3" fill="{fill}"/>')
            best = i == len(counts) - 1
            parts.append(text(left + wide + 8, top + 12.5, f"{count} of {of}", 12.5, look["ink" if best else "soft"], 600 if best else 400))
        y += 84
    return picture(880, y - 22, "What Claude Code alone, Superpowers and Watchdawg repaired and found.", parts)


# Real output of "watchdawg prove same" on the two functions in the README, for three ways to clean them up.
SESSION = [
    ("say", "Merged, and kept the >"),
    ("ask", "watchdawg prove same --run 'python3 probe.py'"),
    ("bad", "DIFFERENT  python3 probe.py"),
    ("old", "  -cart [99, 95, 96]"),
    ("new", "  +cart [99, 100, 96]"),
    ("say", "Merged, and kept the >="),
    ("ask", "watchdawg prove same --run 'python3 probe.py'"),
    ("bad", "DIFFERENT  python3 probe.py"),
    ("old", "  -invoice [99, 100, 96]"),
    ("new", "  +invoice [99, 95, 96]"),
    ("say", "Shared the sum, and kept both rules"),
    ("ask", "watchdawg prove same --run 'python3 probe.py'"),
    ("good", "SAME  python3 probe.py"),
    ("old", "  And it can tell: it noticed 12 of 12 faults"),
    ("old", "  that were put into the changed lines."),
]


def session():
    """A console in which the lines light up one after the other. Dim lines can be read too, so it also works where pictures don't move."""
    parts, y, wait = [], 74, 0.4
    parts.append("<style>@media (prefers-reduced-motion:no-preference){.l{animation:s .3s backwards}}@keyframes s{from{opacity:.45}}</style>")
    parts.append(f'<rect width="880" height="470" rx="14" fill="{CHARCOAL}"/><path d="M0 40V14A14 14 0 0 1 14 0H866A14 14 0 0 1 880 14V40Z" fill="#2a2a2a"/>')
    parts += [f'<circle cx="{x}" cy="20" r="5.5" fill="#5c5c5c"/>' for x in (24, 44, 64)]
    for kind, words in SESSION:
        if kind == "say":
            y += 12 if y > 74 else 0
            wait += 0.9 if y > 74 else 0
        color, weight = {"say": ("#b4b4b4", 400), "ask": ("#ffffff", 400), "bad": ("#ffffff", 700), "good": ("#ffffff", 700), "old": ("#c8c8c8", 400), "new": ("#ffffff", 700)}[kind]
        line = {"say": "# ", "ask": "$ "}.get(kind, "") + words
        wait += {"ask": 0.7, "bad": 0.9, "good": 0.9}.get(kind, 0.25)
        parts.append(f'<g class="l" style="animation-delay:{wait:.2f}s"><text x="28" y="{y}" font-size="16" fill="{color}" font-weight="{weight}" xml:space="preserve" {MONO}>{escape(line)}</text></g>')
        y += 25
    return picture(880, 470, "Watchdawg compares three ways to clean up two functions. Two are different, and one is the same.", parts)


PICTURES = {"how": how, "results": results}


def main():
    (HERE / "session.svg").write_text(session(), "utf-8")
    for name, look in LOOKS.items():
        for picture_name, draw in PICTURES.items():
            (HERE / f"{picture_name}-{name}.svg").write_text(draw(look), "utf-8")
    print("drawn")


if __name__ == "__main__":
    main()
