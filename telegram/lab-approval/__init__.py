"""Handle Factory Lab decisions only after Hermes has admitted the sender.

Config directory (override with LAB_CONFIG_DIR): ~/.config/hermes-factory-lab
  base-url        default http://127.0.0.1:8765 (plain http only for 127.0.0.1 / localhost)
  decision-key    sent as "Authorization: Bearer ..." (this plugin never reads api-key)
  telegram-owner  positive integer Telegram user id of the instructor
  pending-<scenario>-<TARGET>   receipt saved by the skills when an alert asks for approval
"""
import asyncio
import http.client
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_URL = "http://127.0.0.1:8765"
LOOPBACK = ("127.0.0.1", "localhost")
COMMAND = re.compile(r"^(อนุมัติ|ปฏิเสธ)(กักล็อต|สั่งซื้อ|ปรับแผน|แจ้งซ่อม)\s*([A-Za-z0-9][A-Za-z0-9-]{0,20})$")
SCENARIO_OF = {"กักล็อต": "practice", "สั่งซื้อ": "plastic", "ปรับแผน": "food", "แจ้งซ่อม": "furniture"}
VERB_OF = {v: k for k, v in SCENARIO_OF.items()}
NAME_OF = {"practice": "โรงงานฝึกหัด", "plastic": "สยามพลาสติก", "food": "พิษณุโลกฟู้ดโปรดักส์", "furniture": "นอร์ทเทิร์นเฟอร์นิเจอร์"}
LOT_RE = re.compile(r"[A-D]|P[0-9]{1,12}")
TARGET_RE = re.compile(r"[A-Z0-9][A-Z0-9-]{0,20}")


def config_dir():
    return Path(os.environ.get("LAB_CONFIG_DIR") or (Path.home() / ".config" / "hermes-factory-lab"))


def connection():
    f = config_dir() / "base-url"
    raw = f.read_text(encoding="utf-8").strip() if f.is_file() else ""
    url = urlsplit(raw or DEFAULT_URL)
    if url.scheme == "https" and url.hostname:
        return http.client.HTTPSConnection(url.hostname, url.port, timeout=5), url.path.rstrip("/")
    if url.scheme == "http" and url.hostname in LOOPBACK:
        return http.client.HTTPConnection(url.hostname, url.port, timeout=5), url.path.rstrip("/")
    raise ValueError("unsafe base-url")


def decide(scenario, target_id, action):
    """Send one decision to the backend and return the Thai reply. Synchronous (safe to call from tests)."""
    if scenario not in NAME_OF or action not in ("approve", "reject"):
        raise ValueError("bad decision")
    target = str(target_id).strip().upper()
    verb = VERB_OF[scenario]
    if not TARGET_RE.fullmatch(target) or (scenario == "practice" and not LOT_RE.fullmatch(target)):
        return f"ชื่อรายการ {target_id} ไม่ถูกต้อง กรุณาตรวจชื่อที่แจ้งเตือนแล้วลองอีกครั้ง"
    receipt_file = config_dir() / f"pending-{scenario}-{target}"
    if not receipt_file.is_file():
        return f"ไม่พบคำขอ{verb} {target} บนเครื่องนี้ กรุณาตรวจหน้าโรงงาน"
    receipt = receipt_file.read_text(encoding="utf-8").strip()
    key = (config_dir() / "decision-key").read_text(encoding="utf-8").strip()
    if not receipt or not key:
        raise ValueError("empty receipt or key")
    conn, prefix = connection()
    try:
        conn.request("POST", f"{prefix}/api/{scenario}/decision",
                     json.dumps(dict(target_id=target, receipt=receipt, action=action)).encode("utf-8"),
                     {"Content-Type": "application/json; charset=utf-8", "Authorization": "Bearer " + key})
        response = conn.getresponse()
        raw = response.read()
    finally:
        conn.close()
    if response.status == 409:
        receipt_file.unlink(missing_ok=True)
        return f"คำขอ{verb} {target} หมดอายุหรือมีผู้ตัดสินใจแล้ว กรุณาตรวจหน้าโรงงาน"
    if response.status != 200:
        raise ValueError("decision unavailable")
    data = json.loads(raw or b"{}")
    if not isinstance(data, dict) or not data.get("ok") or str(data.get("target_id", "")).upper() != target:
        raise ValueError("invalid response")
    receipt_file.unlink(missing_ok=True)
    said = "อนุมัติ" if action == "approve" else "ปฏิเสธ"
    return f"{NAME_OF[scenario]} · {said}{verb} {target} แล้ว\nสถานะในฐานข้อมูล: {data.get('status', '-')}"


async def receive(*, platform, source, text, **kwargs):
    match = COMMAND.fullmatch((text or "").strip()) if platform == "telegram" else None
    if not match:
        return
    reply = "คำสั่งนี้ใช้ได้เฉพาะในแชตส่วนตัวของผู้สอนที่ตั้งค่าไว้"
    try:
        source = source or {}
        owner = (config_dir() / "telegram-owner").read_text(encoding="utf-8").strip()
        if (owner.isascii() and owner.isdigit() and int(owner) > 0
                and source.get("chat_type") == "dm" and not source.get("is_bot")
                and str(source.get("user_id")) == owner == str(source.get("chat_id"))):
            action = "approve" if match[1] == "อนุมัติ" else "reject"
            reply = await asyncio.to_thread(decide, SCENARIO_OF[match[2]], match[3].upper(), action)
    except (OSError, ValueError, http.client.HTTPException, KeyError, TypeError):
        reply = "ยังยืนยันผลไม่ได้ กรุณาตรวจสถานะบนหน้าโรงงานก่อนลองอีกครั้ง"
    return {"action": "handled", "reply": reply}


def register(ctx):
    ctx.register_hook("post_gateway_admission", receive)
