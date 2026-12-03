# datamining_project (ITCS544 Fraud Detection DW)

## โฟลเดอร์นี้มีอะไร
| ที่อยู่ | คืออะไร |
|---|---|
| `setup.ps1` | สร้างทุกอย่างจากศูนย์ด้วยคำสั่งเดียว (9 ขั้น: ฐานข้อมูล, dbt, benchmark, โมเดลทั้งหมด รวม Isolation Forest และ mining_07) |
| `demo.ps1` | รัน live demo ทีละขั้น |
| `DEMO_GUIDE_TH.md` | คู่มือติดตั้งและเดโม ภาษาไทย |
| `docker-compose.yml`, `.env.example`, `requirements.txt` | ตั้งค่า Docker, ฐานข้อมูล, Python packages |
| `README.md` | README ภาษาอังกฤษสำหรับ GitHub (ขั้นตอนติดตั้งและรันซ้ำ) |
| `dbt/` | ETL แบบ dbt: 7 models + 38 tests (setup ใช้ตัวนี้เป็นหลัก) |
| `sql/` | SQL ทั้งหมด: 01 โหลด PaySim, 05 OLAP 5 ข้อ, 07 staging, 08 ETL (สำรอง), 09 ตรวจคุณภาพ, 10 index, 11 partition, 12-13 ใช้ตอนเดโม, 14 roll-up/drill-down/slice/dice/pivot |
| `scripts/` | Python: get_paysim, generate_sources, benchmark, run_dbt, mining_01 ถึง 07 (07 = CV, ROC-AUC, confusion matrix, loss curve, scalability, SHAP) |
| `data/` | วาง PaySim CSV ที่นี่ (ไม่อยู่ใน zip เพราะไฟล์ใหญ่ 470 MB) |
| `results/` | ผลรันรอบใหม่จะมาอยู่ที่นี่ |
| `results_previous/` | ผลรอบเก่าที่ใช้เขียน Progress Report (ไว้เทียบ) |
| `report/final/` | Final Report: `report_final.pdf`, `report_final.tex`, `fill_results.py` (ดึงตัวเลขจาก `results/` ใส่รายงาน) |
| `report/` | Progress Report (PDF, Word) และ `source/` ไฟล์ต้นฉบับ |
| `docs/` | README, เอกสารออกแบบ, ERD, Proposal, ใบงาน, process.html |
| `tracker/` | หน้า process tracking (เปิด `index.html`) |

## เริ่มใช้
1. เปิด Docker Desktop
2. `py -m pip install kagglehub` แล้ว `py scripts\get_paysim.py` (ดาวน์โหลด PaySim ลง `data\`)
3. `powershell -ExecutionPolicy Bypass -File .\setup.ps1`
4. `powershell -ExecutionPolicy Bypass -File .\demo.ps1`

รายละเอียดอยู่ใน `DEMO_GUIDE_TH.md`
