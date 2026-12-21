#!/usr/bin/env python3
"""ปิดข้อมูลส่วนบุคคลใน CSV/TXT/MD ในเครื่อง (Python มาตรฐาน ไม่ต่อเน็ต ไม่พิมพ์ข้อมูลจริง)"""
import argparse
import csv
import io
import re
import sys
from collections import Counter
from pathlib import Path

NUM = r"(?<![\d-])"
END = r"(?!-?\d)"
SEP = r"[- .]?"
ID_DASH = re.compile(NUM + r"\d[- ]\d{4}[- ]\d{5}[- ]\d{2}[- ]\d" + END)
ID_RAW = re.compile(NUM + r"\d{13}" + END)
ACCOUNT = re.compile(NUM + r"\d{3}-\d-\d{5}-\d" + END)
PHONE = re.compile(r"(?<![\d+-])(?:\+?66[- ]?(?:\(0\)[- ]?)?|0)(?:[689]\d" + SEP + r"\d{3}" + SEP + r"\d{4}|2" + SEP + r"\d{3}" + SEP + r"\d{4}|[3-7]\d" + SEP + r"\d{3}" + SEP + r"\d{3})" + END)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LINE = re.compile(r"((?:line\s*id|ไลน์\s*ไอดี|ไอดี\s*ไลน์|ไลน์|line)\s*[:=]\s*)(@?[A-Za-z0-9._-]{3,})", re.I)
# คำที่ขึ้นต้นเหมือนคำนำหน้าชื่อแต่ไม่ใช่ชื่อคน
NOT_NAME = r"(?!ภาพ|สมบัติ|ค่า|ลักษณะ|วุฒิ|ประโยชน์|ธรรม|จ้าง|หน้า|ทุน|แบบ|ทะเบียน)"
NAME = re.compile(r"(?<!เจ้า)(?<!ขอบ)(?<!พระ)(?<!ท)(นางสาว|น\.ส\.|นาย|นาง|ด\.ช\.|ด\.ญ\.|คุณ|Mr\.|Mrs\.|Ms\.)[ \t]*" + NOT_NAME
                  + r"([ก-๙]{2,}(?:[ \t]+[ก-๙]{2,})?|[A-Z][A-Za-z]+(?:[ \t]+[A-Z][A-Za-z]+)?)")
RISKY = re.compile(r"ชื่อ|สกุล|ที่อยู่|เบอร์|โทร|บัตร|อีเมล|ลูกค้า|ผู้ติดต่อ|พนักงาน|วันเกิด|บัญชี|ไลน์|name|address|phone|tel|email|mail|customer|contact|line", re.I)


def fail(msg):
    print(f"ผิดพลาด: {msg}")
    raise SystemExit(1)


def valid_id(digits):
    total = sum(int(d) * (13 - i) for i, d in enumerate(digits[:12]))
    return (11 - total % 11) % 10 == int(digits[12])


def read(path):
    if not path.is_file():
        fail("ไม่พบไฟล์ ตรวจที่อยู่ไฟล์อีกครั้ง")
    if path.suffix.lower() not in (".csv", ".txt", ".md"):
        fail("รองรับเฉพาะ .csv .txt .md ถ้าเป็น Excel ให้บันทึกเป็น CSV UTF-8 ก่อน")
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp874"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    fail("อ่านตัวอักษรในไฟล์ไม่ได้ ให้บันทึกเป็น UTF-8 ก่อน")


def table(text):
    first = text.splitlines()[0] if text.strip() else ""
    delim = max(",;\t", key=first.count)
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delim))
    if not rows:
        fail("ไฟล์ว่าง")
    return rows, delim


class Masker:
    def __init__(self, words):
        self.count, self.codes, self.words = Counter(), {}, sorted(words, key=len, reverse=True)
        self.odd_ids = 0

    def code(self, kind, value):
        key = (kind, re.sub(r"\s+", " ", value.strip()).lower())
        if key not in self.codes:
            self.codes[key] = f"[{kind}-{sum(k[0] == kind for k in self.codes) + 1:03d}]"
        self.count[kind] += 1
        return self.codes[key]

    def number(self, kind, value):
        return self.code(kind, re.sub(r"\D", "", value))

    def raw_id(self, m):
        if valid_id(m[0]):
            return self.number("เลขบัตร", m[0])
        self.odd_ids += 1
        return m[0]

    def text(self, s):
        for w in self.words:
            s = re.sub(re.escape(w), lambda m: self.code("ชื่อ", w), s, flags=re.I)
        s = EMAIL.sub(lambda m: self.code("อีเมล", m[0]), s)
        s = LINE.sub(lambda m: m[1] + self.code("LINE", m[2]), s)
        s = ID_DASH.sub(lambda m: self.number("เลขบัตร", m[0]), s)
        s = ID_RAW.sub(self.raw_id, s)
        s = ACCOUNT.sub(lambda m: self.number("เลขบัญชี", m[0]), s)
        s = PHONE.sub(lambda m: self.number("เบอร์โทร", re.sub(r"^\+?66\D*(?:0\D*)?", "0", m[0])), s)
        return NAME.sub(lambda m: self.code("ชื่อ", m[2]), s)


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("columns")
    c.add_argument("file")
    k = sub.add_parser("mask")
    k.add_argument("file")
    k.add_argument("--columns", default="", help="ชื่อคอลัมน์คั่นด้วยจุลภาค")
    k.add_argument("--words", help="ไฟล์รายชื่อ บรรทัดละชื่อ")
    args = p.parse_args()
    path = Path(args.file).expanduser()
    text = read(path)
    is_csv = path.suffix.lower() == ".csv"

    if args.cmd == "columns":
        if not is_csv:
            fail("คำสั่ง columns ใช้กับ CSV เท่านั้น ไฟล์ข้อความใช้ mask ได้เลย")
        rows, _ = table(text)
        probe = Masker([])
        for h in rows[0]:
            probe.text(h)
        if probe.count or probe.odd_ids:
            fail("แถวแรกมีข้อมูลจริง ไม่ใช่ชื่อคอลัมน์ ให้ผู้ใช้เพิ่มแถวชื่อคอลัมน์ก่อน")
        print(f"จำนวนแถวข้อมูล: {len(rows) - 1}")
        for i, h in enumerate(rows[0], 1):
            print(f"{i}. {h.strip() or '(ไม่มีชื่อ)'}{'  <- ควรพิจารณาปิด' if RISKY.search(h) else ''}")
        return

    words = []
    if args.words:
        words = [w.strip() for w in read(Path(args.words).expanduser()).splitlines() if w.strip()]
        if any(len(w) < 2 for w in words):
            fail("ในไฟล์รายชื่อมีคำที่สั้นกว่า 2 ตัวอักษร")
    m = Masker(words)
    wanted = [x.strip() for x in args.columns.split(",") if x.strip()]
    out = path.with_name(f"{path.stem}-masked{path.suffix}")
    if out.exists():
        fail(f"มีไฟล์ {out.name} อยู่แล้ว ให้ผู้ใช้ย้ายหรือเปลี่ยนชื่อไฟล์เดิมก่อน")

    if is_csv:
        rows, delim = table(text)
        head = [h.strip() for h in rows[0]]
        missing = [w for w in wanted if w not in head]
        if missing:
            fail(f"ไม่พบคอลัมน์: {', '.join(missing)}")
        hide = {i for i, h in enumerate(head) if h in wanted}
        new = [rows[0]]
        for r in rows[1:]:
            new.append([(m.code(head[i], v) if v.strip() else v) if i in hide else m.text(v) for i, v in enumerate(r)])
        buf = io.StringIO(newline="")
        csv.writer(buf, delimiter=delim).writerows(new)
        result = buf.getvalue()
        left = [h for i, h in enumerate(head) if i not in hide and RISKY.search(h)]
    else:
        if wanted:
            fail("--columns ใช้กับ CSV เท่านั้น")
        result, left = m.text(text), []
    out.write_bytes(result.encode("utf-8-sig"))

    print(f"สร้างไฟล์แล้ว: {out}")
    for kind, n in m.count.items():
        print(f"- ปิด {kind}: {n} จุด")
    if not m.count:
        print("- ไม่พบข้อมูลที่ต้องปิดตามรูปแบบที่รู้จัก")
    if m.odd_ids:
        print(f"คำเตือน: มีเลข 13 หลักที่ไม่ตรงรูปแบบเลขบัตร {m.odd_ids} จุด ยังไม่ได้ปิด")
    if left:
        print(f"คำเตือน: คอลัมน์ที่อาจมีข้อมูลส่วนบุคคลแต่ไม่ได้เลือกปิดทั้งคอลัมน์: {', '.join(left)}")
    print("ต้องให้คนเปิดไฟล์ตรวจก่อนใช้ ชื่อเล่นและที่อยู่ในข้อความอาจหลงเหลือ")


if __name__ == "__main__":
    main()
