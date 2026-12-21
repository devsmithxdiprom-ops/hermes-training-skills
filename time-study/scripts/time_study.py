#!/usr/bin/env python3
"""บันทึกและสรุปเวลางานก่อน/หลังใช้ Agent (ใช้เฉพาะ Python มาตรฐาน ไม่ต่อเน็ต)"""
import argparse
import csv
import re
import sys
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

FIELDS = ["task", "phase", "seconds", "who", "errors", "recorded_at"]
LABEL = {"before": "ก่อนใช้", "after": "หลังใช้"}
MIN_ROUNDS = 3


def fail(msg):
    print(f"ผิดพลาด: {msg}")
    raise SystemExit(1)


def parse_time(text):
    m = re.fullmatch(r"(\d{1,4}):([0-5]\d)", text.strip())
    if not m:
        fail(f"เวลา {text!r} อ่านไม่ได้ ให้เขียนแบบ นาที:วินาที เช่น 12:30")
    sec = int(m[1]) * 60 + int(m[2])
    if sec == 0:
        fail("เวลาต้องมากกว่า 0")
    return sec


def show(sec):
    s = int(Decimal(sec).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return f"{s // 60}:{s % 60:02d}"


def load(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--file", default=str(Path.home() / "hermes-fieldwork" / "time-study.csv"))
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--task", required=True)
    a.add_argument("--phase", choices=["before", "after"], required=True)
    a.add_argument("--time", required=True)
    a.add_argument("--who", default="ไม่ระบุ")
    a.add_argument("--errors", type=int, required=True)
    r = sub.add_parser("report")
    r.add_argument("--task", required=True)
    r.add_argument("--per-month", type=int)
    u = sub.add_parser("undo")
    u.add_argument("--task", required=True)
    args = p.parse_args()
    path, task = Path(args.file).expanduser(), args.task.strip()
    rows = load(path)

    if args.cmd == "add":
        if args.errors < 0:
            fail("จำนวนข้อผิดพลาดต้องไม่ติดลบ")
        sec = parse_time(args.time)
        rows.append(dict(task=task, phase=args.phase, seconds=sec, who=args.who.strip(),
                         errors=args.errors, recorded_at=datetime.now().isoformat(timespec="seconds")))
        save(path, rows)
        n = sum(x["task"] == task and x["phase"] == args.phase for x in rows)
        print(f"บันทึกแล้ว: {task} · {LABEL[args.phase]} รอบที่ {n} · {show(sec)} นาที · ผิด {args.errors} จุด")
        print(f"ไฟล์: {path}")
        return

    mine = [x for x in rows if x["task"] == task]
    if not mine:
        names = sorted({x["task"] for x in rows})
        fail(f"ไม่พบงาน {task!r} งานที่มี: {', '.join(names) or 'ยังไม่มี'}")

    if args.cmd == "undo":
        last = mine[-1]
        rows.reverse()
        rows.remove(last)
        rows.reverse()
        save(path, rows)
        print(f"ลบรอบล่าสุดแล้ว: {task} · {LABEL[last['phase']]} · {show(last['seconds'])} นาที")
        return

    if args.per_month is not None and args.per_month <= 0:
        fail("จำนวนครั้งต่อเดือนต้องมากกว่า 0")
    print(f"งาน: {task}")
    print("| ช่วง | รอบ | เฉลี่ย (นาที:วินาที) | เร็วสุด | ช้าสุด | ข้อผิดพลาดรวม |")
    print("| --- | --- | --- | --- | --- | --- |")
    avg, short = {}, []
    for ph in ("before", "after"):
        g = [x for x in mine if x["phase"] == ph]
        if len(g) < MIN_ROUNDS:
            short.append(f"{LABEL[ph]} มี {len(g)} รอบ ขาดอีก {MIN_ROUNDS - len(g)}")
        if g:
            t = [int(x["seconds"]) for x in g]
            avg[ph] = Decimal(sum(t)) / len(t)
            print(f"| {LABEL[ph]} | {len(g)} | {show(avg[ph])} | {show(min(t))} | {show(max(t))} | {sum(int(x['errors']) for x in g)} |")
        else:
            print(f"| {LABEL[ph]} | 0 | - | - | - | - |")
    if short:
        print("ยังสรุปผลเทียบไม่ได้: " + " / ".join(short))
    else:
        d = avg["before"] - avg["after"]
        pct = (abs(d) * 100 / avg["before"]).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if d == 0:
            print("เวลาเฉลี่ยต่อครั้ง: เท่าเดิม")
        else:
            print(f"เวลาเฉลี่ยต่อครั้ง: {'ลดลง' if d > 0 else 'เพิ่มขึ้น'} {show(abs(d))} นาที ({pct}%)")
        if args.per_month and d:
            h = (abs(d) * args.per_month / 3600).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            print(f"ถ้าทำเดือนละ {args.per_month} ครั้ง: {'ลดลง' if d > 0 else 'เพิ่มขึ้น'}ประมาณ {h} ชั่วโมงต่อเดือน (คำนวณจากค่าเฉลี่ย)")
        if {x["who"] for x in mine if x["phase"] == "before"} != {x["who"] for x in mine if x["phase"] == "after"}:
            print("ข้อควรระวัง: คนทำก่อนและหลังไม่ใช่ชุดเดียวกัน")
    print("— จบรายงาน —")


if __name__ == "__main__":
    main()
