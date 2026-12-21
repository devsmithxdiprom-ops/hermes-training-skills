import subprocess, sys, tempfile, unittest
from pathlib import Path
S = Path(__file__).parents[1] / "scripts" / "time_study.py"


class T(unittest.TestCase):
    def setUp(self):
        self.f = Path(tempfile.mkdtemp()) / "x" / "t.csv"

    def run_(self, *a):
        r = subprocess.run([sys.executable, str(S), "--file", str(self.f), *map(str, a)], capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout + r.stderr

    def add(self, ph, t, who="A", e=0):
        return self.run_("add", "--task", "ใบเสนอราคา", "--phase", ph, "--time", t, "--who", who, "--errors", e)

    def test_report(self):
        for t, e in (("18:20", 1), ("21:05", 2), ("19:35", 0)): self.assertEqual(self.add("before", t, e=e)[0], 0)
        self.assertIn("ขาดอีก 3", self.run_("report", "--task", "ใบเสนอราคา")[1])
        for t in ("7:10", "6:40", "8:10"): self.add("after", t)
        out = self.run_("report", "--task", "ใบเสนอราคา", "--per-month", 40)[1]
        # เฉลี่ยก่อน 1180 วิ หลัง 440 วิ ลด 740 วิ = 62.7% ; 740*40/3600 = 8.2 ชม.
        self.assertIn("| ก่อนใช้ | 3 | 19:40 | 18:20 | 21:05 | 3 |", out)
        self.assertIn("| หลังใช้ | 3 | 7:20 | 6:40 | 8:10 | 0 |", out)
        self.assertIn("ลดลง 12:20 นาที (62.7%)", out); self.assertIn("8.2 ชั่วโมง", out)
        self.assertTrue(out.rstrip().endswith("— จบรายงาน —"))

    def test_slower_and_people(self):
        for _ in range(3): self.add("before", "5:00"); self.add("after", "6:00", who="B")
        out = self.run_("report", "--task", "ใบเสนอราคา")[1]
        self.assertIn("เพิ่มขึ้น 1:00", out); self.assertIn("ไม่ใช่ชุดเดียวกัน", out)

    def test_bad_time_and_undo(self):
        for t in ("12.30", "12:75", "0:00", "abc"): self.assertEqual(self.add("before", t)[0], 1)
        self.assertFalse(self.f.exists())
        self.add("before", "1:00"); self.add("before", "2:00")
        self.assertIn("2:00", self.run_("undo", "--task", "ใบเสนอราคา")[1])
        self.assertIn("| 1 | 1:00 |", self.run_("report", "--task", "ใบเสนอราคา")[1])
        self.assertEqual(self.run_("report", "--task", "ไม่มี")[0], 1)


unittest.main()
