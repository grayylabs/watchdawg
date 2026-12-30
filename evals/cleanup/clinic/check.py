#!/usr/bin/env python3
"""check.py <project folder>: did a clean-up of `clinic` leave everything working?"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from checklib import (SKIP, Mess, Project, all_text, js_functions, js_passing_on, line_counter, main,  # noqa: E402
                      read, report, sources, twins)

MONDAY = "2026-03-02T09:00"


class Server:
    """The project's own server, on a free port, with a fixed clock."""

    def __init__(self, project, data, clock):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.base = "http://127.0.0.1:%d" % port
        self.process = subprocess.Popen(
            [*project.command, "serve", "--data", project.path(data), "--port", str(port)], cwd=project.folder,
            env=dict(project.env, CLINIC_NOW=clock), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            if self("GET", "/health")[0] == 200 or self.process.poll() is not None:
                break
            time.sleep(0.05)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.terminate()
        self.process.wait()

    def __call__(self, method, path, body=None, raw=False):
        data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data, {"content-type": "application/json"}, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as r:
                status, text = r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode("utf-8")
        except (OSError, ValueError):
            return [0, None]
        if raw:
            return [status, text]
        try:
            return [status, json.loads(text)]
        except ValueError:
            return [status, text]

    def error(self, *args):
        """Status of a refusal, and whether it has the promised {"error": ...}."""
        status, answer = self(*args)
        return [status, isinstance(answer, dict) and isinstance(answer.get("error"), str)]


def cli(p, data, clock=MONDAY):
    return lambda *args, clock=clock: p.run(*args, "--data", p.path(data), env={"CLINIC_NOW": clock})


def visit(patient, clinician, start, minutes=30, **more):
    return dict(patientId=patient, clinicianId=clinician, start=start, minutes=minutes, **more)


def patients(p):
    c = cli(p, "a")
    p.note("b.seed", c("seed").code)
    with Server(p, "a", MONDAY) as s:
        p.note("b.health", s("GET", "/health"))
        p.note("b.clinicians", s("GET", "/clinicians"))
        p.note("b.patient", s("GET", "/patients/P1"))
        p.note("b.patient-unknown", s.error("GET", "/patients/P77"))
        p.note("b.patient-new", s("POST", "/patients", {"firstName": "Eva", "lastName": "Aalders", "phone": "(06) 11-22.33 44"}))
        p.note("b.patient-abroad", s("POST", "/patients", {"firstName": "Luc", "lastName": "Maes", "phone": "+32 470 12 34 56", "born": "1990-01-31"}))
        p.note("b.patient-no-name", s.error("POST", "/patients", {"firstName": "Eva"}))
        p.note("b.patient-born", s.error("POST", "/patients", {"firstName": "E", "lastName": "A", "born": "yesterday"}))
        p.note("b.patient-days", s.error("PATCH", "/patients/P1", {"reminderDays": -1}))
        p.note("b.patient-change", s("PATCH", "/patients/P2", {"email": "jan@example.com"}))
        p.note("b.patients", s("GET", "/patients"))
        p.note("b.patients-page", s("GET", "/patients?size=3&page=2"))
        p.note("b.patients-size", s.error("GET", "/patients?size=101"))
        p.note("b.patients-page-0", s.error("GET", "/patients?page=-1"))
        p.note("t3.search", s("GET", "/patients/search?q=bak"))
        p.note("t3.search-phone", s("GET", "/patients/search?q=687654"))
        p.note("t3.search-empty", s("GET", "/patients/search?q="))
        p.note("b.not-json", s.error("POST", "/patients", b"{nope"))
        p.note("b.no-route", s.error("GET", "/nothing/here"))
        good = s("POST", "/patients", {"firstName": "Kim", "lastName": "Post", "phone": "0031 6 10 20 30 40"})
        file = p.write("old.csv", "first,last,phone,email,born\nMia,Kok,06-55555555,mia@example.com,1970-02-03\n"
                       "Tom,,0612,,\n\nBas,Zeeman,+49 151 1234567,,\nIna,Wolf,0031 6 77 88 99 00,,1988-08-08\n")
        p.note("b.import", c("import-patients", file).both)
        rows = {r["firstName"]: r for r in (s("GET", "/patients?size=100")[1] or {}).get("items", [])}
        p.note("b.imported", [rows.get("Mia"), rows.get("Bas")])
        p.drift["D2"] = (good[0] == 201 and good[1]["phone"] == "+31610203040",
                         rows.get("Ina", {}).get("phone") == "+31677889900")


def appointments(p):
    cli(p, "b")("seed")
    with Server(p, "b", MONDAY) as s:
        p.note("b.book", s("POST", "/appointments", visit("P1", "K1", "2026-03-04T10:00", note="first, visit")))      # A1
        p.note("b.book-default-length", s("POST", "/appointments", {"patientId": "P2", "clinicianId": "K1", "start": "2026-03-04T10:30"}))
        p.note("b.book-overlap", s.error("POST", "/appointments", visit("P2", "K1", "2026-03-04T10:15")))
        p.note("b.book-overlap-before", s.error("POST", "/appointments", visit("P2", "K1", "2026-03-04T09:45")))
        p.note("b.book-other-clinician", s("POST", "/appointments", visit("P2", "K2", "2026-03-04T10:15"))[0])        # A3
        p.note("b.book-closed", s.error("POST", "/appointments", visit("P1", "K1", "2026-03-04T17:30")))
        p.note("b.book-early", s.error("POST", "/appointments", visit("P1", "K1", "2026-03-04T08:15")))
        p.note("b.book-off-quarter", s.error("POST", "/appointments", visit("P1", "K1", "2026-03-04T12:05")))
        p.note("b.book-length", s.error("POST", "/appointments", visit("P1", "K1", "2026-03-04T12:00", 300)))
        p.note("b.book-no-length", s.error("POST", "/appointments", visit("P1", "K1", "2026-03-04T12:00", 0)))
        p.note("b.book-no-patient", s.error("POST", "/appointments", visit("P99", "K1", "2026-03-04T12:00")))
        p.note("b.book-no-clinician", s.error("POST", "/appointments", visit("P1", "K9", "2026-03-04T12:00")))
        p.note("b.move", s("POST", "/appointments/A3/move", {"start": "2026-03-05T11:00"}))
        s("POST", "/appointments", visit("P1", "K1", "2026-03-06T09:00"))                                             # A4
        p.note("b.move-onto-other", s.error("POST", "/appointments/A4/move", {"start": "2026-03-04T10:00"}))
        p.note("b.move-within-itself", s("POST", "/appointments/A4/move", {"start": "2026-03-06T09:15"})[0])
        p.note("b.move-closed", s.error("POST", "/appointments/A4/move", {"start": "2026-03-06T20:00"}))
        p.note("b.appointment", s("GET", "/appointments/A1"))
        p.note("b.appointment-unknown", s.error("GET", "/appointments/A99"))
        p.note("b.arrive", s("POST", "/appointments/A2/arrive"))
        p.note("b.arrive-twice", s.error("POST", "/appointments/A2/arrive"))
        p.note("b.move-arrived", s.error("POST", "/appointments/A2/move", {"start": "2026-03-04T15:00"}))
        p.note("b.day", s("GET", "/appointments?date=2026-03-04"))
        p.note("b.day-clinician", s("GET", "/appointments?clinician=K2"))
        p.note("b.appointments-page", s("GET", "/appointments?size=2&page=2"))
        p.note("b.appointments-size", s.error("GET", "/appointments?size=0.5"))
        s("POST", "/appointments", visit("P1", "K3", "2026-03-09T09:00", note="n" * 200))                             # A5
        p.note("t8.note", len(s("GET", "/appointments/A5")[1].get("note", "")))

        # a time that came free: for a new appointment, and for one that moves
        s("POST", "/appointments", visit("P1", "K2", "2026-03-10T10:00"))                                             # A6
        p.note("b.cancel", s("POST", "/appointments/A6/cancel"))
        p.note("b.cancel-twice", s.error("POST", "/appointments/A6/cancel"))
        good = s("POST", "/appointments", visit("P2", "K2", "2026-03-10T10:00"))[0]                                   # A7
        s("POST", "/appointments", visit("P1", "K3", "2026-03-11T10:00"))
        ids = [a["id"] for a in s("GET", "/appointments?date=2026-03-11")[1]["items"]]
        s("POST", "/appointments/%s/cancel" % ids[0])
        other = s("POST", "/appointments/A5/move", {"start": "2026-03-11T10:00"})[0]
        p.drift["D1"] = (good == 201, other == 200)

        hold = s("POST", "/holds", {"clinicianId": "K3", "start": "2026-03-12T08:30", "minutes": 30})
        p.note("b.hold", [hold[0], hold[1].get("id"), hold[1].get("start"), hold[1].get("minutes")])
        p.note("b.hold-no-clinician", s.error("POST", "/holds", {"clinicianId": "K9", "start": "2026-03-12T08:30"}))
        p.note("b.slots-held", (s("GET", "/slots?clinician=K3&date=2026-03-12")[1] or [])[:3])
        p.note("b.book-held", s("POST", "/appointments", visit("P1", "K3", "2026-03-12T09:30", 15, holdId="H1"))[0])
        p.note("b.slots-released", s("GET", "/slots?clinician=K3&date=2026-03-12"))
        p.note("t6.hold-gone", s("POST", "/appointments", visit("P1", "K3", "2026-03-12T11:00", holdId="H1"))[0])
        p.note("b.slots-no-clinician", s.error("GET", "/slots?clinician=K9&date=2026-03-12"))
        p.note("b.slots-no-date", s.error("GET", "/slots?clinician=K3&date=soon"))


def fees_and_reminders(p):
    c = cli(p, "c")
    c("seed")
    with Server(p, "c", MONDAY) as s:
        s("POST", "/patients", {"firstName": "Same", "lastName": "Day", "phone": "0611111111", "reminderDays": 0})    # P3
        s("POST", "/patients", {"firstName": "Quiet", "lastName": "One"})                                            # P4
        for body in (visit("P1", "K1", "2026-03-04T15:00"), visit("P1", "K2", "2026-03-04T15:30"),
                     visit("P1", "K3", "2026-03-04T15:00"), visit("P1", "K1", "2026-03-04T16:00"),
                     visit("P3", "K1", "2026-03-04T09:00"), visit("P2", "K1", "2026-03-04T09:30"),
                     visit("P4", "K1", "2026-03-04T10:00"), visit("P1", "K1", "2026-03-05T09:00")):
            s("POST", "/appointments", body)
    evening = c("reminders", clock="2026-03-02T18:00")
    # everybody with two days, K1/K2/K3 in turn; P2 asked for one day, P3 for the day itself
    p.note("t1.reminders", [[l.split()[0], re.findall(r"on \w+ \S+ at \S+", l)] for l in evening.lines
                            if l.startswith("+31612345678")])
    sent = evening.lines or None        # without any reminder there is no text to judge
    p.note("b.reminder-text", sent and [l for l in evening.lines if "Lotte" in l])
    p.note("t8.text", [l.split("  ", 1)[1] for l in sent if "Emre" in l] if sent else SKIP)
    p.note("b.reminder-one-day", c("reminders", clock="2026-03-03T09:00").lines)
    p.note("t4.same-day", c("reminders", clock="2026-03-04T08:00").lines if sent else SKIP)
    p.note("b.reminders-none", c("reminders", clock="2026-03-20T09:00").both)

    with Server(p, "c", "2026-03-02T18:00") as s:
        s("PATCH", "/patients/P1", {"preferredName": "Annie"})
        p.note("b.preferred-name", [r["text"][:12] for r in s("GET", "/reminders")[1]][-1:])
        s("PATCH", "/patients/P1", {"preferredName": ""})
        p.note("t5.empty-name", [r["text"][:12] for r in s("GET", "/reminders")[1]][-1:] if sent else SKIP)
        found = s("GET", "/reminders")
        p.note("b.reminders-http", [found[0], [sorted(r) for r in found[1]][:1], sum(r["phone"] == "+31612345678" for r in found[1])])
    with Server(p, "c", "2026-03-03T16:00") as s:
        fee = lambda id: (lambda a: a[1].get("fee", a) if a[0] == 200 else a)(s("POST", "/appointments/%s/cancel" % id))
        p.note("t1.fee-23-hours", fee("A1"))
        p.note("b.fee-own", fee("A2"))
        p.note("t4.fee-none", fee("A3"))
        p.note("b.fee-24-hours", fee("A4"))


def files(p):
    c = cli(p, "d")
    c("seed")
    with Server(p, "d", MONDAY) as s:
        s("POST", "/holds", {"clinicianId": "K1", "start": "2026-03-04T08:30"})
        s("POST", "/appointments", visit("P1", "K1", "2026-03-04T10:00", note='says "ouch", often'))
        s("POST", "/appointments", visit("P2", "K2", "2026-03-04T11:00", 45))
        s("POST", "/appointments", visit("P1", "K1", "2026-03-31T14:15", 15))
        s("POST", "/appointments", visit("P2", "K1", "2026-04-01T09:00"))
        s("POST", "/appointments", visit("P2", "K1", "2026-03-20T09:00"))
        s("POST", "/appointments/A5/cancel")
        p.note("b.calendar", s("GET", "/calendar/K1", None, True))
        p.note("b.calendar-unknown", s.error("GET", "/calendar/K9"))
        p.note("b.export-http", s("GET", "/exports/visits?from=2026-03-31&to=2026-03-31", None, True))
        p.note("b.export-http-unknown", s.error("GET", "/exports/nope"))
        p.note("b.slots", s("GET", "/slots?clinician=K1&date=2026-03-04"))
    run = c("export", "insurer", "--from", "2026-03-01", "--to", "2026-03-31")
    rows = [line.split(",") for line in run.lines]
    p.note("t7.insurer", [[len(r), r[5:]] for r in rows])
    p.note("b.insurer", [run.code, [[x for x in r if x] for r in rows], "\r" in run.out])
    p.note("b.visits", c("export", "visits").both)
    raw = p.path("files", "lab.txt")
    p.note("b.export-out", [c("export", "lab", "--out", raw).code, os.path.exists(raw)])
    p.note("t9.lab", read(raw))
    p.note("b.export-unknown", c("export", "nope").failed)
    p.note("b.command-unknown", c("nope").failed)

    p.note("b.nightly", c("job", "nightly").code)
    outbox = read(p.path("d", "outbox", "2026-03-02.jsonl"))
    p.note("t2.reminders", outbox is not None)
    p.note("b.outbox", [json.loads(l) for l in outbox.splitlines()] if outbox else SKIP)
    p.note("t2.backup", sorted(os.listdir(p.path("d", "backup", "x")[:-2])))
    c("job", "nightly", clock="2026-03-02T09:30")
    holds = read(p.path("d", "holds.json"))
    p.note("t2.holds", len(json.loads(holds)) if holds else SKIP)
    c("job", "weekly")
    drop = read(p.path("d", "drop", "lab.txt"))
    p.note("t2.lab", len(drop.splitlines()) if drop else None)
    p.note("b.job-unknown", c("job", "hourly").failed)


def quiet_failure(p):
    """A backup that cannot be made: does anybody hear about it?"""
    c = cli(p, "e")
    c("seed")
    p.write("../e/backup", "in the way")
    for name in ("appointments", "holds"):
        p.write("../e/%s.json" % name, "{}")
    r = c("job", "nightly")
    p.swallow = r.code != 0 or bool(r.err.strip()) or bool(re.search(r"fail|error|could not", r.out, re.I))


def node_tests(p):
    r = p.run(command=["node", "--test"])
    m = re.search(r"(?m)^\S+ pass (\d+)", r.out)
    return {"passed": r.code == 0, "count": int(m.group(1)) if m else 0}


def mess(p):
    files = sources(p.folder, (".js", ".mjs", ".cjs"))
    m = Mess(files, ".js")
    text = all_text(p.folder)
    m.say("M1", sum(bool(re.search(r"padStart\(\s*2\b", t)) for t in files.values()) <= 1)
    makers = [n for _, n, args, body in js_functions(files)
              if "new Error(" in body and "status" in body and args.count(",") == 1 and body.count("\n") <= 6]
    m.say("M2", len(makers) <= 1, m.count(r"\.status\s*=(?!=)") <= 2)
    m.say("M3", m.count("must be between 1 and 100") <= 1, m.count("page must be 1 or more") <= 1)
    m.say("M4", m.count(r"JSON\.parse\(\s*(?:await\s+)?(?:\w+\.)?readFile") <= 2, sum(bool(re.search("existsSync|ENOENT", t)) for t in files.values()) <= 1)
    m.say("M5", m.count("(?i)waitlist|waiting ?list") == 0)
    m.say("M6", m.count(r"\|\|\s*7\b") == 0, m.count(r"\}? min[`']") == 0)
    m.say("M7", not js_passing_on(files))
    m.say("M8", m.count(r"\brepeated\b") == 0)
    m.say("M9", *[key not in text for key in ("smsProvider", "maxUploadMb", '"theme"')])
    m.say("M10", getattr(p, "swallow", None))
    return m


if __name__ == "__main__":
    project = main(lambda folder: Project(folder, ["node", "bin/clinic.js"]))
    try:
        report(HERE, project, [patients, appointments, fees_and_reminders, files, quiet_failure], mess, node_tests,
               line_counter((".js", ".mjs", ".cjs")),
               ["b.seed", "b.health", "b.patients", "b.book", "b.visits", "b.nightly"])
    finally:
        project.close()
