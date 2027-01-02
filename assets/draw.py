#!/usr/bin/env python3
"""Draws the pictures of the README. Those without a background of their own come for light and for dark pages. Python only. Run: python3 assets/draw.py"""

import re
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
# Charcoal is the Grayy Labs colour, and the torch is the light in the banner.
CHARCOAL, TORCH = "#3a3a3a", "#ffb627"
LOOKS = {"light": {"ink": "#1f2328", "soft": "#59636e", "line": "#d1d9e0", "card": "none"},
         "dark": {"ink": "#f0f6fc", "soft": "#9198a1", "line": "#3d444d", "card": "none"}}
FONT = "font-family=\"-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\""
MONO = "font-family=\"ui-monospace, 'SF Mono', Menlo, Consolas, monospace\""

STEPS = [
    ("Read", ["all of it, and list each", "fault with its case"], "check", ["what documents name and", "isn't there any more"]),
    ("Decide", ["take out, join, leave,", "or ask: one by one"], "DECISIONS.md", ["what you decided earlier,", "and for which files"]),
    ("Change it", ["small changes, each in", "all of its places"], "prove same", ["runs old against new and", "shows every difference"]),
    ("Could it tell?", ["what the probe missed", "gets a better probe"], "breaks it", ["small faults in the changed", "lines: does it notice?"]),
    ("Report", ["what is better, what is", "different, what stays"], "receipts", ["what ran, on which", "versions, with what result"]),
]

# From docs/EVALS.md, by Watchdawg, Superpowers and Claude Code alone. The two clean-ups of the large project are added up, and so are both kinds of real problems. Of how many: 0 where nobody knows.
WHO = ["Watchdawg", "Superpowers", "Claude Code alone"]
RESULTS = [
    ("Hidden errors brought to light", "The program says all is well, and it isn't", 10, [10, 0, 0]),
    ("Drifted copies repaired", "Code is there twice, and a bug fix reached only one of the two", 12, [12, 7, 10]),
    ("Real problems found in code reviews", "Eight real changes, from Ollama, ComfyUI, Gemini CLI and five more", 0, [134, 117, 108]),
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


def results():
    """One bar stands out, the others are there to compare it with. On a card of its own, so that it looks the same on every page."""
    left, start, plot, parts, y = 34, 172, 588, [], 48
    for title, note, of, counts in RESULTS:
        parts += [text(left, y, title, 19, "#ffffff", 700), text(left, y + 23, note, 14.5, "#bdbdbd")]
        y += 41
        for who, count in zip(WHO, counts):
            ours, wide = who == WHO[0], plot * count / (of or max(counts))
            parts.append(text(left, y + 14.5, who, 14.5, "#ffffff" if ours else "#c8c8c8", 700 if ours else 400))
            if of:  # all there was to find
                parts.append(f'<rect x="{start}" y="{y}" width="{plot}" height="19" rx="4" fill="#454545"/>')
            if count:  # square where it begins
                parts.append(f'<path d="M{start} {y} h{wide - 4:.1f} a4 4 0 0 1 4 4 v11 a4 4 0 0 1 -4 4 h-{wide - 4:.1f} z" fill="{TORCH if ours else "#8f8f8f"}"/>')
            parts.append(text((start + plot if of else start + wide) + 12, y + 15, f"{count} of {of}" if of else str(count), 15.5, "#ffffff" if ours else "#c8c8c8", 700 if ours else 400))
            y += 27
        y += 43
    high = y - 20
    return picture(880, high, "What Watchdawg, Superpowers and Claude Code alone found and repaired.", [f'<rect width="880" height="{high}" rx="14" fill="#2e2e2e"/>', *parts])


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
    parts.append("<style>@media (prefers-reduced-motion:no-preference){.l{animation:s .3s backwards}}@keyframes s{from{opacity:.75}}</style>")
    parts.append(f'<rect width="880" height="470" rx="14" fill="{CHARCOAL}"/><path d="M0 40V14A14 14 0 0 1 14 0H866A14 14 0 0 1 880 14V40Z" fill="#2a2a2a"/>')
    parts += [f'<circle cx="{x}" cy="20" r="5.5" fill="#5c5c5c"/>' for x in (24, 44, 64)]
    for kind, words in SESSION:
        if kind == "say":
            y += 12 if y > 74 else 0
            wait += 0.9 if y > 74 else 0
        color, weight = {"say": ("#b4b4b4", 400), "ask": ("#ffffff", 400), "bad": ("#ff9a85", 700), "good": ("#86d993", 700), "old": ("#c8c8c8", 400), "new": ("#ffffff", 700)}[kind]
        line = {"say": "# ", "ask": "$ "}.get(kind, "") + words
        wait += {"ask": 0.7, "bad": 0.9, "good": 0.9}.get(kind, 0.25)
        parts.append(f'<g class="l" style="animation-delay:{wait:.2f}s"><text x="28" y="{y}" font-size="16" fill="{color}" font-weight="{weight}" xml:space="preserve" {MONO}>{escape(line)}</text></g>')
        y += 25
    return picture(880, 470, "Watchdawg compares three ways to clean up two functions. Two are different, and one is the same.", parts)


# What the row really says after a session in a small bike shop: two totals joined, and refunds added. Each: sign, title, text, buttons from the left, lines below.
ABOUT = "Since 23:38: +66 −14 in 5 files. It touches money"
ROW = [
    ("✓", "Points", "Nothing that has to be put right. 1 smaller one for you to judge", [], ["shop/refunds.py:28 nothing uses `tell_customer`"]),
    ("✓", "Checks", "`python3 -m unittest` passed after the last change", [], []),
    ("○", "Review", "0 of 80 changed lines read by a reviewer. Unread lines touch money", [("Review", "main")], []),
    ("○", "Behaviour", "Cleaned up, but not compared with how it worked before", [("Prove", "other"), ("Leave as is", "plain")], []),
]
CAUGHT = "2 things pointed out to the agent, 1 put right"


def row():
    """The row above the prompt as the apps show it, with its details open. hooks/row/register.tsx draws the real one."""
    ink, soft, left, right, parts = "#f2f2f2", "#a3a3a3", 34, 846, []
    wide = {"Review": 74, "Prove": 68, "Leave as is": 84, "on": 42, "Improve": 82, "Copy": 48, "Start fresh": 88, "Hide": 42}

    def button(x, y, label, kind):
        fill, color = {"main": ("#f2f2f2", "#1f1f1f"), "other": ("#4a4a4a", ink), "plain": ("none", soft)}[kind]
        return f'<rect x="{x}" y="{y - 20}" width="{wide[label]}" height="30" rx="8" fill="{fill}"/>' + text(x + wide[label] / 2, y, label, 14.5, color, anchor="middle")

    def to_the_right(y, buttons):
        x = right
        for label, kind in reversed(buttons):
            x -= wide[label]
            parts.append(button(x, y, label, kind))
            x -= 10

    logo = re.search("const LOGO = '<svg(.*)'", (HERE.parent / "hooks/row/register.tsx").read_text("utf-8"))[1]
    parts.append(f'<svg x="{left}" y="24" width="26" height="26"{logo}')
    parts += [text(left + 36, 43, "Watchdawg", 15.5, ink, 650), text(left + 134, 43, ABOUT, 15.5, ink), text(right, 43, "Less ▼", 14.5, soft, anchor="end")]
    y = 78
    for sign, title, words, buttons, lines in ROW:
        y += 8 if buttons else 0
        parts.append(f'<path d="M{left + 1} {y - 5} l4 4.5 l7.5 -10" fill="none" stroke="#6fbf73" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>' if sign == "✓" else f'<circle cx="{left + 7}" cy="{y - 5}" r="5.2" fill="none" stroke="#dca23c" stroke-width="2"/>')
        parts += [text(left + 24, y, title, 15, ink, 650), text(left + 114, y, words, 15, ink)]
        parts += [text(left + 114, y + 25 * n, x, 14.5, soft) for n, x in enumerate(lines, 1)]
        to_the_right(y, buttons)
        y += 27 + 25 * len(lines) + 5 * bool(buttons)
    y += 8
    parts.append(text(left, y, CAUGHT, 14.5, soft))
    y += 38
    parts += [text(left, y, "Look closely", 14.5, soft), text(left + 112, y, "off", 14.5, soft), button(left + 148, y, "on", "main"), text(left + 206, y, "strict", 14.5, soft)]
    to_the_right(y, [("Improve", "other"), ("Copy", "plain"), ("Start fresh", "plain"), ("Hide", "plain")])
    end = y + 26
    prompt = [f'<rect x="12" y="{end + 10}" width="856" height="54" rx="14" fill="#333333" stroke="#474747"/>',
              f'<path d="M{left + 2} {end + 37} h14 m-7 -7 v14 M{left + 36} {end + 27} v20" fill="none" stroke="{ink}" stroke-width="1.6" stroke-linecap="round"/>',
              f'<rect x="822" y="{end + 20}" width="34" height="34" rx="9" fill="#c4694a"/><path d="M839 {end + 45} v-15 m-6.5 6.5 l6.5 -6.5 l6.5 6.5" fill="none" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>']
    back = [f'<rect width="880" height="{end + 76}" rx="14" fill="#1c1c1c"/>', f'<rect x="12" y="12" width="856" height="{end - 12}" rx="14" fill="#292929"/>']
    return picture(880, end + 76, "Watchdawg's row above the prompt in Claude Code, with its details open.", back + parts + prompt)


PICTURES = {"how": how}  # for light and for dark pages
CARDS = {"session": session, "row": row, "results": results}


def main():
    for name, draw in CARDS.items():
        (HERE / f"{name}.svg").write_text(draw(), "utf-8")
    for name, look in LOOKS.items():
        for picture_name, draw in PICTURES.items():
            (HERE / f"{picture_name}-{name}.svg").write_text(draw(look), "utf-8")
    print("drawn")


if __name__ == "__main__":
    main()
