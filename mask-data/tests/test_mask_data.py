import csv, io, subprocess, sys, tempfile, unittest
from pathlib import Path
S = Path(__file__).parents[1] / "scripts" / "mask_data.py"
sys.path.insert(0, str(S.parent))
import mask_data as M


def make_id(p12):
    return next(p12 + str(d) for d in range(10) if M.valid_id(p12 + str(d)))


def run(*a):
    r = subprocess.run([sys.executable, str(S), *map(str, a)], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout + r.stderr


class T(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def test_patterns(self):
        i = make_id("110170020345")
        dashed = f"{i[0]}-{i[1:5]}-{i[5:10]}-{i[10:12]}-{i[12]}"
        for secret in ["081-234-5678", "0812345678", "081 234 5678", "+66812345678", "+66 81-234-5678", "+66 (0)81 234 5678",
                       "02-123-4567", "055-123456", "055123456", i, dashed, "a.b@shop.co.th", "123-4-56789-0"]:
            out = M.Masker([]).text(f"ติดต่อ {secret} ด่วน")
            self.assertNotIn(secret, out, secret)
            self.assertRegex(out, r"^ติดต่อ \[[^\]]+\] ด่วน$", secret)

    def test_names(self):
        for s, name in [("นายสมชาย ใจดี", "สมชาย"), ("ผู้ติดต่อนายสมชาย", "สมชาย"), ("โทรหาคุณ มานี", "มานี"),
                        ("น.ส. วิภา แสงทอง", "วิภา"), ("นางสาวปิติ", "ปิติ"), ("Mr. John Smith", "John")]:
            self.assertNotIn(name, M.Masker([]).text(s))
        for s in ["คุณภาพสินค้า", "ตรวจคุณสมบัติเหล็ก", "ขอบคุณครับ", "เจ้านายสั่ง", "ทนายความ", "หน้างานจริง", "นายจ้าง"]:
            self.assertEqual(M.Masker([]).text(s), s)

    def test_business_numbers_stay(self):
        for s in ["ผลิต 12500 ชิ้น", "2026-12-22", "22/12/2569", "10:30", "ราคา 1,250.50", "ล็อต L-0812", "8.25%", "PO-2569-00123"]:
            self.assertEqual(M.Masker([]).text(s), s)

    def test_same_person_same_code(self):
        m = M.Masker([])
        a, b = m.text("0812345678"), m.text("081-234-5678")
        self.assertEqual(a, b)
        self.assertEqual(a, m.text("+66812345678"))

    def test_csv_cp874_columns(self):
        f = self.d / "ลูกค้า.csv"
        f.write_bytes("ชื่อลูกค้า,ยอด,หมายเหตุ\r\nร้านสมศรี,1200,โทร 0898765432\r\nร้านสมศรี,300,\"ส่งช้า, รอของ\"\r\n".encode("cp874"))
        before = f.read_bytes()
        code, out = run("columns", f)
        self.assertEqual(code, 0); self.assertNotIn("สมศรี", out)
        code, out = run("mask", f, "--columns", "ชื่อลูกค้า")
        self.assertEqual(code, 0, out); self.assertNotIn("สมศรี", out); self.assertNotIn("0898765432", out)
        res = (self.d / "ลูกค้า-masked.csv").read_text(encoding="utf-8-sig")
        rows = list(csv.reader(io.StringIO(res)))
        self.assertEqual(rows[1][0], rows[2][0]); self.assertEqual(rows[2][1:], ["300", "ส่งช้า, รอของ"])
        self.assertNotIn("สมศรี", res); self.assertNotIn("0898765432", res)
        self.assertEqual(f.read_bytes(), before)
        self.assertEqual(run("mask", f)[0], 1)  # ไม่เขียนทับ

    def test_no_header_does_not_print_values(self):
        f = self.d / "a.csv"; f.write_text("นายสมชาย ใจดี,0812345678\n", encoding="utf-8")
        code, out = run("columns", f)
        self.assertEqual(code, 1); self.assertNotIn("สมชาย", out)

    def test_words_and_bad_id(self):
        f = self.d / "n.txt"; f.write_text("ป้าแดงบอกว่าเลข 1101700203459 บริษัท เอบีซี", encoding="utf-8")
        w = self.d / "w.txt"; w.write_text("แดง\nเอบีซี\n", encoding="utf-8")
        code, out = run("mask", f, "--words", w)
        self.assertEqual(code, 0); self.assertNotIn("แดง", out)
        res = (self.d / "n-masked.txt").read_text(encoding="utf-8-sig")
        self.assertNotIn("แดง", res); self.assertNotIn("เอบีซี", res)

    def test_errors(self):
        x = self.d / "a.xlsx"; x.write_bytes(b"PK"); self.assertIn("CSV", run("mask", x)[1])
        f = self.d / "b.csv"; f.write_text("a,b\n1,2\n", encoding="utf-8")
        self.assertIn("ไม่พบคอลัมน์", run("mask", f, "--columns", "c")[1])
        self.assertFalse((self.d / "b-masked.csv").exists())


unittest.main()
