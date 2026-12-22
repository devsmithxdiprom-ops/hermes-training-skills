# Hermes Training Skills

เลือกติดตั้งเฉพาะ Skill ที่ใช้ในชั้นเรียน Hermes Day 1 และ Day 2 เปิด Terminal บนเครื่องที่ใช้ Hermes Desktop แล้วรันคำสั่งตามบทบาทของคุณ

ใน Hermes Desktop 1.0.8 ปุ่ม **Install from Git** อยู่ในแท็บ Plugins และไม่พบ Skill ใน repo นี้เมื่อทดสอบ ส่วนช่อง **Search skills** ค้นหาด้วยลิงก์ GitHub ของ Skill ไม่เจอ

## ผู้เรียน

    hermes skills install devsmithxdiprom-ops/hermes-training-skills/submit-report --yes

เปิดแชตใหม่ใน Hermes Desktop แล้วพิมพ์ `/submit-report` เตรียมรหัสกลุ่มที่ได้รับจากผู้สอนสำหรับส่งรายงาน

## ชุดลงพื้นที่ · Day 3 และ Day 4

| Skill | ใช้เมื่อ |
| --- | --- |
| [site-notes](site-notes/SKILL.md) | จัดบันทึกหน้างาน แยกสิ่งที่เห็น ฟังมา และสันนิษฐาน |
| [pick-task](pick-task/SKILL.md) | เลือกงาน 1 งานที่ทำให้เสร็จในวันลงพื้นที่ |
| [time-study](time-study/SKILL.md) | เทียบเวลาก่อนและหลังใช้ Agent อย่างน้อย 3 รอบ (ต้องมี Python 3) |
| [client-page](client-page/SKILL.md) | สร้างหน้าเว็บหน้าเดียวให้ผู้ประกอบการ ลากตัวเลขดูเวลาที่ได้คืน |
| [sheet-visual](sheet-visual/SKILL.md) | อ่าน Google Sheets หรือ CSV แล้วสร้างหน้ากราฟที่กดเลือกดูได้ |
| [make-image](make-image/SKILL.md) | สร้างหรือแก้ภาพจากคำบอกภาษาไทย (ต้องมี Python 3 และ token MaxPlus จากผู้สอน) |
| [mask-data](mask-data/SKILL.md) | ปิดข้อมูลส่วนบุคคลใน CSV, TXT, MD ภายในเครื่อง (ต้องมี Python 3) |
| [test-ten](test-ten/SKILL.md) | ชุดทดสอบ 10 ข้อก่อนส่งมอบ |
| [handover-note](handover-note/SKILL.md) | คู่มือย่อ 1 หน้าตอนส่งมอบ |
| [skill-interview](skill-interview/SKILL.md) | ถามวิธีทำงานแล้วเขียนเป็น Skill ใหม่ |

กดติดตั้งเข้า Hermes Desktop ได้ที่ https://devsmithxdiprom-ops.github.io/hermes-training-skills/

คัดลอกข้อความตัวอย่างของทั้ง 10 Skill ได้ที่ https://devsmithxdiprom-ops.github.io/hermes-training-skills/examples.html

ติดตั้ง `/make-image` จาก ZIP ด้วยข้อความใน Hermes (มีทั้ง Windows และ Mac) ได้ที่ https://devsmithxdiprom-ops.github.io/hermes-training-skills/#make-image-zip

บน Windows ให้ติดตั้งจาก PowerShell แบบปกติ อย่าใช้ Run as administrator เพราะ Hermes จะมองไม่เห็น Skill

หรือติดตั้งผ่าน Terminal ทีละตัวโดยเปลี่ยนชื่อท้ายคำสั่ง

    hermes skills install devsmithxdiprom-ops/hermes-training-skills/site-notes --yes

## ผู้สอน

    hermes skills install devsmithxdiprom-ops/hermes-training-skills/water-demo --yes

เปิดแชตใหม่ใน Hermes Desktop แล้วพิมพ์ `/water-demo` เพื่อสร้างร่างจากข้อมูลสมมติใน `01_water_runs.csv` หากซ้อมให้พิมพ์ `ยกเลิก` หากต้องการส่งขึ้น Dashboard ให้ตั้งค่าสิทธิ์ส่งผลบนเครื่องผู้สอนก่อน ตรวจร่างแล้วพิมพ์ `ยืนยัน`

## ผู้สอน Day 2 · บ้านกล้วยทอง

    hermes skills install devsmithxdiprom-ops/hermes-training-skills/banana-watch --yes
    hermes skills install devsmithxdiprom-ops/hermes-training-skills/banana-demo --yes
    hermes skills install devsmithxdiprom-ops/hermes-training-skills/factory-analyze --yes

ตั้งค่าสิทธิ์ด้วยคำสั่งที่ได้รับแยกจากผู้จัดอบรม เปิด Gateway และแชตใหม่ใน Hermes Desktop พิมพ์ “เริ่มเฝ้าฐานข้อมูลบ้านกล้วยทอง” ตรวจสถานะใน Routines เมื่อจบกิจกรรมพิมพ์ “หยุดเฝ้าฐานข้อมูลบ้านกล้วยทอง” หากต้องการดูรายงานทันที ใช้ `/banana-demo` ตรวจร่างก่อนพิมพ์ `ยืนยัน` หรือ `ยกเลิก`

- `factory-analyze` (`/factory-analyze`): อ่านข้อมูลโรงงานจำลองแบบ **อ่านอย่างเดียว** จาก `/api/factory` วิเคราะห์ประวัติย้อนหลัง 30 วันและเสนอสิ่งที่ควรตรวจตาม SOP สมมติ รองรับไฟล์ตัวอย่างออฟไลน์ใน `factory-analyze/tests/fixtures/` (`baseline.json`, `mid.json`, `incident.json`)
- ในเดโมโรงงาน `banana-watch` และปลั๊กอิน `banana-approval` ใช้เกณฑ์ของเสียเกิน 8% ต่อหนึ่งล็อตและรองรับล็อต `P<n>` ส่วนรอบห้องเรียนใช้เกณฑ์เทียบกับล็อตอื่นตามที่สคริปต์กำหนด

ผู้เรียนเปิดหน้าเข้าร่วมกิจกรรมด้วยรหัสกลุ่มที่ได้รับจากผู้สอน ไม่ต้องติดตั้ง Skill ทั้งสองตัว

### อนุมัติกักล็อตผ่าน Telegram (เฉพาะผู้สอน Day 2)

ใช้กับ Mac ที่ผู้จัดอบรมตั้งค่าสิทธิ์อนุมัติไว้แล้วเท่านั้น การติดตั้ง Skill อย่างเดียวไม่ได้ให้สิทธิ์อนุมัติ

1. เชื่อม Telegram ใน Hermes Desktop ส่ง `/start` ในแชตส่วนตัวของบอต และจับคู่เฉพาะบัญชีผู้สอน
2. จากโฟลเดอร์ repo นี้ คัดลอก [banana-approval](telegram/banana-approval) ไปไว้ที่ `~/.hermes/plugins/banana-approval` แล้วรัน `hermes plugins enable banana-approval --no-allow-tool-override`
3. ให้ Hermes สร้าง routine ชื่อ `banana-watch` แล้วหยุดไว้ก่อน รัน `python3 telegram/bind.py` เพื่อผูก routine กับแชตส่วนตัว จากนั้นสั่งเริ่มเฝ้าอีกครั้ง ตรวจปลายทางใน Routines และรอให้ระบบอ่านข้อมูลตั้งต้น
4. เมื่อได้รับแจ้งเตือน ให้ตรวจชื่อล็อตและตอบภายใน 15 นาที เช่น `อนุมัติกักล็อต D` หรือ `ปฏิเสธกักล็อต D` ตรวจสถานะบน Dashboard หากคำขอหมดอายุ ให้ตัดสินใจจาก Dashboard โดยตรง

เก็บ API key และ Bot Token ไว้บนเครื่องผู้สอน ห้ามวางลงในแชตหรือส่งให้ผู้เรียน

## โหมดฝึกและโจทย์ปฏิบัติ · Factory Lab (Windows / Mac)

ใช้ร่วมกับโปรแกรมจำลองโรงงานในเครื่อง (`127.0.0.1:8765`, Python 3 stdlib ไม่ต้องติดตั้งแพ็กเกจเพิ่ม) ที่แจกในชุด ZIP ของผู้เรียน

    hermes skills install devsmithxdiprom-ops/hermes-training-skills/factory-lab-practice --yes
    hermes skills install devsmithxdiprom-ops/hermes-training-skills/factory-lab-connect --yes

- **`factory-lab-practice`** (`/factory-lab-practice`): ใช้กับ **Guided Workshop (โหมดฝึก · โรงงานบ้านกล้วยทอง)** อ่านข้อมูลและตรวจของเสียย้อนหลัง 30 วัน รวมถึงแจ้งเตือนขอกักล็อตเมื่อของเสียเกิน 8%
- **`factory-lab-connect`** (`/factory-lab-connect`): ใช้กับ **Assignment A/B/C** (สยามพลาสติก / พิษณุโลกฟู้ดโปรดักส์ / นอร์ทเทิร์นเฟอร์นิเจอร์) เป็น **ท่อเชื่อม API อย่างเดียว** ไม่มีเฉลย เกณฑ์แจ้งเตือน หรือข้อสรุปสำเร็จรูป เพื่อให้ผู้เรียนออกแบบ Prompt และกฎตาม SOP เอง
- **`telegram/lab-approval`**: ปลั๊กอินรับคำสั่งอนุมัติ/ปฏิเสธผ่าน Telegram DM (`กักล็อต` / `สั่งซื้อ` / `ปรับแผน` / `แจ้งซ่อม`) โดยใช้ `decision-key` และ `telegram-owner` แยกจาก `api-key` — **ต้องรันบนเครื่องเดียวกับที่รัน local Factory Lab และ skill** (ไฟล์ `pending-*` เก็บใน `~/.config/hermes-factory-lab/`) หากเครื่องผู้เรียนไม่ได้จับคู่ Telegram ให้ใช้ปุ่มสำรอง **อนุมัติ / ปฏิเสธ** บนหน้าเว็บโรงงานได้ทันที

## ลิงก์ติดตั้งเดิมผ่าน Cloudflare

หากติดตั้งจาก GitHub แล้ว ให้ข้ามส่วนนี้

| ผู้ใช้ | Skill | ติดตั้ง |
| --- | --- | --- |
| ผู้สอน | [water-demo](water-demo/SKILL.md) | [เข้าสู่ระบบเพื่อดาวน์โหลด ZIP](https://hermes-water-demo.devsmithxdiprom.workers.dev/instructor-skills) |
| ผู้เรียน | [submit-report](submit-report/SKILL.md) | [เปิดแบบฝึก เลือกกลุ่ม แล้วไปขั้นที่ 2](https://hermes-training.devsmith.co/day1/assignment/) |

ผู้เรียนติดตั้งผ่าน Terminal ก่อนเปิดแชตใหม่

    hermes skills install https://hermes-water-demo.devsmithxdiprom.workers.dev/skills/submit-report/SKILL.md --yes

## การดูแลรุ่น

การ push ที่นี่ไม่เปลี่ยนไฟล์บน Cloudflare โดยอัตโนมัติ ให้ตรวจและซิงก์กับ Hermes-Demo ก่อนเผยแพร่ Worker จาก dashboard/cloud

- ไฟล์ใน submit-report ตรงกับ dashboard/cloud/skill/submit-report
- ไฟล์ใน water-demo ตรงกับ water-demo ในโครงการเดิม ยกเว้น CSV ที่มาจากโฟลเดอร์หลักของ Hermes-Demo
- เก็บกุญแจ รหัสกลุ่มจริง ภาพหน้าจอ และร่างที่สร้างระหว่างอบรมไว้ภายนอก repo
