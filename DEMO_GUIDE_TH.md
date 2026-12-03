# คู่มือ Live Demo (ITCS544 Fraud Detection DW)

## เริ่มจากศูนย์ (ไม่มีอะไรในเครื่องเลย)

### สิ่งที่ต้องลงก่อน (ครั้งเดียว)
1. **Docker Desktop** ลงแล้วเปิดไว้ (ไอคอนวาฬต้องขึ้นว่า running)
2. **Python 3.10 ขึ้นไป** ตอนลงให้ติ๊ก "Add python.exe to PATH" แล้วเปิด PowerShell พิมพ์ `python --version` ต้องเห็นเลขเวอร์ชัน
3. **ข้อมูล PaySim** ดาวน์โหลดจาก kaggle.com/datasets/ealaxi/paysim1 แตก zip แล้ววางไฟล์ไว้ที่
   ```
   demo_kit\data\PS_20174392719_1491204439457_log.csv     (ราว 470 MB)
   ```
4. **ดิสก์ว่างอย่างน้อย 10 GB** (ฐานข้อมูล + สำเนาแบบ partition ตอน benchmark)

### สร้างทุกอย่างด้วยคำสั่งเดียว
เปิด PowerShell ในโฟลเดอร์ `demo_kit` แล้วรัน
```
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
สคริปต์ทำ 8 ขั้นให้เอง ใช้เวลารวมน่าจะ 30 นาทีถึง 1 ชั่วโมง (ขึ้นกับเครื่อง)

| ขั้น | ทำอะไร | ผลที่ควรเห็น |
|---|---|---|
| 1 | ลง Python packages | ไม่มี error สีแดง |
| 2 | เปิด PostgreSQL ใน Docker | `accepting connections` |
| 3 | โหลด PaySim | 6,362,620 แถว, 8,213 frauds |
| 4 | สร้างแหล่งข้อมูลเพิ่ม 3 ชุด | มีไฟล์ใน `data\generated\` |
| 5 | Staging, ELT, ตรวจคุณภาพ | fact = 6,362,620 และ PASS ทุกข้อ |
| 6 | Benchmark 3 แบบ | `results\benchmark.csv` |
| 7 | ฝึกโมเดล | `results\mining_02_results.csv` (XGBoost ราว 0.998) |
| 8 | ตรวจ ablation, overfit, สลับเฉลย, Isolation Forest | `results\mining_03/04/05/06_*.csv` |

ถ้าขั้นไหนพัง สคริปต์จะหยุดและบอกชื่อขั้น แก้แล้วรันต่อจากขั้นนั้นได้ เช่น `.\setup.ps1 -From 5` (ไม่ต้องเริ่มใหม่ทั้งหมด) และ log ทั้งหมดอยู่ที่ `results\setup_log.txt` ส่งไฟล์นี้มาให้ผมดูได้

ถ้าเวลาน้อย ใส่ `-Fast` ให้ขั้น 7 ฝึกโมเดลด้วยข้อมูลแค่ 20% (เร็วขึ้นมาก แต่ตัวเลขจะต่างจากรายงานเล็กน้อย ห้ามใช้ตัวเลขชุดนี้ในรายงาน)

### หน้าตาโฟลเดอร์หลัง setup
```
demo_kit/
  setup.ps1  demo.ps1  docker-compose.yml  .env  requirements.txt
  sql/       01, 05, 07 ถึง 13, scd2_example
  scripts/   generate_sources.py, benchmark.py, get_paysim.py, mining_01 ถึง 06
  data/      PaySim CSV, generated/, mining/
  results/   benchmark.csv, mining_*.csv, รูปกราฟ, log
```

## วันจริง
```
powershell -ExecutionPolicy Bypass -File .\demo.ps1
```
สคริปต์หยุดรอทุกขั้น กด Enter เพื่อไปขั้นถัดไป ถ้ามีขั้นไหนพัง ให้แก้แล้วรันต่อจากขั้นนั้นด้วย `.\demo.ps1 -From 3` (เปลี่ยนเลขตามขั้น)

| ขั้น | โชว์อะไร | ชี้ให้อาจารย์ดูอะไร | พิสูจน์อะไร |
|---|---|---|---|
| 1 | เปิด PostgreSQL ใน Docker | `accepting connections` | ระบบรันได้จริงในเครื่อง |
| 2 | จำนวนแถวหลัง ETL | fact_transaction = paysim_raw = 6,362,620 และ fraud = 8,213 | ETL ไม่ทำแถวหายหรือเกิน |
| 3a | Data quality scorecard | คอลัมน์ `detected_all` เป็น PASS ทุกข้อ | ตรวจเจอความผิดพลาดที่ใส่ไว้ครบทุกจุด |
| 3b | SCD Type 2 | สาขาเดียวมี 2 แถว ภาคต่างกัน ช่วงวันที่ไม่ทับกัน | dimension เก็บประวัติได้ |
| 4 | Q3 แบบไม่มี index แล้วมี index | บรรทัด `Execution Time` สองบรรทัด (ในผล benchmark ราว 256 ms เหลือ 7 ms) | index ช่วยคำถามที่หาเฉพาะบางส่วน |
| 5 | ผล benchmark, ผลโมเดล และ Isolation Forest | Q2 และ Q3 เร็วขึ้น 19x และ 35x, XGBoost PR-AUC 0.998 จับได้ 1,226 จาก 1,232 | ตัวเลขในสไลด์มาจากไฟล์จริง |

## ถ้ามีปัญหา
- **Docker ช้าหรือไม่ขึ้น:** เปิด `results\demo_log.txt` จากรอบซ้อม หรือภาพหน้าจอที่เก็บไว้
- **ขั้น 4 ใช้เวลาสร้าง index นาน:** พูดอธิบายระหว่างรอว่า index แบบ partial เก็บเฉพาะแถวโกง 8 พันแถว
- **ตัวเลขเวลาไม่ตรงกับ benchmark เป๊ะ:** ปกติ เวลาขึ้นกับเครื่องและรอบที่รัน สิ่งที่ต้องเห็นคือ "ลดลงมาก" สำหรับ Q3

## เพิ่ม Isolation Forest ในเครื่องที่ setup เสร็จแล้ว
ไม่ต้องรัน setup ใหม่ทั้งหมด รันแค่คำสั่งเดียว:
```
py scripts\mining_06_isolation_forest.py
```
ผลอยู่ที่ `results\mining_06_isolation_forest.csv` และ `demo.ps1` ขั้น 5 จะแสดงตารางนี้ให้เอง
