"""Bind the paused instructor routine to a single locally approved Telegram DM."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

home = Path.home() / ".hermes"
cfg = Path.home() / ".config/hermes-banana-demo"


def read_json(path):
    return json.loads(path.read_text()) if path.exists() else {}


def bind():
    state = read_json(home / "gateway_state.json")
    if state.get("platforms", {}).get("telegram", {}).get("state") != "connected":
        sys.exit("ยังไม่พบ Telegram ใน Gateway")
    allowed = set(read_json(home / "pairing/telegram-approved.json"))
    allowed.update(read_json(home / "platforms/pairing/telegram-approved.json"))
    for line in (home / ".env").read_text().splitlines():
        if line.startswith("TELEGRAM_ALLOWED_USERS="):
            allowed.update(re.split(r"[,\s]+", line.partition("=")[2].strip().strip("\"'")))
    allowed.discard("")
    if len(allowed) != 1 or not re.fullmatch("[1-9][0-9]+", next(iter(allowed))):
        sys.exit("ต้องตรวจสอบบัญชีผู้สอนก่อน ไม่พบผู้ใช้ Telegram ที่ระบุได้เพียงบัญชีเดียว")
    owner = next(iter(allowed))
    target = cfg / "telegram-owner"
    if target.exists() and target.read_text().strip() != owner:
        sys.exit("บัญชีไม่ตรงกับผู้สอนเดิม")
    jobs = [j for j in read_json(home / "cron/jobs.json")["jobs"] if j["name"] == "banana-watch"]
    if len(jobs) != 1 or jobs[0].get("state") != "paused":
        sys.exit("ตรวจว่ามี banana-watch เพียงงานเดียวและอยู่ในสถานะ paused")
    if not (cfg / "decision-key").is_file():
        sys.exit("ยังไม่ได้ตั้งค่าสิทธิ์อนุมัติ")
    subprocess.run(["hermes", "cron", "edit", jobs[0]["id"], "--deliver", "telegram:" + owner,
                    "--no-wrap-response", "--failure-deliver", "local"], check=True, stdout=subprocess.DEVNULL)
    with tempfile.NamedTemporaryFile("w", dir=cfg, delete=False) as f:
        f.write(owner)
    os.replace(f.name, target)
    print("ตั้งค่าผู้สอนแล้ว งานยังหยุดอยู่")


if __name__ == "__main__":
    bind()
