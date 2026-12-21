"""Handle decisions only after Hermes has admitted the sender."""
import asyncio
import http.client
import json
import re
from pathlib import Path

BASE = Path.home() / ".config/hermes-banana-demo"
HOST = "hermes-banana-demo.devsmithxdiprom.workers.dev"
COMMAND = re.compile(r"(อนุมัติ|ปฏิเสธ)กักล็อต\s*([A-Da-d]|[Pp][0-9]{1,12}|[กขค][1-9][0-9]?)")


def decide(lot, action):
    receipt_file = BASE / ("pending-" + lot)
    if not receipt_file.is_file():
        return f"ไม่พบคำขอกักล็อต {lot} บนเครื่องนี้ กรุณาตรวจ Dashboard"
    receipt = receipt_file.read_text().strip()
    key = (BASE / "decision-key").read_text().strip()
    conn = http.client.HTTPSConnection(HOST, timeout=5)
    try:
        conn.request("POST", "/api/telegram/decision", json.dumps(
            dict(lot=lot, receipt=receipt, action=action)),
            {"Content-Type": "application/json", "Authorization": "Bearer " + key})
        response = conn.getresponse()
        if response.status == 409:
            return f"คำขอกักล็อต {lot} หมดอายุหรือมีผู้ตัดสินใจแล้ว กรุณาตรวจ Dashboard"
        if response.status != 200:
            raise ValueError("Decision unavailable")
        data = json.loads(response.read())
        if not data.get("ok") or data["lot"] != lot:
            raise ValueError("Invalid response")
        verb = "อนุมัติให้กัก" if action == "approve" else "ปฏิเสธการกัก"
        return f"บ้านกล้วยทอง · {verb}ล็อต {lot} แล้ว\nสถานะในฐานข้อมูล: {data['status']}"
    finally:
        conn.close()


async def receive(*, platform, source, text, **kwargs):
    match = COMMAND.fullmatch(text.strip()) if platform == "telegram" else None
    if not match:
        return
    reply = "คำสั่งนี้ใช้ได้เฉพาะในแชตส่วนตัวของผู้สอนที่ตั้งค่าไว้"
    try:
        owner = (BASE / "telegram-owner").read_text().strip()
        if (owner.isascii() and owner.isdigit() and int(owner) > 0
                and source.get("chat_type") == "dm" and not source.get("is_bot")
                and str(source.get("user_id")) == owner == str(source.get("chat_id"))):
            action = "approve" if match[1] == "อนุมัติ" else "reject"
            reply = await asyncio.to_thread(decide, match[2].upper(), action)
    except (OSError, ValueError, http.client.HTTPException, KeyError, TypeError):
        reply = "ยังยืนยันผลไม่ได้ กรุณาตรวจสถานะใน Dashboard ก่อนลองอีกครั้ง"
    return {"action": "handled", "reply": reply}


def register(ctx):
    ctx.register_hook("post_gateway_admission", receive)
