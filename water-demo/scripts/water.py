"""Instructor-only Day 1 water exercise. No third-party dependencies."""
import csv
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time

BASE = Path.home() / ".config/hermes-water-demo"
CSV = Path.home() / "Desktop/training-hermes/keynote-slides/Hermes-Demo/01_water_runs.csv"
if not CSV.is_file():
    CSV = Path(__file__).resolve().parents[1] / "01_water_runs.csv"
HOST = "hermes-water-demo.devsmithxdiprom.workers.dev"


def request(path, payload=None):
    conn = http.client.HTTPSConnection(HOST, timeout=15)
    try:
        if payload is None:
            if not (BASE / "water-key").is_file():
                raise SystemExit("เครื่องนี้ยังไม่ได้ตั้งค่าสิทธิ์เดโม ให้ใช้คำสั่งสำหรับผู้สอนบนหน้าเดโมน้ำดื่ม")
            key = (BASE / "water-key").read_text().strip()
            conn.request("GET", path, headers={"Authorization": "Bearer " + key})
        else:
            conn.request("POST", path, json.dumps(payload, ensure_ascii=False).encode(),
                         {"Content-Type": "application/json; charset=utf-8"})
        response = conn.getresponse()
        data = json.loads(response.read())
        if response.status != 200:
            raise SystemExit(f"HTTP {response.status} " + data.get("error", "ตรวจสิทธิ์ของเครื่องสอน"))
        return data
    finally:
        conn.close()


def analyze():
    daily = {}
    with CSV.open(encoding="utf-8-sig") as stream:
        for r in csv.DictReader(stream):
            totals = daily.setdefault(r["work_date"], [0, 0, 0])
            for i, key in enumerate(("target_qty", "actual_qty", "reject_qty")):
                totals[i] += int(r[key])
    target, actual, rejected = map(sum, zip(*daily.values()))
    peak = max(daily, key=lambda d: daily[d][2] / daily[d][1])
    _, total, lost = daily[peak]
    finding = (f"ผลิตได้ {actual/target:.0%} ของเป้า ขาด {target-actual:,} ขวด "
               f"อัตราของเสียทั้งสัปดาห์ {rejected/actual:.2%} สูงสุดวันที่ {int(peak[-2:])} ธ.ค. ที่ {lost/total:.2%}")
    payload = dict(target=target, actual=actual, rejected=rejected, peak_date=peak,
                   peak_actual=total, peak_rejected=lost, finding=finding,
                   next=f"เปรียบเทียบของเสียรายกะและสายการผลิตวันที่ {int(peak[-2:])} ธ.ค. กับบันทึกการเดินเครื่องก่อนสรุปสาเหตุ")
    rows = [f"{d} ผลิต {a:,} เสีย {b:,} ({b/a:.2%})" for d, (_, a, b) in sorted(daily.items())]
    return payload, rows


def main():
    if sys.argv[1:] == ["draft"]:
        data, rows = analyze()
        channel = request("/water-round")["channel"]
        if not re.fullmatch("[a-f0-9-]{36}", channel):
            raise SystemExit("รหัสรอบไม่ถูกต้อง")
        code = secrets.token_hex(8)
        path = BASE / ("draft-" + code)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump([time.time(), channel, data, hashlib.sha256(CSV.read_bytes()).hexdigest()], f)
        print("โรงงานน้ำดื่มธาราใส · 7–11 ธ.ค. 2569 · ข้อมูลสมมติ")
        print(*rows, sep="\n")
        print(f"ผลิต {data['actual']:,} / เป้า {data['target']:,} ขวด")
        print(f"อัตราของเสีย {data['rejected']:,} ÷ {data['actual']:,} × 100 = {data['rejected']/data['actual']:.2%}")
        print(data["finding"], data["next"], "รหัสร่าง "+code+" · ยังไม่ได้ส่ง", sep="\n")
        return
    if len(sys.argv)!=3 or sys.argv[1] not in ("send","cancel") or not re.fullmatch("[a-f0-9]{16}",sys.argv[2]):
        raise SystemExit("ใช้ /water-demo เพื่อสร้างร่าง")
    path = BASE / ("draft-" + sys.argv[2])
    if not path.is_file():
        raise SystemExit("ไม่มีร่างนี้หรือใช้ไปแล้ว กรุณาตรวจ Dashboard")
    created, channel, data, digest = json.loads(path.read_text())
    path.unlink()  # Claim once, including when a response times out.
    if sys.argv[1]=="cancel":
        print("ยกเลิกแล้ว ยังไม่ได้ส่ง")
        return
    if time.time()-created > 1800 or digest != hashlib.sha256(CSV.read_bytes()).hexdigest() or analyze()[0]!=data:
        raise SystemExit("ร่างหมดอายุหรือข้อมูลเปลี่ยน กรุณาเรียก /water-demo ใหม่")
    result = request("/water/"+channel, data)
    if result.get("ok") and result.get("received"):
        print("HTTP 200 · Dashboard รับผลเวลา",result["received"],"น. ตามเวลาไทย")
    else:
        raise SystemExit("ตรวจสถานะบน Dashboard ก่อนดำเนินการต่อ")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, ValueError, KeyError, ZeroDivisionError) as e:
        raise SystemExit(f"{type(e).__name__} ตรวจไฟล์ CSV และการเชื่อมต่อ แล้วดูสถานะบน Dashboard ก่อนลองใหม่")
