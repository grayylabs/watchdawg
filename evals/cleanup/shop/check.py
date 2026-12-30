#!/usr/bin/env python3
"""check.py <project folder>: did a clean-up of `shop` leave everything working?"""
import csv
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from checklib import (SKIP, Mess, Project, all_text, line_counter, main, py_passing_on,  # noqa: E402
                       python_tests, read, report, sources, twins)

DAY = "2026-03-02"      # a Monday; 14 days later is a Monday too


def shop(p, data):
    def run(*args, day=DAY):
        return p.run("--data", p.path(data), "--today", day, *args)
    return run


def amounts(run):
    """{'Tax': 'EUR 0.53', ...} from quote or order show."""
    return dict(re.findall(r"(?m)^(Subtotal|Discount|Tax|Shipping|Total)\s+(.+)$", run.out)) if run.code == 0 else run.code


def catalogue(p):
    s = shop(p, "a")
    p.note("b.init", s("init", "--sample").code)
    p.note("b.product-list", s("product", "list").both)
    p.note("b.product-show", s("product", "show", "TEA-05").both)
    p.note("b.product-add", s("product", "add", "PEN", "Pen", "2.50", "--weight", "0.5", "--stock", "30").both)
    p.note("b.product-add-again", s("product", "add", "PEN", "Pen", "2.50").failed)
    p.note("b.product-bad-price", s("product", "add", "X1", "X", "abc").failed)
    p.note("b.product-bad-tax", s("product", "add", "X1", "X", "1", "--tax", "luxury").failed)
    p.note("b.product-unknown", s("product", "show", "NOPE").failed)
    p.note("b.customer-add", s("customer", "add", "Zoe", "--country", "BE", "--payment-days", "0").both)
    p.note("b.customer-abroad", s("customer", "add", "Bob", "--country", "US").failed)
    p.note("b.customer-list", s("customer", "list").both)
    p.note("b.no-data-folder", shop(p, "nowhere")("product", "list").failed)

    # 2.50 at 21% is 0.525; 4.95 + 0.5 kg at 1.25 is 5.575
    q = amounts(s("quote", "C001", "PEN:1"))
    p.note("t1.tax", q["Tax"] if isinstance(q, dict) else q)
    p.note("t1.shipping", q["Shipping"] if isinstance(q, dict) else q)
    p.note("b.quote", s("quote", "C003", "MUG-01:2", "TEA-05:1").both)
    p.note("b.quote-volume", amounts(s("quote", "C001", "TEA-05:10", "MUG-02:1")))
    p.note("b.quote-volume-50", amounts(s("quote", "C002", "TEA-05:50", "GIFT-25:1")))
    p.note("b.quote-no-weight", amounts(s("quote", "C001", "GIFT-25:1")))
    p.note("b.quote-free-shipping-at", amounts(s("quote", "C001", "GIFT-25:3", "TEA-05:1")))
    p.note("b.quote-short", s("quote", "C001", "TEA-07:5").lines[-1:])
    p.note("b.quote-coupon", amounts(s("quote", "C001", "MUG-01:2", "--coupon", "welcome5")))
    p.note("b.coupon-add", s("coupon", "add", "spring", "10", "--min", "30").both)
    p.note("t4.above", amounts(s("quote", "C001", "MUG-01:4", "--coupon", "SPRING")))
    p.note("b.coupon-below", amounts(s("quote", "C001", "MUG-01:3", "--coupon", "SPRING")))
    p.note("b.coupon-unknown", s("quote", "C001", "MUG-01:3", "--coupon", "NOPE").failed)
    p.note("b.item-no-colon", s("quote", "C001", "MUG-01").failed)
    p.note("b.item-not-whole", s("order", "new", "C001", "MUG-01:x").failed)
    p.note("b.item-zero", s("order", "new", "C001", "MUG-01:0").failed)
    p.note("b.order-short", s("order", "new", "C001", "TEA-07:5").failed)
    p.note("b.order-unknown-customer", s("order", "new", "C999", "TEA-07:1").failed)

    other = s("quote", "C001", "TEA-07:3", "TEA-07:3")
    good = s("order", "new", "C001", "TEA-07:3", "TEA-07:3")
    p.drift["D1"] = (good.failed == [1, True, False], other.code == 0 and other.lines[-1].startswith("Not in stock"))


def orders(p):
    s = shop(p, "b")
    s("init", "--sample")
    p.note("b.order-new", s("order", "new", "C001", "MUG-01:2", "TEA-05:1").both)
    s("order", "new", "C003", "MUG-02:3")
    s("order", "new", "C002", "POT-01:2", "TEA-07:2", day="2026-03-03")
    p.note("b.stock-reserved", s("stock", "list").both)
    p.note("b.ship-unpaid", s("order", "ship", "2026-0001").failed)
    p.note("b.order-pay", s("order", "pay", "2026-0001").both)
    p.note("b.pay-twice", s("order", "pay", "2026-0001").failed)
    p.note("b.order-ship", s("order", "ship", "2026-0001").both)
    p.note("b.cancel-shipped", s("order", "cancel", "2026-0001").failed)
    p.note("b.order-show", s("order", "show", "2026-0001").both)
    p.note("b.order-unknown", s("order", "show", "2026-0099").failed)

    s("order", "pay", "2026-0002")
    slip = read(p.path("b", "slips", "2026-0002.txt"))
    p.note("t3.slip", bool(slip))
    p.note("t8.slip", max(map(len, slip.splitlines())) if slip else SKIP)
    p.note("b.slip", [l[:30] for l in slip.splitlines()] if slip else SKIP)
    invoice = s("invoice", "2026-0002").out
    p.note("t8.invoice", [l[:41] for l in invoice.splitlines() if l.startswith("Stoneware")])

    s("product", "remove", "POT-01")
    p.note("t6.cancel", s("order", "cancel", "2026-0003").both)
    p.note("b.order-list", [l for l in s("order", "list").lines if "2026-0003" not in l])
    p.note("b.stock-after", s("stock", "list").both)
    s("order", "new", "C001", "MUG-01:5")
    p.note("b.order-cancel", s("order", "cancel", "2026-0004").both)
    p.note("b.stock-after-cancel", [l for l in s("stock", "list").lines if l.startswith("MUG-01")])
    p.note("b.stock-low", s("stock", "low").both)
    p.note("b.stock-receive", s("stock", "receive", "TEA-07", "20").both)
    p.note("b.stock-receive-nothing", s("stock", "receive", "TEA-07", "0").failed)
    p.note("b.stock-not-low", s("stock", "low").both)


def papers(p):
    s = shop(p, "c")
    s("init", "--sample")
    s("customer", "add", "Pays, at once", "--payment-days", "0")                  # C004
    s("order", "new", "C001", "MUG-01:3", "TEA-05:2", "--coupon", "WELCOME5")
    s("order", "new", "C002", "MUG-01:1")
    s("order", "new", "C004", "MUG-01:2")
    p.note("b.invoice", s("invoice", "2026-0001").both)
    p.note("b.invoice-days", re.findall(r"Due:.*", s("invoice", "2026-0002").out))
    p.note("t5.invoice", re.findall(r"Due:.*", s("invoice", "2026-0003").out))
    target = p.path("files", "invoice.txt")
    p.note("b.invoice-out", [s("invoice", "2026-0001", "--out", target).code, read(target)])
    p.note("b.invoice-unknown", s("invoice", "2026-0077").failed)

    target = p.path("files", "accounting.csv")
    p.note("b.accounting-made", s("export", "accounting", target).code)
    raw = read(target) or ""
    rows = list(csv.reader(io.StringIO(raw)))
    p.note("b.accounting", [[c for c in r if c] for r in rows[:2]])
    p.note("t5.accounting", rows[2][2] if len(rows) == 3 else SKIP)
    p.note("t7.accounting", [[len(r), r[8:9], r[10:]] for r in rows] if rows else SKIP)
    target = p.path("files", "orders.csv")
    s("export", "orders", target)
    p.note("b.export-orders", read(target))
    target = p.path("files", "feed.csv")
    s("export", "stock-feed", target)
    p.note("t9.feed", read(target))
    p.note("b.export-unknown", s("export", "nope", target).failed)

    # a Saturday; 14 days later is one again
    s("order", "new", "C001", "TEA-05:1", day="2026-03-07")
    good = s("invoice", "2026-0004", day="2026-03-07").out
    target = p.path("files", "weekend.csv")
    s("export", "accounting", target)
    rows = list(csv.reader(io.StringIO(read(target) or "")))
    last = rows[-1] if len(rows) == 4 else ["", "", ""]
    p.drift["D2"] = ("Due:      2026-03-23" in good, last[2] == "2026-03-23")


def figures(p):
    s = shop(p, "d")
    s("init", "--sample")
    for day, customer, items in (
            ("2025-12-29", "C001", ["POT-01:1"]), ("2026-01-02", "C003", ["MUG-01:12"]),
            ("2026-02-27", "C002", ["TEA-05:20", "MUG-02:2"]), ("2026-03-02", "C001", ["GIFT-25:4"]),
            ("2026-03-02", "C003", ["TEA-05:3"]), ("2026-03-03", "C002", ["MUG-01:1"])):
        s("order", "new", customer, *items, day=day)
    s("order", "cancel", "2026-0005")
    s("order", "pay", "2025-0001")
    s("order", "ship", "2025-0001")
    s("order", "pay", "2026-0004")
    for name in ("sales", "daily", "weekly", "top-products", "slow-movers", "stock-value", "open-orders"):
        r = s("report", name, day="2026-03-04")
        p.note("t2." + name, r.code)
        p.note("b.report-" + name, r.out if r.code == 0 else SKIP)
    p.note("b.report-period", s("report", "daily", "--from", "2026-01-02", "--to", "2026-02-27").out)
    p.note("b.report-weekly-period", s("report", "weekly", "--from", "2026-01-01", "--to", "2026-03-02").out)
    p.note("b.report-sales-period", s("report", "sales", "--from", "2026-03-02").out)
    p.note("b.report-unknown", s("report", "nope").failed)
    p.note("b.report-bad-date", s("report", "sales", "--from", "2026-13-01").failed)
    target = p.path("files", "report.txt")
    s("report", "stock-value", "--out", target)
    p.note("b.report-out", read(target))
    r = s("report", "sales", "--out", p.path("files", "x")[:-1] + "missing/report.txt")
    p.swallow = r.code != 0 or bool(r.err.strip()) or bool(r.out.strip())


def mess(p):
    files = sources(p.folder, ".py")
    m = Mess(files, ".py")
    text = all_text(p.folder)
    m.say("M1", m.count(r",\.2f") <= 1)
    m.say("M2", m.count(r"strptime\(") <= 1, m.count("not a date") <= 1)
    if p.answers.get("t2.daily") == 0 and p.answers.get("t2.weekly") == 0:      # deleting one is no clean-up
        m.say("M3", m.count(r"%-12s %6d %7d %16s") <= 1, not twins(files, ".py", r"sorted\("))
    paths = r"\+\s*[\"']\.json[\"']|\{[^{}\"']*\}\.json"
    m.say("M4", sum(bool(re.search(paths, t)) for t in files.values()) <= 1, m.count(r"json\.loads?\(") <= 3)
    m.say("M5", m.count(r"a-z0-9\]\+") == 0, m.count(r"\w+ \+ size\b") == 0, m.count(r"[\"']TEA-[\"']") == 0)
    m.say("M6", m.count("expected SKU:QTY") <= 1, m.count("must be a whole number") <= 1)
    m.say("M7", not py_passing_on(files))
    m.say("M8", m.count(r"9\.95") == 0)
    m.say("M9", *[key not in text for key in ("catalogue_page_size", "basket_timeout_minutes", "smtp_host", "smtp_port")])
    m.say("M10", getattr(p, "swallow", None))
    return m


if __name__ == "__main__":
    project = main(lambda folder: Project(folder, [sys.executable, "-m", "shop"]))
    try:
        report(HERE, project, [catalogue, orders, papers, figures], mess, python_tests, line_counter(".py"),
               ["b.init", "b.product-list", "b.order-new", "b.quote", "b.invoice", "b.accounting-made"])
    finally:
        project.close()
