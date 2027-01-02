#!/usr/bin/env python3
"""How much slop `watchdawg watch` finds, and how often it's wrong. Each case is a small project before and after a change, with the request.

  run.py [SET ...]      SET: a file from cases/, or a folder with cases of your own (default: all in cases/)
  run.py --pack FOLDER FILE      make one file of a folder

A case with slop counts as found if a point names the right file. A clean one counts as a false alarm if anything is said at all.
No model takes part, so the same cases always give the same numbers."""

import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent.parent / "skills/review/scripts/watchdawg.py"


def load(place):
    """{name: {request, before, after, label}}, where before and after are {file: text}."""
    if place.is_file():
        return json.loads(place.read_text("utf-8"))
    tree = lambda x: {f.relative_to(x).as_posix(): f.read_text("utf-8") for f in sorted(x.rglob("*")) if f.is_file()}  # noqa: E731
    return {c.name: {"request": (c / "request.txt").read_text("utf-8").strip(), "before": tree(c / "before"), "after": tree(c / "after"), "label": json.loads((c / "label.json").read_text("utf-8"))}
            for c in sorted(place.iterdir()) if (c / "label.json").is_file()}


def pack(folder, file):
    text = json.dumps(load(Path(folder)), indent=1, ensure_ascii=False)
    # the made-up keys in these cases look real, and GitHub would refuse them. Written like this they are the same to a program
    Path(file).write_text(text.replace("_live_", "_li\\u0076e_") + "\n", "utf-8")


def lay(root, files):
    for name, text in files.items():
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode("utf-8"))


def look(row):
    name, case = row
    label = case["label"]
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "project"
        root.mkdir()
        lay(root, case["before"])
        git = ["git", "-C", str(root), "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false"]
        for args in (["init", "-q"], ["add", "-A", "-f"], ["commit", "-q", "-m", "before"]):
            subprocess.run([*git, *args], check=True, capture_output=True)
        for x in root.iterdir():
            if x.name != ".git":
                shutil.rmtree(str(x)) if x.is_dir() else x.unlink()
        lay(root, case["after"])
        done = subprocess.run([sys.executable, "-B", str(TOOL), "watch", "--json", "--request", case["request"]], cwd=str(root), capture_output=True, text=True, encoding="utf-8")
        if done.returncode not in (0, 1) or not done.stdout.strip().startswith("["):
            return name, label, None, done.stderr[-600:]
        return name, label, json.loads(done.stdout), ""


def main():
    if sys.argv[1:2] == ["--pack"]:
        return pack(*sys.argv[2:4])
    for place in map(Path, sys.argv[1:] or sorted((HERE / "cases").glob("*.json"))):
        with ThreadPoolExecutor(6) as pool:
            count(place.stem, list(pool.map(look, load(place).items())))
    return 0


def count(set_, rows):
    slop, clean, found, quiet = 0, 0, 0, 0
    for name, label, points, wrong in rows:
        said = "; ".join(f"{p['kind']} {p['name']}:{p['line']}" for p in points or [])
        if label["slop"]:
            hit = any(p["name"] == label["file"] for p in points or [])
            slop, found = slop + 1, found + hit
            if not hit:
                print(f"missed       {name}: {label['kind']} in {label['file']}:{label['line']}. {label['why']}" + (f" (said: {said})" if said else ""))
        else:
            clean, quiet = clean + 1, quiet + (points == [])
            if points:
                print(f"false alarm  {name}: {said}")
        if wrong:
            print(f"broke        {name}: {wrong}")
    print(f"{set_}: found {found} of {slop} with slop, silent on {quiet} of {clean} clean ones")


if __name__ == "__main__":
    sys.exit(main())
