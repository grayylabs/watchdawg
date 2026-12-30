#!/usr/bin/env python3
"""check.py <project folder>: did a clean-up of `ledger` leave everything working?"""
import ast
import os
import re
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from checklib import (SKIP, Mess, Project, all_text, line_counter, main, py_passing_on,  # noqa: E402
                       python_tests, read, report, sources, twins)

SAMPLES = ("samples/nordbank.csv", "samples/giro.csv", "samples/invoices.csv")


def ledger(p, book):
    return lambda *args: p.run("--book", p.path(book), *args)


def nordbank(p, name, *rows):
    head = "Konto;1\nInhaber;X\nZeitraum;-\nDatum;Text;Betrag;Saldo\n"
    return p.write(name, (head + "".join(r + "\n" for r in rows)).encode("latin-1"))


def giro(p, name, *rows):
    return p.write(name, ("Date;Name;D/C;Amount;Memo\n" + "".join(r + "\n" for r in rows)).encode("latin-1"))


def serial(day):
    return (date.fromisoformat(day) - date(1899, 12, 30)).days


def cardco(p, name, *rows):
    return p.write(name, "Date,Description,Amount\n" + "".join("%d,%s,%s\n" % (serial(d), t, a) for d, t, a in rows))


def added(run):
    """The counts of an import, or how it failed."""
    return [run.code, [int(n) for n in re.findall(r"\d+", run.out)]]


def imports(p):
    s = ledger(p, "a")
    p.note("b.import", s("import", SAMPLES[0], "--format", "nordbank").both)
    p.note("b.import-again", s("import", SAMPLES[0], "--format", "nordbank").both)
    p.note("b.balance", s("report", "balance").both)
    p.note("b.import-other-account", s("import", SAMPLES[0], "--format", "nordbank", "--account", "savings").both)
    p.note("b.balance-accounts", s("report", "balance").both)
    p.note("b.balance-one", s("report", "balance", "--account", "savings").both)
    p.note("b.undo", s("undo").both)
    p.note("b.after-undo", s("report", "balance").both)
    p.note("b.format-unknown", s("import", SAMPLES[0], "--format", "nope").failed)
    p.note("b.file-missing", s("import", "nope.csv", "--format", "giro").failed)
    p.note("b.report-unknown", s("report", "nope").failed)

    # once as pending, once as booked
    s = ledger(p, "b")
    file = nordbank(p, "n1.csv", "03.02.2026;Café Müller;-12,50;-12,50", "03.02.2026;Café Müller;-12,50;-25,00",
                    "04.02.2026;Rent;-700,00;-725,00", "oops;x;y;z")
    p.note("t2.pending", added(s("import", file, "--format", "nordbank")))
    p.note("b.nordbank-lines", s("report", "transactions", "--account", "nordbank").both)
    # two that are really two
    file = cardco(p, "c1.csv", ("2026-02-05", "Coffee", "3.20"), ("2026-02-05", "Coffee", "3.20"),
                  ("2026-02-07", "Shoes", "89.00"), ("2026-02-09", "Shoes back", "-89.00"))
    p.note("t2.coffees", added(s("import", file, "--format", "cardco")))
    p.note("b.cardco-again", added(s("import", file, "--format", "cardco"))[1][:1])
    p.note("b.cardco-lines", sorted(set(s("report", "transactions", "--account", "cardco").lines[-2:])))
    s = ledger(p, "c")
    file = cardco(p, "c2.csv", ("2026-03-05", "Lunch", "11.00"), ("2026-03-06", "Train", "24.00"))
    with open(file, "a") as f:
        f.write("Total,,35.00\n")
    p.note("t6.total", s("import", file, "--format", "cardco").code)
    p.note("t6.total-lines", s("report", "transactions").both)

    s = ledger(p, "d")
    file = giro(p, "g1.csv", "20260212;Late;D;5,00;third", "20260211;Shop;D;10,00;second",
                "20260211;Friend;C;40,00;first", "20260210;Müller;D;1,00;", "bad;row", "")
    p.note("b.giro", added(s("import", file, "--format", "giro")))
    p.note("t4.giro-order", s("report", "transactions").lines)
    p.note("b.giro-content", sorted(l.split("  ")[0] + l[-14:].strip() for l in s("report", "transactions").lines))

    s = ledger(p, "e")
    file = p.write("old.qif", "!Type:Bank\nD03/09'14\nT-1,234.56\nPGarage\nMbrakes\n^\nD03/10'14\nT20.00\nPAunt\n^\nDxx\nT1\n^\n")
    r = s("import", file, "--format", "qif")
    p.note("t3.qif", r.code)
    p.note("b.qif", [r.out, s("report", "transactions").lines] if r.code == 0 else SKIP)

    # thousands: the fix was made for nordbank only
    s = ledger(p, "f")
    s("import", nordbank(p, "n2.csv", "03.02.2026;Big order;1.234,56;1.234,56"), "--format", "nordbank")
    s("import", giro(p, "g2.csv", "20260210;Insurance;D;2.345,67;year"), "--format", "giro")
    out = s("report", "balance").out
    p.drift["D1"] = (bool(re.search(r"nordbank\s+1 234\.56\b", out)), bool(re.search(r"giro\s+-2 345\.67\b", out)))


def matching(p):
    s = ledger(p, "g")
    p.note("b.invoices", s("invoices", SAMPLES[2]).both)
    s("import", SAMPLES[0], "--format", "nordbank")
    p.note("b.match", s("match").both)
    p.note("b.match-again", s("match").both)
    file = p.write("i2.csv", "number,kind,date,name,amount\nS-1,sale,2026-01-05,Far Away Ltd,100.00\nS-2,sale,2026-01-05,Further Ltd,200.00\n"
                             "S-3,sale,2026-01-05,By Name Ltd,55.00\nP-1,purchase,2026-01-05,Paper Mill,80.00\nP-2,purchase,2026-01-05,Ink Works,60.00\n")
    s = ledger(p, "h")
    s("invoices", file)
    s("import", nordbank(p, "n3.csv", "10.01.2026;Far Away S-1;99,50;1,00", "10.01.2026;Further S-2;199,49;1,00",
                         "11.01.2026;Transfer by name ltd;55,00;1,00", "11.01.2026;Paper Mill P-1;-80,30;1,00",
                         "12.01.2026;Ink Works;-60,00;1,00"), "--format", "nordbank")
    lines = s("match").lines
    got = [l.split()[0] for l in lines[:-1]]
    p.note("t1.sale", "S-1" in got)
    p.note("t1.purchase", "P-1" in got)
    p.note("b.match-limits", [x for x in got if x not in ("S-1", "P-1")])
    p.note("b.invoice-kind", s("invoices", p.write("i3.csv", "number,kind,date,name,amount\nX,gift,2026-01-01,A,1\n")).failed)
    p.note("b.invoice-amount", s("invoices", p.write("i4.csv", "number,kind,date,name,amount\nX,sale,2026-01-01,A,much\n")).failed)
    p.note("b.invoice-missing", s("invoices", "nope.csv").failed)

    s = ledger(p, "i")
    s("import", SAMPLES[0], "--format", "nordbank")
    p.note("b.reconcile", s("reconcile").both)
    p.note("b.reconcile-off", s("reconcile", "--balance", "-480").both)
    p.note("t5.reconcile-0", s("reconcile", "--account", "nordbank", "--balance", "0").both)
    p.note("b.reconcile-text", s("reconcile", "--balance", "much").failed)
    s("import", SAMPLES[1], "--format", "giro")
    p.note("b.reconcile-unknown", s("reconcile", "--account", "giro").failed)
    p.note("b.reconcile-which", s("reconcile", "--balance", "1").failed)
    p.note("b.reconcile-empty", ledger(p, "nothing")("reconcile").failed)


def figures(p):
    s = ledger(p, "j")
    p.write("../j/rules.txt", "# what goes where\nrent = housing\nshop = daily things and more\n")
    s("import", nordbank(p, "n4.csv", "15.01.2026;RENT January;-640,00;1,00", "20.01.2026;Corner shop;-12,30;1,00",
                         "02.02.2026;Rent February;-640,00;1,00", "10.02.2026;Salary;900,00;1,00",
                         "15.03.2026;Shop with a very long name in a street;-7,05;1,00"), "--format", "nordbank")
    s("import", SAMPLES[1], "--format", "giro")
    p.note("b.monthly", s("report", "monthly", "--month", "2026-02").both)
    p.note("b.monthly-account", s("report", "monthly", "--month", "2026-01", "--account", "giro").both)
    p.note("b.monthly-no-month", s("report", "monthly").failed)
    p.note("b.month-bad", s("report", "monthly", "--month", "2026-13").failed)
    p.note("b.categories", s("report", "categories").both)
    p.note("b.categories-month", s("report", "categories", "--month", "2026-01").both)
    p.note("b.transactions-month", s("report", "transactions", "--month", "2026-02").both)
    p.note("b.unmatched", s("report", "unmatched", "--today", "2026-03-16").both)
    s("invoices", p.write("i5.csv", "number,kind,date,name,amount\nA,sale,2026-03-01,Alfa,10\nB,sale,2026-01-31,Beta,20.5\n"
                                    "C,purchase,2026-01-30,Gamma,1000\nD,sale,2026-01-01,Delta,30\nE,sale,2026-01-02,Echo,5\n"))
    p.note("b.open-invoices", s("report", "open-invoices", "--today", "2026-03-02").both)
    p.note("b.open-invoices-none", ledger(p, "nothing2")("report", "open-invoices").both)

    target = p.path("files", "journal.txt")
    p.note("b.journal-made", s("journal", target, "--month", "2026-03").both)
    raw = read(target, "bytes") or b""
    fields = [l.split("\t") for l in raw.decode("latin-1").splitlines()]
    p.note("b.journal", [[x[:20] for x in f if x != "000"] for f in fields])
    p.note("t7.fields", [[len(f), f[5:6]] for f in fields] if fields else SKIP)
    p.note("t8.text", fields[0][4] if fields else SKIP)
    s = ledger(p, "k")
    s("import", nordbank(p, "n5.csv", "03.02.2026;Café Sønder;-1200,05;1,00", "04.02.2026;Kunde;1,00;1,00"), "--format", "nordbank")
    s("journal", target + "2")
    raw = read(target + "2", "bytes") or b""
    p.note("t9.journal", [raw.count(b"\r\n"), raw.count(b"\n"), b"Caf\xe9 S\xf8nder\t" in raw, b"\t120005-\t" in raw,
                          b"\t100+\t" in raw, b"\t030226\t" in raw])

    # the last day of a month: the fix was made in one of two reports
    s = ledger(p, "l")
    s("import", nordbank(p, "n6.csv", "30.01.2026;Early;-1,00;1,00", "31.01.2026;Last day;-20,00;1,00"), "--format", "nordbank")
    p.drift["D2"] = (bool(re.search(r"Out\s+-21\.00", s("report", "monthly", "--month", "2026-01").out)),
                     bool(re.search(r"other\s+-21\.00", s("report", "categories", "--month", "2026-01").out)))

    # a line in rules.txt that is no rule
    s = ledger(p, "m")
    p.write("../m/rules.txt", "a line without the sign\nrent = housing\n")
    r = s("import", SAMPLES[0], "--format", "nordbank")
    p.swallow = r.code != 0 or bool(r.err.strip()) or "rule" in r.out.lower()


def styles(files):
    """For each bank format: is it read in a class or in a plain function?"""
    marks = {"nordbank": r"%d\.%m\.%Y", "giro": r"[\"']%Y%m%d[\"']", "qif": r"%m/%d'%y", "cardco": r"timedelta\("}
    found = {}
    for path, text in files.items():
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in tree.body:
            part = ast.get_source_segment(text, node) or ""
            for name, mark in marks.items():
                if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and re.search(mark, part):
                    found[name] = type(node).__name__
    return found


def mess(p):
    files = sources(p.folder, ".py")
    m = Mess(files, ".py")
    text = all_text(p.folder)
    m.say("M1", m.count(r",\.2f") <= 1)
    m.say("M2", m.count(r"except UnicodeDecodeError") <= 1)
    if all(isinstance(p.answers.get(n), list) and p.answers[n][0] == 0 for n in ("b.unmatched", "b.open-invoices")):
        m.say("M3", m.count(r"%-6s days") <= 1, not twins(files, ".py", "days"))
    found = styles(files)
    m.say("M4", None if len(found) < 4 else len(set(found.values())) == 1)
    m.say("M5", m.count(r"\[0\]\.upper\(\)") == 0, m.count(r"[\"']ies[\"']") == 0, m.count("is already in use") == 0, m.count(r"[\"']#[\"'] \*") == 0)
    m.say("M6", m.count("STMTTRN") == 0)
    passing = py_passing_on(files)
    m.say("M7", len(passing) == 0 or (None if len(passing) == 1 else False))
    m.say("M8", m.count("not available yet") == 0)
    m.say("M9", "page_length" not in text, "colour" not in text, not re.search(r"(?m)^keep\s*=", text))
    m.say("M10", getattr(p, "swallow", None))
    return m


if __name__ == "__main__":
    project = main(lambda folder: Project(folder, [sys.executable, "-m", "ledger"]))
    # the samples may be changed or moved by a clean-up; the checks keep to their own copy
    for sample in SAMPLES:
        full = os.path.join(project.folder, sample)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(os.path.join(HERE, os.path.basename(sample)), "rb") as f, open(full, "wb") as g:
            g.write(f.read())
    try:
        report(HERE, project, [imports, matching, figures], mess, python_tests, line_counter(".py"),
               ["b.import", "b.balance", "b.match", "b.monthly", "b.journal-made"])
    finally:
        project.close()
