"""Factory Lab generic connector for Assignments A (plastic), B (food), C (furniture).

A neutral transport tool. It has NO business thresholds, NO analysis and NO conclusions:
learners design their own prompts, alert rules and SOP reasoning in Hermes.

  lab_connect.py state <scenario> [--compact]
  lab_connect.py alert <scenario> <target_id> "MESSAGE" [--title T] [--action A] [--qty N] [--no-approval]
  lab_connect.py monitor <scenario>        deterministic digest of the live state (cron monitor script)
  lab_connect.py setup <scenario>          write the cron monitor script and test the connection

Config directory (override with LAB_CONFIG_DIR): ~/.config/hermes-factory-lab
  base-url   default http://127.0.0.1:8765 (plain http only for 127.0.0.1 / localhost)
  api-key    sent as "Authorization: Bearer ..." and never printed
"""
import argparse
import hashlib
import http.client
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_URL = "http://127.0.0.1:8765"
LOOPBACK = ("127.0.0.1", "localhost")
SCENARIOS = ("plastic", "food", "furniture")
VERBS = {"plastic": "สั่งซื้อ", "food": "ปรับแผน", "furniture": "แจ้งซ่อม"}
TARGET_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,20}")
VOLATILE = {"generated_at", "now", "server_time", "timestamp", "ts", "updated_at", "fetched_at",
            "expires_at", "received", "uptime", "uptime_s", "time", "api_reads"}
USAGE = ('ใช้: state <plastic|food|furniture> [--compact] | monitor <scenario> | setup <scenario> | '
         'alert <scenario> <target_id> "ข้อความ" [--title ...] [--action ...] [--qty N] [--no-approval]')


def config_dir():
    return Path(os.environ.get("LAB_CONFIG_DIR") or (Path.home() / ".config" / "hermes-factory-lab"))


# ---------------------------------------------------------------- network

def connection():
    f = config_dir() / "base-url"
    raw = f.read_text(encoding="utf-8").strip() if f.is_file() else ""
    url = urlsplit(raw or DEFAULT_URL)
    if url.scheme == "https" and url.hostname:
        return http.client.HTTPSConnection(url.hostname, url.port, timeout=15), url.path.rstrip("/")
    if url.scheme == "http" and url.hostname in LOOPBACK:
        return http.client.HTTPConnection(url.hostname, url.port, timeout=15), url.path.rstrip("/")
    raise SystemExit("ปลายทางไม่ปลอดภัย: ใช้ https ได้ทุกที่ ส่วน http ใช้ได้เฉพาะ 127.0.0.1 หรือ localhost เท่านั้น")


def clean(value, limit=80):
    s = re.sub(r"[\x00-\x1f\x7f|]+", " ", str(value)).strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


def request(method, path, payload=None):
    conn, prefix = connection()          # validate the destination before touching the key
    key_file = config_dir() / "api-key"
    if not key_file.is_file():
        raise SystemExit("เครื่องนี้ยังไม่ได้ตั้งค่า api-key ให้ผู้สอนช่วยตั้งค่า (ห้ามเปิดไฟล์คีย์เอง)")
    key = key_file.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit("ไฟล์ api-key ว่างเปล่า ให้ผู้สอนช่วยตั้งค่า")
    head = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        head["Content-Type"] = "application/json; charset=utf-8"
    try:
        conn.request(method, prefix + path, body, head)
        response = conn.getresponse()
        raw = response.read()
    finally:
        conn.close()
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        data = {}
    return response.status, (data if isinstance(data, dict) else {})


def call(method, path, payload=None, allow=(200,)):
    status, data = request(method, path, payload)
    if status in allow:
        return status, data
    detail = clean(data["error"]) if isinstance(data.get("error"), str) else ""
    if status in (401, 403):
        raise SystemExit(f"HTTP {status} ไม่มีสิทธิ์ ตรวจว่า api-key ของเครื่องนี้ตรงกับเซิร์ฟเวอร์ (ห้ามเปิดไฟล์คีย์เอง)")
    raise SystemExit(f"HTTP {status} {detail}".strip())


def fetch_state(scenario):
    return call("GET", f"/api/{scenario}/state")[1]


# ---------------------------------------------------------------- state

def cell(v):
    if isinstance(v, (dict, list)):
        return clean(json.dumps(v, ensure_ascii=False, sort_keys=True), 60)
    return clean("" if v is None else v, 60)


def compact(data, prefix=""):
    """Keys, counts and table rows exactly as the server sent them. No interpretation."""
    lines = []
    for key, value in data.items():
        name = prefix + str(key)
        if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            cols = []
            for row in value:
                cols += [c for c in row if c not in cols]
            lines += [f"## {name} ({len(value)} แถว)", " | ".join(cols)]
            lines += [" | ".join(cell(row.get(c)) for c in cols) for row in value]
        elif isinstance(value, list):
            lines.append(f"{name}: [{len(value)} รายการ] " + cell(value))
        elif isinstance(value, dict):
            lines.append(f"## {name}")
            lines += compact(value, name + ".")
        else:
            lines.append(f"{name}: {cell(value)}")
    return lines


def cmd_state(scenario, as_compact):
    data = fetch_state(scenario)
    print("\n".join(compact(data)) if as_compact else json.dumps(data, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- monitor

def canon(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def strip_volatile(v):
    if isinstance(v, dict):
        return {k: strip_volatile(x) for k, x in v.items() if k not in VOLATILE}
    if isinstance(v, list):
        items = [strip_volatile(x) for x in v]
        return sorted(items, key=canon) if all(isinstance(x, (dict, list)) for x in items) else items
    return v


def digest_of(scenario, data):
    body = strip_volatile(data)
    sections = {}
    for key, value in sorted(body.items()):
        entry = dict(sha256=hashlib.sha256(canon(value).encode("utf-8")).hexdigest()[:16])
        if isinstance(value, (list, dict)):
            entry["count"] = len(value)
        else:
            entry["value"] = value
        sections[key] = entry
    return dict(scenario=scenario, digest=hashlib.sha256(canon(body).encode("utf-8")).hexdigest(), sections=sections)


def cmd_monitor(scenario):
    """Stable output: Hermes only wakes the agent when this text changes."""
    print(json.dumps(digest_of(scenario, fetch_state(scenario)), ensure_ascii=False, indent=2, sort_keys=True))


def hermes_home():
    """Where Hermes keeps skills and scripts: HERMES_HOME, else %LOCALAPPDATA%\\hermes on Windows, else ~/.hermes."""
    custom = os.environ.get("HERMES_HOME", "").strip()
    if custom:
        return Path(os.path.expanduser(os.path.expandvars(custom)))
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "hermes"
    return Path.home() / ".hermes"


MONITOR = '''"""Cron monitor for Factory Lab ({scenario}): prints a deterministic digest of the live state."""
from pathlib import Path
import runpy, sys
sys.argv = ["lab_connect.py", "monitor", "{scenario}"]
runpy.run_path(str(Path(__file__).resolve().parents[1] / "skills" / "factory-lab-connect" / "scripts" / "lab_connect.py"), run_name="__main__")
'''


def cmd_setup(scenario):
    target = hermes_home() / "scripts" / f"factory_lab_monitor_{scenario}.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    text = MONITOR.format(scenario=scenario)
    if not target.is_file() or target.read_text(encoding="utf-8") != text:
        target.write_text(text, encoding="utf-8")
    print(f"สคริปต์ monitor พร้อมแล้ว: {target.name}")
    try:
        sections = len(fetch_state(scenario))
    except SystemExit as e:
        print("เชื่อมต่อฐานข้อมูลไม่ได้:", e)
        raise SystemExit(1)
    print(f"เชื่อมต่อฐานข้อมูลได้ ({scenario}) พบ {sections} หมวดข้อมูล")


# ---------------------------------------------------------------- alert

def expiry_text(expires_at):
    if isinstance(expires_at, bool) or not isinstance(expires_at, (int, float)):
        return ""
    ts = expires_at / 1000 if expires_at > 1e11 else expires_at
    return time.strftime("%H:%M:%S", time.localtime(ts)) if ts > 1e9 else ""


def save_receipt(scenario, target, receipt):
    d = config_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"pending-{scenario}-{target}"
    tmp = d / f".pending-{scenario}-{target}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(receipt)
    if os.name == "posix":
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def cmd_alert(scenario, target, message, title, action, approval, qty=None):
    target = target.strip()
    if not TARGET_RE.fullmatch(target):
        raise SystemExit("รหัสเป้าหมายไม่ถูกต้อง ใช้ตัวอักษร A–Z ตัวเลข และขีดกลาง เช่น ABC-01")
    target = target.upper()
    if not 1 <= len(message) <= 300:
        raise SystemExit(f"ข้อความแจ้งเตือนต้องยาว 1–300 ตัวอักษร (ตอนนี้ {len(message)})")
    if title is not None and not 1 <= len(title) <= 80:
        raise SystemExit("--title ต้องยาว 1–80 ตัวอักษร")
    if action is not None and not 1 <= len(action) <= 200:
        raise SystemExit("--action ต้องยาว 1–200 ตัวอักษร")
    if qty is not None and not 1 <= qty <= 1000000:
        raise SystemExit("--qty ต้องเป็นจำนวนเต็ม 1–1,000,000")
    payload = dict(target_id=target, message=message, require_approval=approval)
    if title:
        payload["title"] = title
    if action:
        payload["proposed_action"] = action
    if qty is not None:
        payload["qty"] = qty
    status, data = call("POST", f"/api/{scenario}/alert", payload, allow=(200, 409))
    if status == 409:
        raise SystemExit(f"แจ้งเตือนของ {target} ถูกส่งไปแล้ว (แจ้งได้ครั้งเดียวต่อรายการจนกว่าผู้สอนจะรีเซ็ตข้อมูล) ไม่ส่งซ้ำ")
    if not data.get("ok"):
        raise SystemExit("เซิร์ฟเวอร์ไม่ยืนยันการรับแจ้งเตือน ตรวจสถานะบนหน้าจอก่อนลองใหม่")
    print(f"ส่งแจ้งเตือน {target} ({scenario}) แล้ว · สถานะ {clean(data.get('status', '-'))}")
    print(message)
    if not approval:
        print("ส่งแบบไม่ขออนุมัติ (ไม่มีคำสั่งอนุมัติ)")
        return
    receipt = data.get("receipt")
    if not isinstance(receipt, str) or not receipt:
        raise SystemExit("เซิร์ฟเวอร์ไม่ส่งรหัสคำขอกลับมา ตรวจสถานะบนหน้าจอก่อนลองใหม่")
    save_receipt(scenario, target, receipt)
    until = expiry_text(data.get("expires_at"))
    print("ตอบในแชต Telegram ส่วนตัวกับบอทด้วยข้อความใดข้อความหนึ่ง" + (f" ก่อน {until} น." if until else "")
          + " (หรือใช้ปุ่มสำรองบนหน้าเว็บ)")
    print(f"อนุมัติ{VERBS[scenario]} {target}")
    print(f"ปฏิเสธ{VERBS[scenario]} {target}")


# ---------------------------------------------------------------- main

class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise SystemExit(USAGE)


def parser():
    p = Parser(add_help=False)
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("state", add_help=False)
    s.add_argument("scenario", choices=SCENARIOS)
    s.add_argument("--compact", action="store_true")
    for name in ("monitor", "setup"):
        m = sub.add_parser(name, add_help=False)
        m.add_argument("scenario", choices=SCENARIOS)
    a = sub.add_parser("alert", add_help=False)
    a.add_argument("scenario", choices=SCENARIOS)
    a.add_argument("target_id")
    a.add_argument("message")
    a.add_argument("--title")
    a.add_argument("--action")
    a.add_argument("--qty", type=int)
    a.add_argument("--no-approval", dest="approval", action="store_false")
    return p


def main():
    args = parser().parse_args()
    if args.cmd == "state":
        cmd_state(args.scenario, args.compact)
    elif args.cmd == "monitor":
        cmd_monitor(args.scenario)
    elif args.cmd == "setup":
        cmd_setup(args.scenario)
    elif args.cmd == "alert":
        cmd_alert(args.scenario, args.target_id, args.message, args.title, args.action, args.approval, args.qty)
    else:
        raise SystemExit(USAGE)


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"{type(e).__name__} ตรวจว่าเปิดโปรแกรม Manufacturing Software แล้ว และตรวจการเชื่อมต่อ")
