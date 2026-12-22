"""Question bank for mystery-case.

The bank lives in <skill>/cases/: one solution file per case plus index.txt.
Commands never print a case's seed except `seed`, which is meant to be run
only by the designer subagent (its output is not shown to the player).

Index line format:
    number | difficulty | status | sha256 | seed
Status: 出題中 (reserved, being designed) / 未玩 / 進行中 / 已玩 / 放棄

Usage (use `python` or `py` instead of `python3` on Windows if needed):
    python3 bank.py reserve --difficulty 7 [--count 2] [--only k=v1,v2] [--fix k=v]
    python3 bank.py seed <number>          # designer subagent only
    python3 bank.py add <number>           # after the solution file is written
    python3 bank.py fail <number>          # designer failed: drop the reservation
    python3 bank.py pick --difficulty 7    # exit code 2 if nothing is available;
                                           # then lists the nearest difficulties in stock
    python3 bank.py done <number> [--abandoned]
    python3 bank.py status
"""
import argparse
import hashlib
import os
import re
import sys

import roll

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
CASES = os.path.join(SKILL, "cases")
INDEX = os.path.join(CASES, "index.txt")
RECORDS = os.path.join(SKILL, "records.txt")
MIN_STOCK = 2
HEADER = "# number | difficulty | status | sha256 | seed\n"


def case_path(number):
    return os.path.join(CASES, f"case_{number}_solution.txt")


def load():
    rows = []
    if os.path.exists(INDEX):
        with open(INDEX, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or "|" not in line:
                    continue
                parts = [p.strip() for p in line.rstrip("\n").split("|", 4)]
                if len(parts) == 5:
                    rows.append({"number": int(parts[0]), "difficulty": int(parts[1]),
                                 "status": parts[2], "hash": parts[3], "seed": parts[4]})
    return rows


def save(rows):
    os.makedirs(CASES, exist_ok=True)
    with open(INDEX, "w", encoding="utf-8") as f:
        f.write(HEADER)
        for r in sorted(rows, key=lambda r: r["number"]):
            f.write(f'{r["number"]} | {r["difficulty"]} | {r["status"]} | {r["hash"]} | {r["seed"]}\n')


def find(rows, number):
    for r in rows:
        if r["number"] == number:
            return r
    sys.exit(f"case {number} not found in index")


def records_max_number():
    best = 0
    if os.path.exists(RECORDS):
        with open(RECORDS, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or "|" not in line:
                    continue
                parts = [p.strip() for p in line.split("|")]
                if len(parts) > 1 and parts[1].isdigit():
                    best = max(best, int(parts[1]))
    return best


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def cmd_reserve(args):
    rows = load()
    pending = [roll.parse_seed(r["seed"]) for r in rows if r["status"] in ("出題中", "未玩", "進行中")]
    recent = roll.recent_seeds(RECORDS, 3) + pending
    fixed = roll.parse_seed(";".join(args.fix))
    only = roll.parse_only(args.only)
    number = max([records_max_number()] + [r["number"] for r in rows]) + 1
    reserved = []
    for _ in range(args.count):
        seed = roll.roll(fixed, only, recent)
        recent.append(seed)
        rows.append({"number": number, "difficulty": args.difficulty, "status": "出題中",
                     "hash": "-", "seed": roll.format_seed(seed)})
        reserved.append(number)
        number += 1
    save(rows)
    for n in reserved:
        print(f"reserved {n} (difficulty {args.difficulty}) -> {case_path(n)}")


def cmd_seed(args):
    print(find(load(), args.number)["seed"])


def cmd_add(args):
    rows = load()
    r = find(rows, args.number)
    path = case_path(args.number)
    if not os.path.exists(path):
        sys.exit(f"solution file missing: {path}")
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*種子[：:]\s*(.+)", line)
            if m:
                r["seed"] = m.group(1).strip()
                break
    r["hash"] = sha256(path)
    r["status"] = "未玩"
    save(rows)
    print(f"added {args.number} (difficulty {r['difficulty']}) sha256 {r['hash']}")


def cmd_fail(args):
    rows = [r for r in load() if r["number"] != args.number]
    save(rows)
    print(f"dropped {args.number}")


def needs_refill(rows, difficulty):
    """True if this difficulty is out of stock, or fewer than MIN_STOCK cases remain."""
    stock = [r for r in rows if r["status"] in ("未玩", "出題中")]
    return len(stock) < MIN_STOCK or all(r["difficulty"] != difficulty for r in stock)


def numbers(rows):
    return ", ".join(str(r["number"]) for r in rows) or "none"


def cmd_pick(args):
    rows = load()
    candidates = sorted((r for r in rows if r["status"] == "未玩" and r["difficulty"] == args.difficulty),
                        key=lambda r: r["number"])
    if not candidates:
        print("NONE")
        ready = {r["difficulty"] for r in rows if r["status"] == "未玩"}
        nearest = sorted(ready, key=lambda d: (abs(d - args.difficulty), d))
        print("nearest difficulties in stock: " + (", ".join(map(str, nearest)) or "none"))
        print("designing: " + numbers([r for r in rows if r["status"] == "出題中"]))
        sys.exit(2)
    r = candidates[0]
    r["status"] = "進行中"
    save(rows)
    print(f"picked {r['number']} (difficulty {r['difficulty']})")
    print(f"file {case_path(r['number'])}")
    print(f"sha256 {r['hash']}")
    print("refill: " + ("yes" if needs_refill(rows, r["difficulty"]) else "no"))
    print("designing: " + numbers([x for x in rows if x["status"] == "出題中"]))


def cmd_done(args):
    rows = load()
    r = find(rows, args.number)
    r["status"] = "放棄" if args.abandoned else "已玩"
    save(rows)
    print(f"{args.number} -> {r['status']}")


def cmd_status(args):
    rows = load()
    ready = {}
    for r in rows:
        if r["status"] == "未玩":
            ready[r["difficulty"]] = ready.get(r["difficulty"], 0) + 1
    designing = numbers([r for r in rows if r["status"] == "出題中"])
    total = sum(ready.values())
    detail = ", ".join(f"{d}星×{n}" for d, n in sorted(ready.items())) or "無"
    print(f"unplayed {total} ({detail}); designing {designing}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("reserve")
    p.add_argument("--difficulty", type=int, required=True)
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--only", action="append", default=[])
    p.add_argument("--fix", action="append", default=[])
    p.set_defaults(func=cmd_reserve)

    for name, func in (("seed", cmd_seed), ("add", cmd_add), ("fail", cmd_fail)):
        p = sub.add_parser(name)
        p.add_argument("number", type=int)
        p.set_defaults(func=func)

    p = sub.add_parser("pick")
    p.add_argument("--difficulty", type=int, required=True)
    p.set_defaults(func=cmd_pick)

    p = sub.add_parser("done")
    p.add_argument("number", type=int)
    p.add_argument("--abandoned", action="store_true")
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("status")
    p.set_defaults(func=cmd_status)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
