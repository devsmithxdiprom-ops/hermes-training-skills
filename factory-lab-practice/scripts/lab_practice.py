"""Factory Lab practice connector (Windows + macOS, Python 3 standard library only).

  lab_practice.py analyze                       30-day weighted analysis (read-only)
  lab_practice.py check                         per-lot reject rates; flags lots above 8%
  lab_practice.py alert LOT "MESSAGE" --hold    send an alert and ask the instructor to approve a hold
  lab_practice.py monitor                       stable lot summary + SHA-256 (Hermes cron monitor script)
  lab_practice.py setup                         write the cron monitor script and test the connection

Config directory (override with LAB_CONFIG_DIR): ~/.config/hermes-factory-lab
  base-url   default http://127.0.0.1:8765 (plain http only for 127.0.0.1 / localhost)
  api-key    sent as "Authorization: Bearer ..." and never printed
"""
import datetime
import hashlib
import http.client
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

SCENARIO = "practice"
DEFAULT_URL = "http://127.0.0.1:8765"
LOOPBACK = ("127.0.0.1", "localhost")
LOT_RE = re.compile(r"[A-D]|P[0-9]{1,12}")

# Thresholds of the fictional practice SOP.
LOT_SOP_PCT = 8      # SOP-01: a lot is abnormal when rejected * 100 > 8 * produced
WINDOW_DAYS = 30
GROUP_RATIO = 1.5    # SOP-02: group rate >= 1.5x the rest ...
GROUP_GAP = 0.01     # ... and at least 1 percentage point higher ...
GROUP_MIN_KG = 300   # ... with at least this much produced
TEMP_GAP = 10.0      # SOP-03: this many degrees above the mean of the other machines
OVERLAP = 0.8        # share of a flagged group's kg that ran inside one other group
WARN_WORDS = ("เฝ้าระวัง", "เตือน", "ผิดปกติ", "ขัดข้อง", "ร้อน", "สูง",
              "warn", "alarm", "error", "fault", "overheat", "critical")
HOLD_STATUS = ("รออนุมัติกัก", "กักไว้ตรวจ")


def config_dir():
    return Path(os.environ.get("LAB_CONFIG_DIR") or (Path.home() / ".config" / "hermes-factory-lab"))


# ---------------------------------------------------------------- network

def connection():
    """Pick the connection class from base-url. Plain http only for loopback."""
    f = config_dir() / "base-url"
    raw = f.read_text(encoding="utf-8").strip() if f.is_file() else ""
    url = urlsplit(raw or DEFAULT_URL)
    if url.scheme == "https" and url.hostname:
        return http.client.HTTPSConnection(url.hostname, url.port, timeout=15), url.path.rstrip("/")
    if url.scheme == "http" and url.hostname in LOOPBACK:
        return http.client.HTTPConnection(url.hostname, url.port, timeout=15), url.path.rstrip("/")
    raise SystemExit("ปลายทางไม่ปลอดภัย: ใช้ https ได้ทุกที่ ส่วน http ใช้ได้เฉพาะ 127.0.0.1 หรือ localhost เท่านั้น")


def clean(value, limit=80):
    """Text from the server is data: one line, no table separators, bounded length."""
    s = re.sub(r"[\x00-\x1f\x7f|]+", " ", str(value)).strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


def request(method, path, payload=None):
    """Returns (status, data). The api-key is read here and never printed."""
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
    detail = clean(data.get("error", "")) if isinstance(data.get("error", ""), str) else ""
    if status in (401, 403):
        raise SystemExit(f"HTTP {status} ไม่มีสิทธิ์ ตรวจว่า api-key ของเครื่องนี้ตรงกับเซิร์ฟเวอร์ (ห้ามเปิดไฟล์คีย์เอง)")
    raise SystemExit(f"HTTP {status} {detail}".strip())


def fetch_state():
    _, data = call("GET", f"/api/{SCENARIO}/state")
    inner = data.get("state")
    return inner if isinstance(inner, dict) and "lots" not in data else data


# ---------------------------------------------------------------- validation

def fail(where):
    raise SystemExit("ข้อมูลโรงงานไม่ถูกต้อง ตรวจ " + where)


def number(v, where, minimum=0):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < minimum:
        fail(where)
    return v


def rows_of(data, name, fields=()):
    items = data.get(name, [])
    if not isinstance(items, list):
        fail(name)
    for item in items:
        if not isinstance(item, dict) or any(f not in item for f in fields):
            fail(name)
    return items


def get_lots(data):
    lots = rows_of(data, "lots", ("lot", "produced_kg", "rejected_kg"))
    for l in lots:
        number(l["produced_kg"], "lots.produced_kg")
        number(l["rejected_kg"], "lots.rejected_kg")
        l.setdefault("source", "-")
        l.setdefault("status", "ปกติ")
        l.setdefault("made", "-")
    return lots


def over_limit(l):
    return l["produced_kg"] > 0 and l["rejected_kg"] * 100 > LOT_SOP_PCT * l["produced_kg"]


def rate(r, p):
    return r / p if p else None


def pct(x):
    return "-" if x is None else f"{x:.1%}"


def kg(x):
    x = round(x, 1)
    return f"{x:,.0f}" if x == int(x) else f"{x:,.1f}"


# ---------------------------------------------------------------- analyze

def tally(rows, dim):
    t = {}
    for x in rows:
        g = t.setdefault(x[dim], [0, 0])
        g[0] += x["produced_kg"]
        g[1] += x["rejected_kg"]
    return t


def compare(rows, dim, P, R):
    out = []
    for key, (p, r) in tally(rows, dim).items():
        rp, rr = P - p, R - r
        mine, rest = rate(r, p), rate(rr, rp)
        flagged = bool(rest is not None and mine is not None and p >= GROUP_MIN_KG
                       and r * rp >= GROUP_RATIO * rr * p and r * rp - rr * p >= GROUP_GAP * p * rp)
        out.append(dict(dim=dim, key=key, produced=p, rejected=r, rate=mine, rest_rate=rest,
                        diff_kg=None if rest is None else r - p * rest, flagged=flagged, small=p < GROUP_MIN_KG))
    out.sort(key=lambda g: (-(g["rate"] or 0), str(g["key"])))
    return out


def history_rows(data):
    hist = rows_of(data, "history", ("day", "machine", "shift", "source", "produced_kg", "rejected_kg"))
    parsed = []
    for h in hist:
        try:
            day = datetime.date.fromisoformat(str(h["day"]))
        except ValueError:
            fail("history.day")
        number(h["produced_kg"], "history.produced_kg")
        number(h["rejected_kg"], "history.rejected_kg")
        parsed.append((day, dict(h, machine=str(h["machine"]), shift=str(h["shift"]), source=str(h["source"]))))
    if not parsed:
        return [], []
    end = max(d for d, _ in parsed)
    start = end - datetime.timedelta(days=WINDOW_DAYS - 1)
    return [h for d, h in parsed if start <= d <= end], sorted({h["day"] for d, h in parsed if start <= d <= end})


def analyze(data):
    lots = get_lots(data)
    machines = rows_of(data, "machines", ("id", "name"))
    inventory = rows_of(data, "inventory", ("id", "name", "qty", "min_qty"))
    names = {str(m["id"]): str(m["name"]) for m in machines}
    rows, days = history_rows(data)
    findings, actions = [], []

    def note(text, sop, action):
        findings.append(text)
        actions.append((sop, action))

    def who(dim, key):
        text = clean(names.get(key, key)) if dim == "machine" else clean(key)
        if dim == "machine":
            return text if text.startswith("เครื่อง") else "เครื่อง " + text
        if dim == "shift":
            return text if text.startswith("กะ") else "กะ" + text
        return text

    P = sum(l["produced_kg"] for l in lots)
    R = sum(l["rejected_kg"] for l in lots)
    lot_rows = []
    for l in lots:
        others = [o for o in lots if o is not l]
        op, orr = sum(o["produced_kg"] for o in others), sum(o["rejected_kg"] for o in others)
        over = over_limit(l)
        lot_rows.append(dict(l, rate=rate(l["rejected_kg"], l["produced_kg"]), over=over))
        if over:
            note(f"ล็อต {clean(l['lot'])} · {clean(l['source'])} เสีย {kg(l['rejected_kg'])} ÷ {kg(l['produced_kg'])} กก. "
                 f"= {pct(lot_rows[-1]['rate'])} เกินเกณฑ์ {LOT_SOP_PCT}%"
                 + (f" ล็อตอื่นรวม {pct(rate(orr, op))}" if op else "") + f" สถานะ {clean(l['status'])}",
                 "SOP-01",
                 {"ปกติ": f"ขอกักล็อต {clean(l['lot'])} ให้ QC ตรวจ ต้องให้ผู้สอนอนุมัติก่อนกักจริง",
                  "รออนุมัติกัก": f"มีคำขอกักล็อต {clean(l['lot'])} แล้ว รออนุมัติ ไม่ต้องขอซ้ำ",
                  "กักไว้ตรวจ": f"ล็อต {clean(l['lot'])} ถูกกักแล้ว ส่งผลตรวจ QC ก่อนปล่อยล็อต"}.get(
                     l["status"], f"ล็อต {clean(l['lot'])} สถานะ {clean(l['status'])} ตรวจสถานะบนหน้าจอก่อนดำเนินการ"))

    hp, hr = sum(x["produced_kg"] for x in rows), sum(x["rejected_kg"] for x in rows)
    groups, flagged = {}, []
    if hp:
        for dim in ("machine", "shift", "source"):
            groups[dim] = compare(rows, dim, hp, hr)
            flagged += [g for g in groups[dim] if g["flagged"]]
        for g in flagged:
            me = who(g["dim"], g["key"])
            note(f"{me} เสีย {kg(g['rejected'])} ÷ {kg(g['produced'])} กก. = {pct(g['rate'])} ส่วนที่เหลือรวม {pct(g['rest_rate'])} "
                 f"ถ้าเสียเท่าส่วนที่เหลือจะเสียราว {kg(g['produced'] * g['rest_rate'])} กก. จริงมากกว่า {kg(g['diff_kg'])} กก. (ประวัติ {WINDOW_DAYS} วัน)",
                 "SOP-02", f"เปิดใบตรวจ {me} และสุ่มตรวจเพิ่ม ยังไม่ปรับตั้งค่าเครื่องก่อนมีผลตรวจ")
            subset = [x for x in rows if x[g["dim"]] == g["key"]]
            parts = []
            for other in ("machine", "shift", "source"):
                if other == g["dim"]:
                    continue
                for key, (p, _r) in tally(subset, other).items():
                    share = p / g["produced"]
                    if share < OVERLAP:
                        continue
                    outside = [x for x in rows if x[other] == key and x[g["dim"]] != g["key"]]
                    op, orr = sum(x["produced_kg"] for x in outside), sum(x["rejected_kg"] for x in outside)
                    you = who(other, key)
                    parts.append(f"{you} {share:.0%} (เมื่อไม่นับ {me} เสีย {pct(rate(orr, op))} จาก {kg(op)} กก.)" if op
                                 else f"{you} {share:.0%} (ไม่มีข้อมูลนอก {me} ให้เทียบ)")
            if parts:
                note(f"ยอดของ {me} ซ้อนกับ " + " และ ".join(parts) + " แยกผลของปัจจัยเหล่านี้ไม่ได้จากข้อมูลนี้",
                     "SOP-02", f"วางแผนทดลองเล็ก ๆ เพื่อแยกปัจจัย และให้หัวหน้ากะอนุมัติแผนก่อนทำ")
    if len(days) < WINDOW_DAYS:
        note(f"ประวัติมีเพียง {len(days)} วันจาก {WINDOW_DAYS} วัน เปรียบเทียบได้ไม่เต็มที่", "SOP-02",
             "ใช้ผลเปรียบเทียบเป็นแนวทางตรวจเท่านั้น ยังไม่สรุป")

    temps = {}
    for m in machines:
        t = m.get("temp", m.get("temperature"))
        if isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t):
            temps[str(m["id"])] = t
    mach_rows = []
    for m in machines:
        mid = str(m["id"])
        t = temps.get(mid)
        others = [v for k, v in temps.items() if k != mid]
        gap = t - sum(others) / len(others) if t is not None and others else None
        warn = any(w in str(m.get("status", "")).lower() for w in WARN_WORDS) or (gap is not None and gap >= TEMP_GAP)
        mach_rows.append(dict(m, temp=t, gap=gap, warn=warn))
        if warn:
            note(f"{who('machine', mid)}: สถานะ {clean(m.get('status', '-'))}"
                 + (f" อุณหภูมิ {t:g} °C สูงกว่าเครื่องอื่นเฉลี่ย {gap:.1f} °C" if gap is not None and t is not None else ""),
                 "SOP-03", f"ให้ผู้คุมเครื่องตรวจ {who('machine', mid)} หน้างานและเซนเซอร์ การหยุดเครื่องต้องให้หัวหน้ากะอนุมัติ")
    for g in flagged:
        hot = [m for m in mach_rows if g["dim"] == "machine" and str(m["id"]) == g["key"] and m["warn"]]
        if hot:
            note(f"สัญญาณสองอย่างตรงกับ {who('machine', g['key'])}: ประวัติ {WINDOW_DAYS} วันเสีย {pct(g['rate'])} (ส่วนที่เหลือ {pct(g['rest_rate'])}) "
                 f"และตอนนี้สถานะ {clean(hot[0].get('status', '-'))}"
                 + (f" อุณหภูมิ {hot[0]['temp']:g} °C" if hot[0]["temp"] is not None else "") + " พบพร้อมกัน ยังไม่ระบุสาเหตุ",
                 "SOP-02", f"จัด {who('machine', g['key'])} เป็นลำดับแรกของการตรวจ ตรวจและบันทึกผลก่อนปรับตั้งค่า")

    inv_rows = []
    for i in inventory:
        number(i["qty"], "inventory.qty"), number(i["min_qty"], "inventory.min_qty")
        state = "ต่ำกว่าขั้นต่ำ" if i["qty"] < i["min_qty"] else "ถึงขั้นต่ำ" if i["qty"] == i["min_qty"] else "พอ"
        inv_rows.append(dict(i, state=state))
        if i["qty"] < i["min_qty"]:
            note(f"{clean(i['name'])} คงเหลือ {kg(i['qty'])} {clean(i.get('unit', ''))} ต่ำกว่าขั้นต่ำ {kg(i['min_qty'])} (ขาด {kg(i['min_qty'] - i['qty'])})",
                 "SOP-04", f"ทำใบขอซื้อหรือทบทวนแผนผลิต {clean(i['name'])} ให้ผู้จัดการอนุมัติก่อนดำเนินการ")
    held = [l for l in lots if l["status"] in HOLD_STATUS]
    if held:
        note("ล็อตที่ถูกกักหรือรออนุมัติกัก: " + ", ".join(f"{clean(l['lot'])} ({clean(l['status'])})" for l in held),
             "SOP-05", "แจ้งฝ่ายขายก่อนตกลงเลื่อนส่งมอบ ออเดอร์ที่ใช้ล็อตเหล่านี้ต้องรอผลตรวจ")
    return dict(lots=lot_rows, lots_total=dict(count=len(lots), produced=P, rejected=R, rate=rate(R, P)),
                history=dict(days=days, produced=hp, rejected=hr, rate=rate(hr, hp), groups=groups),
                machines=mach_rows, inventory=inv_rows, findings=findings, actions=actions)


SOPS = {
    "SOP-01": f"ล็อตที่ของเสียเกิน {LOT_SOP_PCT}% ของยอดผลิตให้ขอกักล็อตเพื่อให้ QC ตรวจ การกักต้องให้คนอนุมัติ ห้ามส่งมอบล็อตนั้นระหว่างรอ",
    "SOP-02": f"กลุ่ม (เครื่อง กะ หรือแหล่งวัตถุดิบ) ที่อัตราของเสียถ่วงน้ำหนักตั้งแต่ {GROUP_RATIO:g} เท่าของส่วนที่เหลือ ต่างอย่างน้อย {GROUP_GAP * 100:g} จุดเปอร์เซ็นต์ และผลิตรวมอย่างน้อย {GROUP_MIN_KG} กก. ให้เปิดใบตรวจและสุ่มตรวจเพิ่ม ห้ามปรับตั้งค่าเครื่องก่อนมีผลตรวจ",
    "SOP-03": f"เครื่องที่อุณหภูมิสูงกว่าเครื่องอื่นเฉลี่ย {TEMP_GAP:g} °C ขึ้นไปหรือสถานะเตือน ให้ผู้คุมเครื่องตรวจหน้างานและเซนเซอร์ก่อน การหยุดเครื่องต้องให้หัวหน้ากะอนุมัติ",
    "SOP-04": "สต็อกต่ำกว่าขั้นต่ำ ให้ทำใบขอซื้อหรือทบทวนแผนผลิต ผู้จัดการอนุมัติก่อนดำเนินการ",
    "SOP-05": "มีล็อตที่ถูกกักหรือรออนุมัติกัก ให้แจ้งฝ่ายขายก่อนตกลงเลื่อนส่งมอบ",
}


def render(a):
    t, h = a["lots_total"], a["history"]
    out = ["โรงงานฝึกหัด (Practice · ข้อมูลสมมติ) · อ่านจากฐานข้อมูลเมื่อ " + time.strftime("%H:%M:%S"),
           "", "1) ล็อตตอนนี้",
           f"รวม {t['count']} ล็อต ผลิต {kg(t['produced'])} กก. เสีย {kg(t['rejected'])} กก. อัตราถ่วงน้ำหนัก {pct(t['rate'])}",
           "ล็อต | แหล่ง | ผลิต (กก.) | เสีย (กก.) | อัตราของเสีย | สถานะ"]
    out += [f"{clean(l['lot'])} | {clean(l['source'])} | {kg(l['produced_kg'])} | {kg(l['rejected_kg'])} | "
            f"{pct(l['rate'])}{' (เกินเกณฑ์ ' + str(LOT_SOP_PCT) + '%)' if l['over'] else ''} | {clean(l['status'])}" for l in a["lots"]]
    out += ["", "2) เครื่องจักรและอุณหภูมิ", "เครื่อง | อุณหภูมิ (°C) | สถานะ | ต่างจากเครื่องอื่นเฉลี่ย (°C)"]
    out += [f"{clean(m['name'])} | {'-' if m['temp'] is None else format(m['temp'], 'g')} | {clean(m.get('status', '-'))} | "
            f"{'-' if m['gap'] is None else format(m['gap'], '+.1f')}{' (ควรตรวจ)' if m['warn'] else ''}" for m in a["machines"]]
    out += ["", "3) วัตถุดิบเทียบขั้นต่ำ", "รายการ | คงเหลือ | ขั้นต่ำ | สถานะ"]
    out += [f"{clean(i['name'])} | {kg(i['qty'])} {clean(i.get('unit', ''))} | {kg(i['min_qty'])} | {i['state']}" for i in a["inventory"]]
    out += ["", f"4) ประวัติย้อนหลัง {WINDOW_DAYS} วัน (ถ่วงน้ำหนักด้วยกิโลกรัมที่ผลิต)"]
    if not h["days"]:
        out.append("ไม่มีข้อมูลประวัติ เปรียบเทียบเครื่อง กะ และแหล่งไม่ได้")
    else:
        out.append(f"ช่วง {h['days'][0]} ถึง {h['days'][-1]} ({len(h['days'])} วัน) ผลิต {kg(h['produced'])} กก. เสีย {kg(h['rejected'])} กก. อัตรา {pct(h['rate'])}")
        names = {str(m["id"]): m["name"] for m in a["machines"]}
        for dim, title in (("machine", "ตามเครื่อง"), ("shift", "ตามกะ"), ("source", "ตามแหล่งวัตถุดิบ")):
            out += ["", title + " (เทียบกับส่วนที่เหลือทั้งหมด)", "กลุ่ม | ผลิต (กก.) | เสีย (กก.) | อัตรา | ส่วนที่เหลือ | ผล"]
            for g in h["groups"].get(dim, []):
                name = clean(names.get(g["key"], g["key"])) if dim == "machine" else clean(g["key"])
                verdict = "เกินเกณฑ์ SOP-02" if g["flagged"] else ("ข้อมูลน้อย" if g["small"] else "-")
                out.append(f"{name} | {kg(g['produced'])} | {kg(g['rejected'])} | {pct(g['rate'])} | {pct(g['rest_rate'])} | {verdict}")
    out += ["", "ข้อค้นพบ"] + ([f"{n}. {f}" for n, f in enumerate(a["findings"], 1)] or ["ไม่พบรายการที่เกินเกณฑ์ SOP"])
    out += ["", "สิ่งที่ควรตรวจหรือทำต่อ (ตาม SOP สมมติ ยังไม่ได้ทำสิ่งใด)"]
    out += [f"{n}. [{s}] {x}" for n, (s, x) in enumerate(a["actions"], 1)] or ["ติดตามต่อ ไม่มีรายการเกินเกณฑ์"]
    used = sorted({s for s, _ in a["actions"]})
    if used:
        out += ["", "SOP ที่อ้าง (สมมติเพื่อการสอน)"] + [f"{k}: {SOPS[k]}" for k in used]
    out += ["", "หมายเหตุ: ตัวเลขบอกว่าอะไรเกิดขึ้นพร้อมกัน (correlation) ไม่ได้พิสูจน์สาเหตุ (causation) ข้อเสนอคือสิ่งที่ควรตรวจ ไม่ใช่คำวินิจฉัย",
            "ยังไม่ได้ดำเนินการใด ๆ การกักล็อตต้องให้ผู้สอนอนุมัติ", "— จบรายงาน —"]
    return "\n".join(out)


# ---------------------------------------------------------------- check / monitor

def cmd_check():
    lots = get_lots(fetch_state())
    print(f"เกณฑ์โรงงาน: ของเสียเกิน {LOT_SOP_PCT}% ของยอดผลิตแต่ละล็อต")
    print("ล็อต | แหล่ง | ผลิต (กก.) | เสีย (กก.) | อัตราของเสีย | สถานะ")
    flagged = []
    for l in lots:
        r = rate(l["rejected_kg"], l["produced_kg"])
        over = over_limit(l)
        if over:
            others = [o for o in lots if o is not l]
            op, orr = sum(o["produced_kg"] for o in others), sum(o["rejected_kg"] for o in others)
            flagged.append(f"{clean(l['lot'])} เสีย {pct(r)} เทียบล็อตอื่นรวม {pct(rate(orr, op))} สถานะ {clean(l['status'])}")
        print(clean(l["lot"]), clean(l["source"]), kg(l["produced_kg"]), kg(l["rejected_kg"]), pct(r) + (" (เกินเกณฑ์)" if over else ""),
              clean(l["status"]), sep=" | ")
    print("ผิดปกติ: " + ("; ".join(flagged) if flagged else "ไม่มี"))


def cmd_monitor():
    """Stable output: Hermes only wakes the agent when this text changes (status is not included)."""
    lots = get_lots(fetch_state())
    lines = sorted(f"{clean(l['lot'])} | {clean(l['source'])} | {kg(l['produced_kg'])} | {kg(l['rejected_kg'])}" for l in lots)
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    print(f"lots: {len(lines)}")
    print(*lines, sep="\n") if lines else None
    print("sha256:", digest)


def hermes_home():
    """Where Hermes keeps skills and scripts: HERMES_HOME, else %LOCALAPPDATA%\\hermes on Windows, else ~/.hermes."""
    custom = os.environ.get("HERMES_HOME", "").strip()
    if custom:
        return Path(os.path.expanduser(os.path.expandvars(custom)))
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "hermes"
    return Path.home() / ".hermes"


MONITOR = '''"""Cron monitor for the Factory Lab practice: prints a stable lot summary from the database."""
from pathlib import Path
import runpy, sys
sys.argv = ["lab_practice.py", "monitor"]
runpy.run_path(str(Path(__file__).resolve().parents[1] / "skills" / "factory-lab-practice" / "scripts" / "lab_practice.py"), run_name="__main__")
'''


def cmd_setup():
    target = hermes_home() / "scripts" / "factory_lab_monitor.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file() or target.read_text(encoding="utf-8") != MONITOR:
        target.write_text(MONITOR, encoding="utf-8")
    print("สคริปต์ monitor พร้อมแล้ว: factory_lab_monitor.py")
    try:
        n = len(get_lots(fetch_state()))
    except SystemExit as e:
        print("เชื่อมต่อฐานข้อมูลไม่ได้:", e)
        raise SystemExit(1)
    print(f"เชื่อมต่อฐานข้อมูลได้ ตอนนี้มี {n} ล็อต")
    print("ขั้นต่อไป: สร้างหรือเปิด routine ชื่อ factory-lab-watch")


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


def cmd_alert(lot, message):
    lot = lot.strip().upper()
    if not LOT_RE.fullmatch(lot):
        raise SystemExit("ชื่อล็อตไม่ถูกต้อง ใช้ A–D หรือ P ตามด้วยตัวเลข เช่น D หรือ P1")
    if not 1 <= len(message) <= 300:
        raise SystemExit(f"ข้อความแจ้งเตือนต้องยาว 1–300 ตัวอักษร (ตอนนี้ {len(message)})")
    status, data = call("POST", f"/api/{SCENARIO}/alert", dict(
        target_id=lot, message=message, title=f"แจ้งเตือนล็อต {lot}", proposed_action="กักล็อตไว้ตรวจ", require_approval=True),
        allow=(200, 409))
    if status == 409:
        raise SystemExit(f"แจ้งเตือนของล็อต {lot} ถูกส่งไปแล้ว (แจ้งได้ครั้งเดียวต่อล็อตจนกว่าผู้สอนจะรีเซ็ตข้อมูล) ไม่ส่งซ้ำ")
    receipt = data.get("receipt")
    if not data.get("ok") or not isinstance(receipt, str) or not receipt:
        raise SystemExit("เซิร์ฟเวอร์ไม่ส่งรหัสคำขอกลับมา ตรวจสถานะบนหน้าจอก่อนลองใหม่")
    save_receipt(SCENARIO, lot, receipt)
    until = expiry_text(data.get("expires_at"))
    print(f"ส่งแจ้งเตือนล็อต {lot} แล้ว · สถานะ {clean(data.get('status', 'pending'))}" + (f" · หมดอายุ {until} น." if until else ""))
    print(message)
    print("ตอบในแชต Telegram ส่วนตัวกับบอทด้วยข้อความใดข้อความหนึ่ง (หรือใช้ปุ่มสำรองบนหน้าเว็บ)")
    print(f"อนุมัติกักล็อต {lot}")
    print(f"ปฏิเสธกักล็อต {lot}")


USAGE = 'ใช้: analyze | check | monitor | setup | alert LOT "ข้อความ" --hold'


def main():
    args = sys.argv[1:]
    if args == ["analyze"]:
        print(render(analyze(fetch_state())))
    elif args == ["check"]:
        cmd_check()
    elif args == ["monitor"]:
        cmd_monitor()
    elif args == ["setup"]:
        cmd_setup()
    elif len(args) == 4 and args[0] == "alert" and args[3] == "--hold":
        cmd_alert(args[1], args[2])
    else:
        raise SystemExit(USAGE)


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, ZeroDivisionError) as e:
        raise SystemExit(f"{type(e).__name__} ตรวจว่าเปิดโปรแกรม Manufacturing Software แล้ว และตรวจการเชื่อมต่อ")
