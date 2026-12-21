"""Instructor demo: read-only analysis of the simulated บ้านกล้วยทอง factory.

  factory.py analyze [--json]       GET /api/factory, then a deterministic Thai report
  factory.py analyze --fixture F    same analysis on a local JSON file (offline fallback, labelled as a sample)

This script never writes. It makes one GET and nothing else: the simulator is driven only from the
authenticated /factory page in the instructor's browser (receive, create, produce, start, pause, step,
incident, reset). No third-party dependencies. Shares ~/.config/hermes-banana-demo/banana-key and the
optional base-url override with banana-demo and banana-watch.
"""
import datetime
import http.client
import json
import math
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

BASE = Path.home() / ".config/hermes-banana-demo"
DEFAULT_URL = "https://hermes-banana-demo.devsmithxdiprom.workers.dev"

# Thresholds of the fictional SOP. LOT_SOP_PCT must match the banana-watch alert threshold.
LOT_SOP_PCT = 8          # SOP-01: a lot is abnormal when rejected/produced is above this percent
WINDOW_DAYS = 30
GROUP_RATIO = 1.5        # SOP-02: group rate >= 1.5x the rate of everything else ...
GROUP_GAP = 0.01         # ... and at least 1 percentage point higher ...
GROUP_MIN_KG = 300       # ... with at least this much produced (SOP-06 below it)
TEMP_GAP = 10.0          # SOP-03: machine this many degrees above the mean of the other machines
OVERLAP = 0.8            # SOP-07: share of a flagged group's kg that ran inside one other group
WARN_WORDS = ("เฝ้าระวัง", "เตือน", "ผิดปกติ", "ขัดข้อง", "ร้อน", "สูง", "warn", "alarm", "error", "fault", "overheat", "critical")
HOLD_STATUS = ("รออนุมัติกัก", "กักไว้ตรวจ")


def server():
    f = BASE / "base-url"
    url = urlsplit(f.read_text().strip() if f.is_file() else DEFAULT_URL)
    if url.scheme == "https":
        return http.client.HTTPSConnection(url.netloc, timeout=15)
    if url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1"):
        return http.client.HTTPConnection(url.netloc, timeout=15)
    raise SystemExit("ปลายทางต้องเป็น https")


def fetch(path):
    """The only network call in this script: an authenticated GET."""
    key_file = BASE / "banana-key"
    if not key_file.is_file():
        raise SystemExit("เครื่องนี้ยังไม่ได้ตั้งค่าสิทธิ์เดโม ให้ใช้คำสั่งตั้งค่าสำหรับผู้สอน")
    conn = server()
    try:
        conn.request("GET", path, None, {"Authorization": "Bearer " + key_file.read_text().strip()})
        response = conn.getresponse()
        data = json.loads(response.read() or b"{}")
        if response.status != 200:
            raise SystemExit(f"HTTP {response.status} " + clean(data.get("error", "ตรวจสิทธิ์ของเครื่องผู้สอน")))
        return data
    finally:
        conn.close()


def clean(value, limit=60):
    """Text from the database is data: one line, no table separators, bounded length."""
    s = re.sub(r"[\x00-\x1f\x7f|]+", " ", str(value)).strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


# ---------------------------------------------------------------- validation

def fail(where):
    raise SystemExit("ข้อมูลโรงงานไม่ถูกต้อง ตรวจ " + where)


def number(v, where, minimum=0):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < minimum:
        fail(where)
    return v


def string(v, where):
    if not isinstance(v, str) or not v.strip():
        fail(where)
    return v


def ident(v, where):
    if isinstance(v, bool) or not isinstance(v, (str, int)) or str(v).strip() == "":
        fail(where)
    return str(v)


def table(data, name, fields):
    items = data.get(name)
    if not isinstance(items, list):
        fail(name)
    for item in items:
        if not isinstance(item, dict) or any(f not in item for f in fields):
            fail(name)
    return items


def validate(data):
    if not isinstance(data, dict):
        fail("รูปแบบข้อมูล")
    lots = table(data, "lots", ("lot", "made", "source", "produced_kg", "rejected_kg", "status"))
    inventory = table(data, "inventory", ("id", "name", "qty", "unit", "min_qty"))
    machines = table(data, "machines", ("id", "name", "temp", "status"))
    orders = table(data, "orders", ("id", "product", "qty", "status"))
    history = table(data, "history", ("day", "machine", "shift", "source", "produced_kg", "rejected_kg"))
    sim = data.get("simulation")
    if not isinstance(sim, dict) or not isinstance(sim.get("running"), bool):
        fail("simulation")
    number(sim.get("step"), "simulation.step")
    for l in lots:
        string(l["lot"], "lots.lot"), string(l["source"], "lots.source"), string(l["made"], "lots.made")
        if number(l["rejected_kg"], "lots.rejected_kg") > number(l["produced_kg"], "lots.produced_kg"):
            fail("lots (ของเสียมากกว่ายอดผลิต)")
    for i in inventory:
        ident(i["id"], "inventory.id"), string(i["name"], "inventory.name")
        number(i["qty"], "inventory.qty"), number(i["min_qty"], "inventory.min_qty")
    for m in machines:
        ident(m["id"], "machines.id"), string(m["name"], "machines.name"), number(m["temp"], "machines.temp", -273)
    for o in orders:
        ident(o["id"], "orders.id"), string(o["product"], "orders.product"), number(o["qty"], "orders.qty")
    for h in history:
        try:
            datetime.date.fromisoformat(string(h["day"], "history.day"))
        except ValueError:
            fail("history.day")
        ident(h["machine"], "history.machine"), ident(h["shift"], "history.shift"), string(h["source"], "history.source")
        if number(h["rejected_kg"], "history.rejected_kg") > number(h["produced_kg"], "history.produced_kg"):
            fail("history (ของเสียมากกว่ายอดผลิต)")
    return data


# ---------------------------------------------------------------- analysis

def rate(r, p):
    return r / p if p else None


def pct(x):
    return "-" if x is None else f"{x:.1%}"


def kg(x):
    x = round(x, 1)
    return f"{x:,.0f}" if x == int(x) else f"{x:,.1f}"


def tally(rows, dim):
    t = {}
    for x in rows:
        g = t.setdefault(x[dim], [0, 0])
        g[0] += x["produced_kg"]
        g[1] += x["rejected_kg"]
    return t


def compare(rows, dim, P, R):
    """Each group against everything else, weighted by produced kg (sum rejected / sum produced)."""
    out = []
    for key, (p, r) in tally(rows, dim).items():
        rp, rr = P - p, R - r
        mine, rest = rate(r, p), rate(rr, rp)
        flagged = bool(rest is not None and mine is not None and p >= GROUP_MIN_KG
                       and r * rp >= GROUP_RATIO * rr * p and r * rp - rr * p >= GROUP_GAP * p * rp)
        out.append(dict(dim=dim, key=key, produced=p, rejected=r, rate=mine, rest_rate=rest,
                        diff_kg=None if rest is None else r - p * rest, flagged=flagged, small=p < GROUP_MIN_KG))
    out.sort(key=lambda g: (-(g["rate"] or 0), g["key"]))
    return out


def analyze(data):
    validate(data)
    lots, machines = data["lots"], data["machines"]
    names = {str(m["id"]): m["name"] for m in machines}
    label = lambda dim, key: clean(names.get(key, key)) if dim == "machine" else clean(key)

    def who(dim, key):
        text = label(dim, key)
        if dim == "machine":
            return text if text.startswith("เครื่อง") else "เครื่อง " + text
        if dim == "shift":
            return text if text.startswith("กะ") else "กะ" + text
        return text
    result = dict(simulation=data["simulation"], findings=[], actions=[])

    def note(finding, sop, action):
        result["findings"].append(finding)
        result["actions"].append((sop, action))

    # --- lots (current database state)
    P = sum(l["produced_kg"] for l in lots)
    R = sum(l["rejected_kg"] for l in lots)
    result["lots_total"] = dict(count=len(lots), produced=P, rejected=R, rate=rate(R, P))
    window_end = max((datetime.date.fromisoformat(h["day"]) for h in data["history"]), default=None)
    rows = []
    if window_end:
        start = window_end - datetime.timedelta(days=WINDOW_DAYS - 1)
        for h in data["history"]:
            if start <= datetime.date.fromisoformat(h["day"]) <= window_end:
                rows.append(dict(h, machine=str(h["machine"]), shift=str(h["shift"])))
    lot_rows = []
    for l in lots:
        others = [o for o in lots if o is not l]
        op, orr = sum(o["produced_kg"] for o in others), sum(o["rejected_kg"] for o in others)
        over = l["produced_kg"] > 0 and l["rejected_kg"] * 100 > LOT_SOP_PCT * l["produced_kg"]
        lot_rows.append(dict(l, rate=rate(l["rejected_kg"], l["produced_kg"]), others_rate=rate(orr, op), over=over))
        if not over:
            continue
        compare_text = f" ล็อตอื่นรวม {pct(rate(orr, op))}" if op else ""
        finding = (f"ล็อต {clean(l['lot'])} · {clean(l['source'])} เสีย {kg(l['rejected_kg'])} ÷ {kg(l['produced_kg'])} กก. "
                   f"= {pct(lot_rows[-1]['rate'])} เกินเกณฑ์ {LOT_SOP_PCT}%{compare_text} สถานะ {clean(l['status'])}")
        if l["status"] == "ปกติ":
            action = f"ขอกักล็อต {clean(l['lot'])} ให้ QC ตรวจ ต้องให้ผู้สอนอนุมัติก่อนกักจริง และตรวจบันทึกการผลิตของวันที่ผลิต"
        elif l["status"] == "รออนุมัติกัก":
            action = f"มีคำขอกักล็อต {clean(l['lot'])} แล้ว รอผู้สอนอนุมัติ ไม่ต้องขอซ้ำ"
        elif l["status"] == "กักไว้ตรวจ":
            action = f"ล็อต {clean(l['lot'])} ถูกกักไว้แล้ว ส่งผลตรวจ QC ก่อนปล่อยล็อต"
        else:
            action = f"ล็อต {clean(l['lot'])} สถานะ {clean(l['status'])} ให้ผู้สอนตรวจสถานะบนหน้าจอเดโมก่อนดำเนินการ"
        note(finding, "SOP-01", action)
    result["lots"] = lot_rows

    # --- 30-day history
    hp, hr = sum(x["produced_kg"] for x in rows), sum(x["rejected_kg"] for x in rows)
    days = sorted({x["day"] for x in rows})
    result["history"] = dict(days=len(days), first=days[0] if days else None, last=days[-1] if days else None,
                             produced=hp, rejected=hr, rate=rate(hr, hp), groups={}, overlaps=[])
    flagged = []
    if window_end and hp:
        recent = [x for x in rows if datetime.date.fromisoformat(x["day"]) > window_end - datetime.timedelta(days=7)]
        earlier = [x for x in rows if x not in recent]
        result["history"]["recent7"] = rate(sum(x["rejected_kg"] for x in recent), sum(x["produced_kg"] for x in recent))
        result["history"]["earlier"] = rate(sum(x["rejected_kg"] for x in earlier), sum(x["produced_kg"] for x in earlier))
        for dim in ("machine", "shift", "source"):
            groups = compare(rows, dim, hp, hr)
            result["history"]["groups"][dim] = groups
            flagged += [g for g in groups if g["flagged"]]
        for g in flagged:
            me = who(g["dim"], g["key"])
            note(f"{me} เสีย {kg(g['rejected'])} ÷ {kg(g['produced'])} กก. = {pct(g['rate'])} "
                 f"ส่วนที่เหลือรวม {pct(g['rest_rate'])} ถ้าเสียเท่าส่วนที่เหลือจะเสียราว {kg(g['produced'] * g['rest_rate'])} กก. "
                 f"จริงมากกว่า {kg(g['diff_kg'])} กก. (ประวัติ {WINDOW_DAYS} วัน)",
                 "SOP-02", f"เปิดใบตรวจสอบ {me} และสุ่มตรวจเพิ่ม ยังไม่ปรับตั้งค่าเครื่องก่อนมีผลตรวจ")
            subset = [x for x in rows if x[g["dim"]] == g["key"]]
            inside, outside_text, partners = [], [], []
            for other in ("machine", "shift", "source"):
                if other == g["dim"]:
                    continue
                for key, (p, r) in tally(subset, other).items():
                    share = p / g["produced"]
                    if share < OVERLAP:
                        continue
                    outside = [x for x in rows if x[other] == key and x[g["dim"]] != g["key"]]
                    op, orr = sum(x["produced_kg"] for x in outside), sum(x["rejected_kg"] for x in outside)
                    result["history"]["overlaps"].append(dict(a=(g["dim"], g["key"]), b=(other, key), share=share,
                                                              outside_rate=rate(orr, op), outside_kg=op))
                    you = who(other, key)
                    partners.append(you)
                    inside.append(f"{you} {share:.0%}")
                    outside_text.append(f"{you} เมื่อไม่นับ {me} เสีย {pct(rate(orr, op))} จาก {kg(op)} กก."
                                        if op else f"ไม่มีข้อมูลของ {me} นอก {you} ให้เทียบ")
            if inside:
                note(f"ยอดของ {me} อยู่ใน " + " และ ".join(inside) + " จึงแยกผลของปัจจัยเหล่านี้ไม่ได้จากข้อมูลนี้ ส่วน" + " ส่วน".join(outside_text),
                     "SOP-07", f"วางแผนทดลองเล็ก ๆ เพื่อแยกปัจจัย เช่น {me} บนเครื่องหรือกะอื่น หรือ {' / '.join(partners)} กับของเดิม ให้หัวหน้ากะอนุมัติแผนก่อนทำ")
        small = [g for dim in result["history"]["groups"].values() for g in dim if g["small"] and g["rate"] is not None
                 and g["rest_rate"] is not None and g["rate"] > 2 * g["rest_rate"] and not g["flagged"]]
        for g in small:
            note(f"{who(g['dim'], g['key'])} ผลิตเพียง {kg(g['produced'])} กก. (ต่ำกว่า {GROUP_MIN_KG} กก.) อัตรา {pct(g['rate'])} "
                 f"ส่วนที่เหลือ {pct(g['rest_rate'])} ข้อมูลน้อยเกินสรุป",
                 "SOP-06", f"ยังไม่สรุปเรื่อง {who(g['dim'], g['key'])} เก็บข้อมูลต่ออย่างน้อยจนถึง {GROUP_MIN_KG} กก.")
    if len(days) < WINDOW_DAYS:
        note(f"ประวัติมีเพียง {len(days)} วันจาก {WINDOW_DAYS} วัน การเปรียบเทียบอาจไม่แสดงรูปแบบจริง",
             "SOP-06", "ใช้ผลเปรียบเทียบเป็นแนวทางตรวจเท่านั้น ยังไม่สรุป")

    # --- machines
    temps = {m["id"]: m["temp"] for m in machines}
    mach_rows = []
    for m in machines:
        others = [t for i, t in temps.items() if i != m["id"]]
        gap = m["temp"] - sum(others) / len(others) if others else None
        warn = any(w in str(m["status"]).lower() for w in WARN_WORDS) or (gap is not None and gap >= TEMP_GAP)
        mach_rows.append(dict(m, gap=gap, warn=warn))
        if warn:
            reason = f"สถานะ {clean(m['status'])}" + (f" อุณหภูมิ {m['temp']:g} °C สูงกว่าเครื่องอื่นเฉลี่ย {gap:.1f} °C" if gap is not None else "")
            note(f"{who('machine', str(m['id']))}: {reason}", "SOP-03",
                 f"ให้ผู้คุมเครื่องตรวจ{who('machine', str(m['id']))} หน้างานและเซนเซอร์ การหยุดเครื่องต้องให้หัวหน้ากะอนุมัติ")
    result["machines"] = mach_rows
    for g in flagged:
        hot = [m for m in mach_rows if g["dim"] == "machine" and str(m["id"]) == g["key"] and m["warn"]]
        if hot:
            note(f"สัญญาณสองอย่างตรงกับ {who('machine', g['key'])}: ประวัติ {WINDOW_DAYS} วันเสีย {pct(g['rate'])} (ส่วนที่เหลือ {pct(g['rest_rate'])}) "
                 f"และตอนนี้สถานะ {clean(hot[0]['status'])} อุณหภูมิ {hot[0]['temp']:g} °C พบพร้อมกัน ยังไม่ระบุสาเหตุ",
                 "SOP-02", f"จัดให้ {who('machine', g['key'])} เป็นลำดับแรกของการตรวจ (ทั้งสองสัญญาณพบที่เครื่องเดียวกัน) ตรวจและบันทึกผลก่อนปรับตั้งค่า")

    # --- inventory: the simulator defines low stock as qty < min_qty
    inv_rows = []
    for i in data["inventory"]:
        state = ("ต่ำกว่าขั้นต่ำ" if i["qty"] < i["min_qty"] else "ถึงขั้นต่ำ" if i["qty"] == i["min_qty"] else "พอ")
        inv_rows.append(dict(i, state=state))
        if i["qty"] < i["min_qty"]:
            what = ("ทบทวนแผนผลิตและออเดอร์ค้าง" if str(i["id"]) == "fg" else f"ทำใบขอซื้อ {clean(i['name'])}")
            note(f"{clean(i['name'])} คงเหลือ {kg(i['qty'])} {clean(i['unit'])} ต่ำกว่าขั้นต่ำ {kg(i['min_qty'])} (ขาด {kg(i['min_qty'] - i['qty'])})",
                 "SOP-04", f"{what} ให้ผู้จัดการอนุมัติก่อนดำเนินการ")
    result["inventory"] = inv_rows

    # --- orders and held lots
    counts = {}
    for o in data["orders"]:
        counts[o["status"]] = counts.get(o["status"], 0) + 1
    pending = [o for o in data["orders"] if o["status"] == "รอผลิต"]
    result["orders"] = dict(count=len(data["orders"]), by_status=counts, pending_kg=sum(o["qty"] for o in pending),
                            rows=sorted(data["orders"], key=lambda o: (o["status"] != "รอผลิต", str(o["id"]))))
    raw = next((i for i in data["inventory"] if str(i["id"]) == "raw"), None)
    if raw and pending and sum(o["qty"] for o in pending) > raw["qty"]:
        note(f"ออเดอร์ที่รอผลิต {len(pending)} ใบ รวม {kg(sum(o['qty'] for o in pending))} กก. มากกว่า{clean(raw['name'])}คงเหลือ {kg(raw['qty'])} {clean(raw['unit'])} "
             f"(ระบบจำลองใช้วัตถุดิบ 1 กก. ต่อยอดผลิต 1 กก.)",
             "SOP-04", f"ทำใบขอซื้อ{clean(raw['name'])}เพิ่มก่อนสั่งผลิตใบที่เหลือ ให้ผู้จัดการอนุมัติ")
    held = [l for l in lots if l["status"] in HOLD_STATUS]
    if held:
        note("ล็อตที่ถูกกักหรือรออนุมัติกัก: " + ", ".join(f"{clean(l['lot'])} ({clean(l['status'])})" for l in held),
             "SOP-05", "แจ้งฝ่ายขายก่อนตกลงเลื่อนส่งมอบ ออเดอร์ที่ใช้ล็อตเหล่านี้ต้องรอผลตรวจ")
    return result


SOPS = {
    "SOP-01": f"ล็อตที่ของเสียเกิน {LOT_SOP_PCT}% ให้ขอกักล็อตเพื่อให้ QC ตรวจ การกักต้องให้คนอนุมัติ ห้ามส่งมอบล็อตนั้นระหว่างรอ",
    "SOP-02": (f"กลุ่ม (เครื่อง กะ หรือแหล่งกล้วย) ที่อัตราของเสียถ่วงน้ำหนักตั้งแต่ {GROUP_RATIO:g} เท่าของส่วนที่เหลือ "
               f"และต่างอย่างน้อย {GROUP_GAP * 100:g} จุดเปอร์เซ็นต์ โดยผลิตรวมอย่างน้อย {GROUP_MIN_KG} กก. ให้เปิดใบตรวจสอบและสุ่มตรวจเพิ่ม ห้ามปรับตั้งค่าเครื่องก่อนมีผลตรวจ"),
    "SOP-03": f"เครื่องที่อุณหภูมิสูงกว่าเครื่องอื่นเฉลี่ย {TEMP_GAP:g} °C ขึ้นไป หรือสถานะเตือน ให้ผู้คุมเครื่องตรวจหน้างานและเซนเซอร์ก่อน การหยุดเครื่องต้องให้หัวหน้ากะอนุมัติ",
    "SOP-04": "สต็อกต่ำกว่าขั้นต่ำ วัตถุดิบและบรรจุภัณฑ์ให้ทำใบขอซื้อ สินค้าพร้อมขายให้ทบทวนแผนผลิต ผู้จัดการอนุมัติก่อนดำเนินการ",
    "SOP-05": "มีล็อตที่ถูกกักหรือรออนุมัติกัก ให้แจ้งฝ่ายขายก่อนตกลงเลื่อนส่งมอบ",
    "SOP-06": f"ข้อมูลไม่พอ (ไม่ครบ {WINDOW_DAYS} วัน หรือกลุ่มผลิตน้อยกว่า {GROUP_MIN_KG} กก.) ไม่สรุปผลเปรียบเทียบ ให้เก็บข้อมูลต่อ",
    "SOP-07": "ปัจจัยสองอย่างทำงานซ้อนกันจนแยกผลไม่ได้ ให้วางแผนทดลองเล็ก ๆ และให้หัวหน้ากะอนุมัติแผน",
}


def render(a, header, offline=False):
    out = [header]
    if offline:
        out.append("*** ข้อมูลตัวอย่างออฟไลน์ ไม่ใช่ข้อมูลสดจากฐานข้อมูลกลาง ***")
    s = a["simulation"]
    out.append(f"การจำลอง: {'กำลังทำงาน' if s['running'] else 'หยุดอยู่'} · ขั้นที่ {s['step']:g}")
    t = a["lots_total"]
    out += ["", "1) ล็อตตอนนี้",
            f"รวม {t['count']} ล็อต ผลิต {kg(t['produced'])} กก. เสีย {kg(t['rejected'])} กก. อัตราของเสียถ่วงน้ำหนัก {pct(t['rate'])}",
            "ล็อต | วันที่ | แหล่งกล้วย | ผลิต (กก.) | เสีย (กก.) | อัตราของเสีย | สถานะ"]
    out += [f"{clean(l['lot'])} | {clean(l['made'])} | {clean(l['source'])} | {kg(l['produced_kg'])} | {kg(l['rejected_kg'])} | "
            f"{pct(l['rate'])}{' (เกินเกณฑ์)' if l['over'] else ''} | {clean(l['status'])}" for l in a["lots"]]
    out += ["", "2) เครื่องจักร", "เครื่อง | อุณหภูมิ (°C) | สถานะ | ต่างจากเครื่องอื่นเฉลี่ย (°C)"]
    out += [f"{clean(m['name'])} | {m['temp']:g} | {clean(m['status'])} | "
            f"{'-' if m['gap'] is None else format(m['gap'], '+.1f')}{' (ควรตรวจ)' if m['warn'] else ''}" for m in a["machines"]]
    out += ["", "3) วัตถุดิบ", "วัตถุดิบ | คงเหลือ | ขั้นต่ำ | สถานะ"]
    out += [f"{clean(i['name'])} | {kg(i['qty'])} {clean(i['unit'])} | {kg(i['min_qty'])} | {i['state']}" for i in a["inventory"]]
    o = a["orders"]
    out += ["", "4) ออเดอร์", f"รวม {o['count']} รายการ " + (" · ".join(f"{clean(k)} {v}" for k, v in o["by_status"].items()) or "ไม่มีออเดอร์")]
    if o["rows"]:
        out.append("ออเดอร์ | สินค้า | จำนวน | สถานะ")
        out += [f"{clean(r['id'])} | {clean(r['product'])} | {kg(r['qty'])} | {clean(r['status'])}" for r in o["rows"][:10]]
        if len(o["rows"]) > 10:
            out.append(f"(แสดง 10 จาก {len(o['rows'])} รายการ)")
    h = a["history"]
    out += ["", "5) ประวัติการผลิตย้อนหลัง"]
    if not h["days"]:
        out.append("ไม่มีข้อมูลประวัติ ยังเปรียบเทียบเครื่อง กะ และแหล่งกล้วยไม่ได้")
    else:
        out.append(f"ช่วง {h['first']} ถึง {h['last']} ({h['days']} วันที่มีข้อมูล จาก {WINDOW_DAYS} วัน) ผลิต {kg(h['produced'])} กก. "
                   f"เสีย {kg(h['rejected'])} กก. อัตราถ่วงน้ำหนัก {pct(h['rate'])}")
        if "recent7" in h:
            out.append(f"7 วันล่าสุด {pct(h['recent7'])} เทียบวันก่อนหน้า {pct(h['earlier'])}")
        for dim, title in (("machine", "ตามเครื่อง"), ("shift", "ตามกะ"), ("source", "ตามแหล่งกล้วย")):
            out += ["", title + " (เทียบกับส่วนที่เหลือทั้งหมด)",
                    "กลุ่ม | ผลิต (กก.) | เสีย (กก.) | อัตรา | ส่วนที่เหลือ | เสียต่างจากส่วนที่เหลือ (กก.) | ผล"]
            for g in h["groups"].get(dim, []):
                names = {str(m["id"]): m["name"] for m in a["machines"]}
                name = clean(names.get(g["key"], g["key"])) if dim == "machine" else clean(g["key"])
                verdict = "เกินเกณฑ์ SOP-02" if g["flagged"] else ("ข้อมูลน้อย" if g["small"] else "-")
                diff = "-" if g["diff_kg"] is None else format(g["diff_kg"], "+,.0f")
                out.append(f"{name} | {kg(g['produced'])} | {kg(g['rejected'])} | {pct(g['rate'])} | {pct(g['rest_rate'])} | {diff} | {verdict}")
    out += ["", "ข้อค้นพบ"]
    out += [f"{n}. {f}" for n, f in enumerate(a["findings"], 1)] or ["ไม่พบรายการที่เกินเกณฑ์ SOP"]
    out += ["", "สิ่งที่ควรตรวจหรือทำต่อ (ตาม SOP สมมติ ยังไม่ได้ทำสิ่งใด)"]
    out += [f"{n}. [{sop}] {text}" for n, (sop, text) in enumerate(a["actions"], 1)] or ["ติดตามต่อ ไม่มีรายการเกินเกณฑ์"]
    used = sorted({sop for sop, _ in a["actions"]})
    if used:
        out += ["", "SOP ที่อ้าง (สมมติเพื่อการสอน)"] + [f"{k}: {SOPS[k]}" for k in used]
    out += ["", "หมายเหตุ: ตัวเลขบอกว่าอะไรเกิดขึ้นพร้อมกัน ยังไม่ได้พิสูจน์สาเหตุ ข้อเสนอคือสิ่งที่ควรตรวจ ไม่ใช่คำวินิจฉัย",
            "ยังไม่ได้ดำเนินการใด ๆ การกักล็อต หยุดเครื่อง หรือสั่งซื้อ ต้องให้ผู้สอนอนุมัติ",
            "— จบรายงาน —"]
    return "\n".join(out)


# ---------------------------------------------------------------- main

def main():
    args = sys.argv[1:]
    as_json = "--json" in args
    rest = [a for a in args if a != "--json"]
    fixture = None
    if rest[:1] == ["analyze"] and len(rest) == 3 and rest[1] == "--fixture":
        fixture = Path(rest[2])
    elif rest != ["analyze"]:
        raise SystemExit("ใช้: analyze [--json] | analyze --fixture ไฟล์.json (สคริปต์นี้อ่านอย่างเดียว)")
    if fixture:
        data = json.loads(fixture.read_text(encoding="utf-8"))
        header = "บ้านกล้วยทอง · โรงงานจำลอง (ข้อมูลสมมติ) · อ่านจากไฟล์ตัวอย่าง " + clean(fixture.name)
    else:
        data = fetch("/api/factory")
        header = "บ้านกล้วยทอง · โรงงานจำลอง (ข้อมูลสมมติ) · อ่านจากฐานข้อมูลกลางเมื่อ " + time.strftime("%H:%M:%S")
    a = analyze(data)
    print(json.dumps(a, ensure_ascii=False, indent=1, default=list) if as_json else render(a, header, offline=bool(fixture)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, ZeroDivisionError) as e:
        raise SystemExit(f"{type(e).__name__} ตรวจการเชื่อมต่อ แล้วดูสถานะบนหน้าจอเดโมก่อนลองใหม่")
