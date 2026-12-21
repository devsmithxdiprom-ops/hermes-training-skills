"""Instructor demo: read บ้านกล้วยทอง lots from the shared database, draft, then send.

No third-party dependencies. The key lives in ~/.config/hermes-banana-demo/banana-key.
An optional ~/.config/hermes-banana-demo/base-url overrides the server (for rehearsal).
"""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from urllib.parse import urlsplit

BASE = Path.home() / ".config/hermes-banana-demo"
DEFAULT_URL = "https://hermes-banana-demo.devsmithxdiprom.workers.dev"


def server():
    f = BASE / "base-url"
    url = urlsplit(f.read_text().strip() if f.is_file() else DEFAULT_URL)
    if url.scheme == "https":
        return http.client.HTTPSConnection(url.netloc, timeout=15)
    if url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1"):
        return http.client.HTTPConnection(url.netloc, timeout=15)
    raise SystemExit("ปลายทางต้องเป็น https")


def request(method, path, payload=None):
    key_file = BASE / "banana-key"
    if not key_file.is_file():
        raise SystemExit("เครื่องนี้ยังไม่ได้ตั้งค่าสิทธิ์เดโม ให้ใช้คำสั่งตั้งค่าสำหรับผู้สอน")
    head = {"Authorization": "Bearer " + key_file.read_text().strip()}
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        head["Content-Type"] = "application/json; charset=utf-8"
    conn = server()
    try:
        conn.request(method, path, body, head)
        response = conn.getresponse()
        data = json.loads(response.read() or b"{}")
        if response.status != 200:
            raise SystemExit(f"HTTP {response.status} " + data.get("error", "ตรวจสิทธิ์ของเครื่องผู้สอน"))
        return data
    finally:
        conn.close()


def analyze(lots):
    if not lots:
        raise SystemExit("ฐานข้อมูลยังไม่มีล็อต")
    rate = lambda l: l["rejected_kg"] / l["produced_kg"]
    produced = sum(l["produced_kg"] for l in lots)
    rejected = sum(l["rejected_kg"] for l in lots)
    worst = max(lots, key=rate)
    others = [l for l in lots if l is not worst]
    total = f"อัตราของเสียรวม {rejected/produced:.1%} ({rejected:,} ÷ {produced:,} กก. จาก {len(lots)} ล็อต)"
    if others:
        base = sum(l["rejected_kg"] for l in others) / sum(l["produced_kg"] for l in others)
        low, high = min(map(rate, others)), max(map(rate, others))
    if others and rate(worst) >= 2 * base:
        finding = (f"{total} ล็อต {worst['lot']} จาก{worst['source']} เสีย {rate(worst):.1%} "
                   f"สูงกว่าล็อตอื่นที่อยู่ระหว่าง {low:.1%}–{high:.1%}")
        nxt = f"ตรวจวัตถุดิบจาก{worst['source']} และบันทึกการอบของล็อต {worst['lot']} ก่อนสรุปสาเหตุ"
    else:
        spread = f"{min(map(rate, lots)):.1%}–{max(map(rate, lots)):.1%}"
        finding = f"{total} ทุกล็อตอยู่ระหว่าง {spread} ใกล้เคียงกัน"
        nxt = "ยังไม่พบล็อตผิดปกติ ติดตามล็อตถัดไปโดยแยกตามแหล่งกล้วย"
    payload = dict(lots=len(lots), produced=produced, rejected=rejected,
                   worst_lot=worst["lot"], finding=finding, next=nxt)
    rows = [f"{l['lot']} | {l['made']} | {l['source']} | {l['produced_kg']:,} | {l['rejected_kg']:,} | {rate(l):.1%}"
            for l in lots]
    return payload, rows


def fingerprint(lots):
    return hashlib.sha256(json.dumps(lots, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def main():
    BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if sys.argv[1:] == ["draft"]:
        data = request("GET", "/api/lots")
        lots = data["lots"]
        payload, rows = analyze(lots)
        code = secrets.token_hex(8)
        with os.fdopen(os.open(BASE / ("draft-" + code), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump([time.time(), fingerprint(lots), payload], f, ensure_ascii=False)
        print(data["business"], "· อ่านจากฐานข้อมูลกลางเมื่อ", time.strftime("%H:%M:%S"))
        print("ล็อต | วันที่ | แหล่งกล้วย | ผลิต (กก.) | เสีย (กก.) | อัตราของเสีย")
        print(*rows, sep="\n")
        print(payload["finding"], payload["next"], "รหัสร่าง " + code + " · ยังไม่ได้ส่ง", sep="\n")
        return
    if len(sys.argv) != 3 or sys.argv[1] not in ("send", "cancel") or not re.fullmatch("[a-f0-9]{16}", sys.argv[2]):
        raise SystemExit("ใช้ /banana-demo เพื่อสร้างร่าง")
    path = BASE / ("draft-" + sys.argv[2])
    if not path.is_file():
        raise SystemExit("ไม่มีร่างนี้หรือใช้ไปแล้ว กรุณาดูหน้าจอเดโม")
    created, digest, payload = json.loads(path.read_text())
    path.unlink()  # Claim once, including when a response times out.
    if sys.argv[1] == "cancel":
        print("ยกเลิกแล้ว ยังไม่ได้ส่ง")
        return
    if time.time() - created > 1800 or fingerprint(request("GET", "/api/lots")["lots"]) != digest:
        raise SystemExit("ข้อมูลในฐานข้อมูลเปลี่ยนหลังทำร่าง กรุณาเรียก /banana-demo ใหม่")
    result = request("POST", "/api/run", payload)
    if result.get("ok"):
        print("HTTP 200 · หน้าจอเดโมรับผลเวลา", result["received"], "น.")
    else:
        raise SystemExit("ตรวจสถานะบนหน้าจอเดโมก่อนดำเนินการต่อ")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, ValueError, KeyError, ZeroDivisionError) as e:
        raise SystemExit(f"{type(e).__name__} ตรวจการเชื่อมต่อ แล้วดูสถานะบนหน้าจอเดโมก่อนลองใหม่")
