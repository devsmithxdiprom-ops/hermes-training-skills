"""Watch บ้านกล้วยทอง lots for Hermes cron runs.

  watch.py lots                 stable lot list (used as the cron monitor script)
  watch.py check                per-lot reject rates and which lots look abnormal
  watch.py alert LOT MESSAGE [--hold]   raise an alert on the demo board
  watch.py setup                writes the cron monitor script and checks the connection

No third-party dependencies. Shares the key and server with banana-demo.
"""
import http.client
import json
import re
import tempfile
from pathlib import Path
import sys
from urllib.parse import urlsplit

BASE = Path.home() / ".config/hermes-banana-demo"
DEFAULT_URL = "https://hermes-banana-demo.devsmithxdiprom.workers.dev"


def request(method, path, payload=None):
    f = BASE / "base-url"
    url = urlsplit(f.read_text().strip() if f.is_file() else DEFAULT_URL)
    if url.scheme == "https":
        conn = http.client.HTTPSConnection(url.netloc, timeout=15)
    elif url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1"):
        conn = http.client.HTTPConnection(url.netloc, timeout=15)
    else:
        raise SystemExit("ปลายทางต้องเป็น https")
    key = BASE / "banana-key"
    if not key.is_file():
        raise SystemExit("เครื่องนี้ยังไม่ได้ตั้งค่าสิทธิ์เดโม")
    head = {"Authorization": "Bearer " + key.read_text().strip()}
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        head["Content-Type"] = "application/json; charset=utf-8"
    try:
        conn.request(method, path, body, head)
        response = conn.getresponse()
        data = json.loads(response.read() or b"{}")
        if response.status != 200:
            raise SystemExit(f"HTTP {response.status} " + data.get("error", ""))
        return data
    finally:
        conn.close()


MONITOR = '''"""Cron monitor for the banana demo: prints a stable lot list from the shared database."""
from pathlib import Path
import runpy, sys
sys.argv = ["watch.py", "lots"]
runpy.run_path(str(Path.home() / ".hermes/skills/banana-watch/scripts/watch.py"), run_name="__main__")
'''


def setup():
    target = Path.home() / ".hermes/scripts/banana_monitor.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file() or target.read_text() != MONITOR:
        target.write_text(MONITOR)
    print("สคริปต์ monitor พร้อมแล้ว: banana_monitor.py")
    try:
        n = len(request("GET", "/api/lots")["lots"])
    except SystemExit as e:
        print("เชื่อมต่อฐานข้อมูลไม่ได้:", e)
        raise SystemExit(1)
    print(f"เชื่อมต่อฐานข้อมูลได้ ตอนนี้มี {n} ล็อต")
    print("ขั้นต่อไป: สร้างหรือเปิด routine ชื่อ banana-watch")


def main():
    args = sys.argv[1:]
    if args == ["setup"]:
        setup()
        return
    if args == ["lots"]:
        # Stable output: Hermes only wakes the agent when this text changes.
        for l in request("GET", "/api/lots")["lots"]:
            print(l["lot"], l["source"], l["produced_kg"], l["rejected_kg"], sep=" | ")
        return
    if args == ["check"]:
        snapshot = request("GET", "/api/lots")
        lots = snapshot["lots"]
        limit = snapshot.get("reject_limit_pct")
        if limit is not None:
            print(f"เกณฑ์โรงงาน: ของเสียเกิน {limit}% ของยอดผลิตแต่ละล็อต")
        rate = lambda l: l["rejected_kg"] / l["produced_kg"]
        print("ล็อต | แหล่งกล้วย | ผลิต (กก.) | เสีย (กก.) | อัตราของเสีย | สถานะ")
        flagged = []
        for l in lots:
            others = [o for o in lots if o is not l]
            base = sum(o["rejected_kg"] for o in others) / sum(o["produced_kg"] for o in others) if others else 0
            odd = (l["rejected_kg"] * 100 > limit * l["produced_kg"]
                   if limit is not None else others and rate(l) >= 2 * base)
            if odd:
                flagged.append(f"{l['lot']} เสีย {rate(l):.1%} เทียบล็อตอื่นรวม {base:.1%}")
            print(l["lot"], l["source"], f"{l['produced_kg']:,}", f"{l['rejected_kg']:,}", f"{rate(l):.1%}", l["status"], sep=" | ")
        print("ผิดปกติ: " + ("; ".join(flagged) if flagged else "ไม่มี"))
        return
    if len(args) in (3, 4) and args[0] == "alert" and (len(args) == 3 or args[3] == "--hold"):
        if not re.fullmatch(r"[A-D]|P[0-9]{1,12}|[กขค][1-9][0-9]?", args[1]):
            raise SystemExit("ตรวจชื่อล็อต")
        result = request("POST", "/api/alert", {"lot": args[1], "message": args[2], "hold": len(args) == 4})
        if result.get("receipt") and (BASE / "decision-key").is_file():
            with tempfile.NamedTemporaryFile(mode="w", dir=BASE, delete=False) as f:
                f.write(result["receipt"])
            Path(f.name).replace(BASE / ("pending-" + args[1]))
            print(f"บ้านกล้วยทอง · ล็อต {args[1]}\n{args[2]}\n"
                  f"ตอบภายใน 15 นาทีด้วยข้อความใดข้อความหนึ่ง\n"
                  f"อนุมัติกักล็อต {args[1]}\nปฏิเสธกักล็อต {args[1]}")
            return
        print("HTTP 200 · หน้าจอเดโมรับแจ้งเตือนเวลา", result["received"], "น. ·", result["hold"])
        return
    raise SystemExit("ใช้: setup | lots | check | alert LOT MESSAGE [--hold]")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, ValueError, KeyError, ZeroDivisionError) as e:
        raise SystemExit(f"{type(e).__name__} ตรวจการเชื่อมต่อกับฐานข้อมูลเดโม")
