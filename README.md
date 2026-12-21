# Hermes Training Skills

ชุดฝึก Hermes Day 1 สำหรับทีมผู้สอน เก็บสำเนา Skill ทั้งสองชุดจาก Hermes-Demo รุ่น 873a8b7 โดยใช้ลิงก์ติดตั้งเดิมของ Cloudflare

| ผู้ใช้ | Skill | ติดตั้ง |
| --- | --- | --- |
| ผู้สอน | [water-demo](water-demo/SKILL.md) | [เข้าสู่ระบบเพื่อดาวน์โหลด ZIP](https://hermes-water-demo.devsmithxdiprom.workers.dev/instructor-skills) |
| ผู้เรียน | [submit-report](submit-report/SKILL.md) | [เปิดแบบฝึก เลือกกลุ่ม แล้วไปขั้นที่ 2](https://hermes-training.devsmith.co/day1/assignment/) |

ผู้เรียนติดตั้งผ่าน Terminal ก่อนเปิดแชตใหม่

    hermes skills install https://hermes-water-demo.devsmithxdiprom.workers.dev/skills/submit-report/SKILL.md --yes

การสาธิตใช้ข้อมูลสมมติใน water-demo/01_water_runs.csv ต้องตั้งค่าสิทธิ์ส่งผลแยกบนเครื่องผู้สอน ตรวจร่างก่อนพิมพ์ ยืนยัน หากซ้อมให้พิมพ์ ยกเลิก

## การดูแลรุ่น

การ push ที่นี่ไม่เปลี่ยนไฟล์บน Cloudflare โดยอัตโนมัติ ให้ตรวจและซิงก์กับ Hermes-Demo ก่อนเผยแพร่ Worker จาก dashboard/cloud

- ไฟล์ใน submit-report ตรงกับ dashboard/cloud/skill/submit-report
- ไฟล์ใน water-demo ตรงกับ water-demo ในโครงการเดิม ยกเว้น CSV ที่มาจากโฟลเดอร์หลักของ Hermes-Demo
- เก็บกุญแจ รหัสกลุ่มจริง ภาพหน้าจอ และร่างที่สร้างระหว่างอบรมไว้ภายนอก repo
