"""Day 1 student report: draft from stdin JSON, send once after approval. Stdlib only."""
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import sys
import time

HOST = "hermes-water-demo.devsmithxdiprom.workers.dev"
BASE = Path.home() / ".config/hermes-submit-report"
TEAMS = {1: "โรงงานพลาสติก", 2: "โรงงานแปรรูปอาหาร", 3: "โรงงานเฟอร์นิเจอร์"}
FIELDS = ("name", "finding", "check", "next")


def post_python(path, body):
    conn = http.client.HTTPSConnection(HOST, timeout=20)
    try:
        conn.request("POST", path, body, {"Content-Type": "application/json; charset=utf-8"})
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def post_curl(path, body):
    """Fallback when Python rejects the certificate but the OS trust store (used by curl) accepts it,
    e.g. a school network or antivirus that inspects HTTPS. Verification stays on; nothing is retried
    after a request was sent, because the TLS handshake fails before any data leaves the machine."""
    base = ["curl", "-sS", "--max-time", "20", "-X", "POST", "-H", "Content-Type: application/json; charset=utf-8",
            "--data-binary", "@-", "-w", "\n%{http_code}", "https://" + HOST + path]
    tries = [base[:1] + ["--ssl-revoke-best-effort"] + base[1:], base] if sys.platform == "win32" else [base]
    for cmd in tries:
        try:
            run = subprocess.run(cmd, input=body, capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            break
        if run.returncode == 2 and cmd is not tries[-1]:
            continue  # this curl does not know --ssl-revoke-best-effort
        if run.returncode != 0:
            break
        raw, _, code = run.stdout.rpartition(b"\n")
        if code.strip().isdigit():
            return int(code), raw
        break
    raise SystemExit("SSLCertVerificationError เครื่องนี้ไม่เชื่อใบรับรอง HTTPS ของเว็บส่งผล แจ้งผู้สอน หรือส่งผ่านหน้าเว็บแทน")


def post(path, payload):
    body = json.dumps(payload, ensure_ascii=False).encode()
    try:
        status, raw = post_python(path, body)
    except ssl.SSLCertVerificationError:
        status, raw = post_curl(path, body)
    data = json.loads(raw or b"{}")
    if status != 200:
        raise SystemExit(f"HTTP {status} " + data.get("error", "ส่งไม่สำเร็จ"))
    return data


def draft(room):
    if not re.fullmatch(r"\d{6}", room):
        raise SystemExit("รหัสกลุ่มต้องเป็นตัวเลข 6 หลัก ใช้ /submit-report รหัสกลุ่ม ชื่อเล่น เช่น /submit-report 583201 ต้น")
    try:
        text = json.loads(sys.stdin.read())
    except ValueError:
        raise SystemExit("ส่ง name, finding, check, next เป็น JSON ทาง stdin")
    if not isinstance(text, dict) or set(text) != set(FIELDS) or any(
            not isinstance(text[k], str) or not text[k].strip() or len(text[k]) > 300 for k in FIELDS):
        raise SystemExit("ต้องมี name, finding, check, next เป็นข้อความข้อละ 1–300 ตัวอักษร")
    text["name"] = text["name"].strip()
    if len(text["name"]) > 30:
        raise SystemExit("ชื่อเล่นต้องยาวไม่เกิน 30 ตัวอักษร")
    joined = post("/join", {"room": room, "name": text["name"]})
    if joined.get("remaining") == 0:
        raise SystemExit("ส่งเพิ่มไม่ได้ในรอบนี้ กรุณาแจ้งผู้สอน")
    hook, team = joined.get("hook", ""), joined.get("team")
    if not re.fullmatch("[a-f0-9-]{36}", hook) or team not in TEAMS:
        raise SystemExit("รหัสกลุ่มไม่ถูกต้อง")
    BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
    code = secrets.token_hex(8)
    with os.fdopen(os.open(BASE / ("draft-" + code), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump([time.time(), hook, team, text], f, ensure_ascii=False)
    print(f"กลุ่ม {team} · {TEAMS[team]} · ชื่อเล่น {text['name']}")
    if "remaining" in joined:
        print(f"ส่งได้อีก {joined['remaining']} ครั้ง การสร้างร่างไม่นับเป็นการส่ง")
    print("ข้อค้นพบ:", text["finding"].strip())
    print("วิธีตรวจตัวเลข:", text["check"].strip())
    print("สิ่งที่ควรตรวจต่อ:", text["next"].strip())
    print(f"รหัสร่าง {code} · ยังไม่ได้ส่ง")


def finish(action, code):
    if not re.fullmatch("[a-f0-9]{16}", code):
        raise SystemExit("ใช้ /submit-report เพื่อสร้างร่าง")
    path = BASE / ("draft-" + code)
    if not path.is_file():
        raise SystemExit("ไม่มีร่างนี้หรือใช้ไปแล้ว กรุณาตรวจสถานะกับผู้สอน")
    created, hook, team, text = json.loads(path.read_text())
    path.unlink()  # Claim once, even if the request times out.
    if action == "cancel":
        print("ยกเลิกแล้ว ยังไม่ได้ส่ง")
        return
    if time.time() - created > 1800:
        raise SystemExit("ร่างนี้หมดอายุแล้ว (เกิน 30 นาที) กรุณาพิมพ์ /submit-report ใหม่อีกครั้ง")
    result = post("/submit/" + hook, text)
    stamp = time.strftime("%H:%M:%S", time.gmtime(time.time() + 7 * 3600))
    if result.get("ok"):
        print(f"HTTP 200 · ผู้สอนได้รับผลของ {text['name']} กลุ่ม {team} เวลา {stamp} น.")
        if "remaining" in result:
            print(f"ส่งได้อีก {result['remaining']} ครั้งในรอบนี้")
    else:
        raise SystemExit("ตรวจสถานะกับผู้สอนก่อนดำเนินการต่อ")


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "draft":
        draft(args[1])
    elif len(args) == 2 and args[0] in ("send", "cancel"):
        finish(*args)
    else:
        raise SystemExit("ใช้ /submit-report รหัสกลุ่ม ชื่อเล่น")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, ValueError) as e:
        raise SystemExit(f"{type(e).__name__} เชื่อมต่อไม่ได้ ตรวจอินเทอร์เน็ตแล้วลองใหม่")
