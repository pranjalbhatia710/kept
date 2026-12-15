"""Replay synthetic sessions, recreate blind packets and rescore recorded picks. No model calls."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import random
import re
import runpy
import tempfile
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
LEARNER = runpy.run_path(str(HERE.parent / "skills/kept/scripts/loop.py"))
SHA = "eb237aa0facba68258374d3076ea0ca1a3ec8aa1561ac3bb462f9e8d0b1d8321"
PICKS = {
    "Astra, Kept": ("bbbbaabbab", "baabbaaaba"),
    "Terra, Kept": ("bbbbabbbaa", "bbabbaabba"),
    "Astra, history": ("bbbaabbbab", "aaabbaaaba"),
    "Terra, history": ("bbbaabbbab", "aaabbaaaba"),
}


def replay(history, probe):
    """Use a new home and real on-disk state per person. Simulate a successful optional read."""
    with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"HOME": str(Path(temp).resolve())}):
        project = Path(temp).resolve() / "project"
        project.mkdir()
        with contextlib.chdir(project):
            with LEARNER["store"](project, create=True) as state:
                state["apps"] = ["local"]
            for i, session in enumerate(history + [[probe]]):
                for message in session:
                    hint = LEARNER["handle"]({
                        "hook_event_name": "UserPromptSubmit", "session_id": str(i),
                        "cwd": str(project), "prompt": message,
                    }, "local")
            result = {}
            match = re.search(r" read ([0-9a-f]{24})", hint)
            if match:
                with LEARNER["store"](project) as state:
                    rows = LEARNER["read_notes"](state, match[1])
                    assert 1 <= len(rows) <= 3
                    result["tool_data"] = LEARNER["evidence"](rows)
                # Avoid distributing the local path, one-time ID or an executable command.
                hint = re.sub(r"read once from the current folder with python3 .*? read [0-9a-f]{24}",
                              "review the attached tool data", hint)
            return {"context": hint, **result}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--packets", type=Path, help="write four packets in a new directory")
    cli.add_argument("--score", nargs=2, metavar=("NORTH", "SOUTH"), help="score two ten-letter answers")
    args = cli.parse_args()
    raw = (HERE / "benchmark.json").read_bytes()
    if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != SHA:
        cli.error("Fixture changed. The recorded answers belong to the original cases.")
    rng = random.Random(5371)
    keys = {"north": [], "south": []}
    packets = {side + "-" + mode: [] for side in keys for mode in ("history", "kept")}
    total = 0
    for index, case in enumerate(json.loads(raw), 1):
        people = ["left", "right"]
        rng.shuffle(people)
        assert {case["winner_" + name] for name in people} == {"a", "b"}
        for side, person in zip(keys, people):
            history = case[person]
            row = dict(case=f"case{index:02d}", prompt=case["probe"], a=case["a"], b=case["b"])
            keys[side].append(case["winner_" + person])
            data = replay(history, case["probe"])
            total += int(bool(data["context"]))
            packets[side + "-kept"].append({**row, **data})
            packets[side + "-history"].append({**row, "earlier_user_messages": history})
    print("Current build, requests with any hint", total, "of 20")
    if args.packets:
        args.packets.mkdir()
        for name, rows in packets.items():
            (args.packets / (name + ".json")).write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                                                         encoding="utf-8")
    answers = {"New picks": args.score} if args.score else PICKS
    for name, (north, south) in answers.items():
        if not all(re.fullmatch("[ab]{10}", part) for part in (north, south)):
            cli.error("Enter two strings of ten lowercase a/b choices.")
        hits = [int(a == n) + int(b == s) for a, b, n, s in zip(north, south, keys["north"], keys["south"])]
        misses = [i for i, score in enumerate(hits, 1) if score < 2]
        print(name, f"{sum(hits)}/20, {hits.count(2)}/10 pairs, misses in", misses)


if __name__ == "__main__":
    main()
