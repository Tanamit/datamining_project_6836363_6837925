# Mobile Money Fraud Detection: A Data Warehouse and Mining Approach

(ภาษาไทย) ITCS544 Data Mining and Data Warehousing ภาคเรียนที่ 1 ปี 2026 มหาวิทยาลัยมหิดล คณะ ICT

ทีม: Ekkasith Singmaneechai, Tanamit Ruenjit

## 1. โปรเจกต์นี้ทำอะไร

เราสร้างคลังข้อมูล (data warehouse, DW) และชั้นขุดข้อมูล (data mining) เพื่อตรวจจับการโกงในธุรกรรมเงินมือถือ

- **ข้อมูลหลัก:** PaySim เป็นข้อมูลจำลองของเงินมือถือบน Kaggle (`ealaxi/paysim1`) มี 6,362,620 ธุรกรรม สร้างจาก simulator ที่ปรับให้คล้ายบันทึกธุรกรรมจริง
- **ข้อมูลเสริม:** หลังได้ feedback จากอาจารย์ (หัวข้อ 2) เราเพิ่มแหล่งข้อมูลที่เชื่อมกันได้ ซึ่งเราสร้างเอง และปฏิทินวันหยุดจริง
- **Warehouse:** PostgreSQL 16 ใน Docker ลำดับการไหลของข้อมูลคือ raw source, staging, warehouse (star schema), OLAP, mining
- **Mining (วางแผนไว้):** classification ด้วย XGBoost และ anomaly detection ด้วย Isolation Forest โดยเทียบกับ baseline

สมมติฐานจาก proposal:

- H1: fraud กระจุกตัวใน transaction type บางประเภท
- H2: ธุรกรรมที่ถอนจนบัญชีต้นทางเหลือศูนย์มีสัดส่วน fraud สูงผิดปกติ
- H3: อัตรา fraud เปลี่ยนไปตามเวลา (รายชั่วโมงหรือรายวัน)

## 2. Feedback จากอาจารย์และการตัดสินใจของเรา

Feedback ที่ได้รับต่อ proposal:

1. PaySim ตัวเดียวสะอาดเกินไป ทำให้ ETL แทบไม่มีงานให้ทำ ต้องมีหลายแหล่งข้อมูลที่เชื่อมกันได้
2. การสร้างข้อมูลเสริมที่เชื่อมกันเองเป็นสิ่งที่ยอมรับได้
3. query OLAP ที่ซับซ้อน 5 ข้อต้องมาจาก use case ของผู้ใช้จริง

สิ่งที่ตัดสินใจแล้ว:

- เก็บ PaySim เป็นแหล่งข้อมูล fact หลัก
- สร้างข้อมูลเสริมที่เชื่อมกันได้ 3 ชุด ได้แก่ channel log, branch master ที่มีประวัติการเปลี่ยนแปลง และปฏิทินวันหยุด รายละเอียดอยู่ในหัวข้อ 7
- ทำงานบนเครื่อง local ด้วย Docker Compose (ไม่ใช้ Google Colab) เหตุผลคือ live demo และการวัดเวลา OLAP ต้องการสภาพแวดล้อมที่คงที่ และข้อมูลต้องอยู่ต่อเนื่องข้ามการใช้งาน
- ID บัญชีใน PaySim เป็นสตริงสุ่มที่ simulator สร้าง จึงเชื่อมกับข้อมูลภายนอกในระดับบัญชีไม่ได้ นี่คือเหตุผลที่เราสร้างข้อมูลเสริมเองและใช้ transaction ID เป็นคีย์เชื่อม

## 3. โครงสร้าง repository

```
dataming_project/
  docker-compose.yml     บริการ Postgres 16
  .env                   ค่ารหัสผ่านฐานข้อมูล (ไม่ commit)
  .gitignore             ไม่รวม .env, data/, notebook checkpoints
  data/                  ไฟล์ CSV ดิบ (ไม่ commit)
  sql/
    01_paysim_raw.sql    สร้างตาราง raw
    02_profile.sql       สำรวจข้อมูล: ขนาด, คีย์, fraud ตาม type
    03_profile.sql       สำรวจข้อมูล: คีย์ซ้ำ, flag ของแพลตฟอร์ม, ปลายทาง, ความสอดคล้องของยอดเงิน
    04_profile.sql       สำรวจข้อมูล: อัตรา fraud เมื่อยอดปลายทางเป็นศูนย์, รูปแบบของ mismatch
  notebooks/             notebook สำหรับสำรวจข้อมูล
```

## 4. การติดตั้ง (ทำซ้ำได้ตั้งแต่ศูนย์)

สิ่งที่ต้องมี: Docker Desktop (engine ต้องกำลังรันอยู่) และ Docker Compose v2

**4.1 ดาวน์โหลดข้อมูล**

ดาวน์โหลด `paysim1` จาก Kaggle (`kaggle.com/datasets/ealaxi/paysim1`) แตกไฟล์ แล้ววางไฟล์นี้ในโฟลเดอร์ `data/`:

```
data/PS_20174392719_1491204439457_log.csv     (ประมาณ 470 MB)
```

หัวคอลัมน์ต้องเป็น:

```
step,type,amount,nameOrig,oldbalanceOrg,newbalanceOrig,nameDest,oldbalanceDest,newbalanceDest,isFraud,isFlaggedFraud
```

**4.2 สร้างไฟล์ `.env`** (ใช้ค่านี้เฉพาะตอนพัฒนา ห้าม commit)

```
POSTGRES_USER=dw
POSTGRES_PASSWORD=dwpass
POSTGRES_DB=dw
```

**4.3 `docker-compose.yml`**

```yaml
services:
  db:
    image: postgres:16
    container_name: dw_postgres
    env_file: .env
    ports:
      - "5432:5432"
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./data:/data:ro
      - ./sql:/sql:ro
volumes:
  pgdata:
```

หมายเหตุ:

- volume `pgdata` เก็บฐานข้อมูลไว้แม้สั่ง `docker compose down` ถ้าไม่มี volume ข้อมูลจะหายเมื่อคอนเทนเนอร์ถูกลบ
- ถ้าพอร์ต 5432 ถูกใช้อยู่ ให้เปลี่ยนฝั่งซ้ายเป็น `"5433:5432"`

**4.4 สตาร์ทฐานข้อมูล**

```
docker compose up -d
docker compose logs db --tail 3
```

รอจน log แสดง `database system is ready to accept connections`

**4.5 สร้างตารางและโหลด PaySim**

```
docker compose exec db psql -U dw -d dw -f /sql/01_paysim_raw.sql
docker compose exec db psql -U dw -d dw -c "\copy paysim_raw (step,type,amount,nameorig,oldbalanceorg,newbalanceorig,namedest,oldbalancedest,newbalancedest,isfraud,isflaggedfraud) FROM '/data/PS_20174392719_1491204439457_log.csv' CSV HEADER"
docker compose exec db psql -U dw -d dw -c "SELECT COUNT(*) FROM paysim_raw;"
```

จำนวนที่นับได้ต้องเป็น 6362620

ตาราง raw ตั้งใจให้ไม่มี primary key และไม่มี constraint หน้าที่ของมันคือรับข้อมูลเข้ามาตามที่เป็น เพื่อให้ ETL ตรวจจับและนับปัญหาได้ ไม่ให้การโหลดล้มเหลว หรือทำให้แถวหายไปโดยไม่รู้ตัว

`sql/01_paysim_raw.sql`:

```sql
DROP TABLE IF EXISTS paysim_raw;

CREATE TABLE paysim_raw (
  txn_id          bigint GENERATED ALWAYS AS IDENTITY,
  step            int,
  type            text,
  amount          numeric(14,2),
  nameorig        text,
  oldbalanceorg   numeric(14,2),
  newbalanceorig  numeric(14,2),
  namedest        text,
  oldbalancedest  numeric(14,2),
  newbalancedest  numeric(14,2),
  isfraud         smallint,
  isflaggedfraud  smallint
);
```

เหตุผลที่ใช้ `numeric` ไม่ใช้ `float`: `numeric` เก็บค่าทศนิยมตรงๆ ผลรวมของยอดเงินหลายล้านแถวจึงไม่คลาดเคลื่อน ส่วน `txn_id` เป็นรหัสธุรกรรมที่เราสร้าง เท่ากับเลขแถวในไฟล์ CSV (ไม่นับหัวคอลัมน์) ที่ต้องมีเพราะ `(nameorig, step)` ไม่ซ้ำกันไม่ได้ (หัวข้อ 5.2)

ตรวจหลังโหลด: `SELECT txn_id, step, type, amount FROM paysim_raw ORDER BY txn_id LIMIT 3;` ต้องได้ยอด 9839.64, 1864.28 และ 181.00

**4.6 รัน query สำรวจข้อมูล**

```
docker compose exec db psql -U dw -d dw -f /sql/02_profile.sql
docker compose exec db psql -U dw -d dw -f /sql/03_profile.sql
docker compose exec db psql -U dw -d dw -f /sql/04_profile.sql
```

## 5. สิ่งที่พบใน PaySim

ตัวเลขทั้งหมดด้านล่างมาจาก query ที่รันบนตารางที่โหลดแล้ว (`02_profile.sql` และ `03_profile.sql`) ผลของ `04_profile.sql` ยังรอรัน (หัวข้อ 9)

### 5.1 ขนาดและช่วงเวลา

| รายการ | ค่า |
|---|---|
| จำนวนแถว | 6,362,620 |
| บัญชีต้นทางที่ไม่ซ้ำ | 6,353,307 |
| บัญชีปลายทางที่ไม่ซ้ำ | 2,722,362 |
| Step | 1 ถึง 743 (1 step = 1 ชั่วโมง ประมาณ 31 วัน) |

เกือบทุกบัญชีต้นทางปรากฏแค่ครั้งเดียว ผลที่ตามมาคือการทำ slowly changing dimension (SCD Type 2) กับบัญชีจะไม่มีอะไรให้ติดตามการเปลี่ยนแปลง เราจึงใช้ dimension ของสาขาแทน

### 5.2 คีย์ซ้ำกัน

คู่ `(nameorig, step)` ที่ไม่ซ้ำมี 6,362,573 คู่ น้อยกว่าจำนวนแถว 47 แถวที่ใช้คีย์ร่วมกันซึ่งเราตรวจดูเป็นธุรกรรมคนละรายการ (จำนวนเงินและปลายทางต่างกัน) เช่น ลูกค้าคนเดียวจ่ายเงินให้ merchant สองรายใน step เดียวกัน จึงไม่ใช่ข้อมูลซ้ำและห้ามลบ การ join ตารางอื่นด้วย `(nameorig, step)` จะทำให้จำนวนแถวเพิ่มขึ้น ดังนั้นทุกแหล่งข้อมูลเสริมจะเชื่อมด้วย `txn_id`

### 5.3 Fraud ตามประเภทธุรกรรม

| Type | แถว | แถวที่เป็น fraud | อัตรา fraud |
|---|---|---|---|
| TRANSFER | 532,909 | 4,097 | 0.7688% |
| CASH_OUT | 2,237,500 | 4,116 | 0.1840% |
| CASH_IN | 1,399,284 | 0 | 0% |
| DEBIT | 41,432 | 0 | 0% |
| PAYMENT | 2,151,495 | 0 | 0% |

- fraud รวมทั้งหมด 8,213 แถว (ประมาณ 0.13% ของทุกแถว) และอยู่ใน TRANSFER กับ CASH_OUT เท่านั้น ซึ่งสนับสนุน H1 ในเชิงนับ (ยังไม่ได้ทดสอบทางสถิติ)
- ชื่อ type ใช้ขีดล่าง (`CASH_OUT`) ไม่ใช่ขีดกลางอย่างที่เขียนใน proposal
- อัตรา fraud ของ TRANSFER สูงกว่า CASH_OUT ประมาณ 4.2 เท่า ทั้งที่จำนวน fraud ใกล้กัน เพราะ CASH_OUT มีจำนวนธุรกรรมมากกว่าประมาณ 4.2 เท่า
- RQ1 ถามอัตราส่วนระหว่าง type ที่เสี่ยงที่สุดกับปลอดภัยที่สุด แต่มีสาม type ที่ไม่มี fraud เลย อัตราส่วนนั้นจึงหาค่าไม่ได้ เราจะเทียบ TRANSFER กับ CASH_OUT และระบุว่าอีกสาม type ไม่มี fraud

### 5.4 Flag ของแพลตฟอร์มเป็น baseline ที่อ่อนมาก

| isFlaggedFraud | isFraud | แถว |
|---|---|---|
| 0 | 0 | 6,354,407 |
| 0 | 1 | 8,197 |
| 1 | 1 | 16 |

มีเพียง 16 แถวที่ถูก flag และทั้ง 16 แถวเป็น fraud จริง (precision 100%) แต่จับ fraud ได้ 16 จาก 8,213 แถว (recall ประมาณ 0.19%) อ่อนเกินกว่าจะใช้เป็น baseline ที่มีความหมาย เราจะเลือก baseline ใหม่หลังได้ผลจาก query ที่รอรัน

### 5.5 บัญชีปลายทาง

| ตัวอักษรนำหน้าปลายทาง | แถว | ยอดปลายทางทั้งสองเป็น 0 | แถวที่เป็น fraud |
|---|---|---|---|
| M (merchant) | 2,151,495 | 2,151,495 (ทั้งหมด) | 0 |
| C (ลูกค้า) | 4,211,125 | 165,787 (ประมาณ 3.94%) | 8,213 |

- บัญชี merchant มียอดปลายทางเป็น 0 เสมอ เป็นค่า placeholder ตามโครงสร้าง ไม่ใช่ข้อมูลที่หาย และ merchant ปรากฏเป็นปลายทางของ PAYMENT เท่านั้น
- บัญชีลูกค้าก็มียอดปลายทางเป็น 0 ใน 165,787 แถว proposal เขียนว่าเฉพาะ merchant ที่ไม่มียอด ซึ่งไม่ครบ ETL ต้องจัดการสองกรณีนี้แยกกัน และห้าม impute เหมือนกัน
- fraud ทั้งหมดอยู่ในแถวที่ปลายทางเป็นบัญชีลูกค้า

### 5.6 ความสอดคล้องของยอดเงิน (ข้อมูลสะอาดที่รูปแบบ แต่ไม่ใช่ตรรกะ)

เกณฑ์ที่ใช้ตรวจ: ยอดเดิม บวกจำนวนเงิน (สำหรับ CASH_IN) หรือลบจำนวนเงิน (สำหรับ type อื่น) ต้องเท่ากับยอดใหม่ของต้นทาง (ยอมให้คลาดเคลื่อน 0.01)

| Type | แถว | แถวที่ไม่ตรง | สัดส่วน |
|---|---|---|---|
| CASH_IN | 1,399,284 | 33 | ประมาณ 0% |
| DEBIT | 41,432 | 11,786 | 28.4% |
| PAYMENT | 2,151,495 | 1,101,124 | 51.2% |
| CASH_OUT | 2,237,500 | 1,981,123 | 88.5% |
| TRANSFER | 532,909 | 507,529 | 95.2% |

หลายแถวไม่เป็นไปตามเลขคณิตของยอดคงเหลือแบบง่ายๆ ชุดข้อมูลจึงมีปัญหาจริงให้ ETL จัดการ แม้รูปแบบข้อมูลจะเรียบร้อย เราจะไม่ลบแถวเหล่านี้ (จะทำให้ CASH_OUT และ TRANSFER หายไปเป็นส่วนใหญ่) แต่จะเพิ่มคอลัมน์ธง `balance_consistent` ใน warehouse และรายงานคุณภาพข้อมูลก่อนและหลังทำความสะอาด สาเหตุของ mismatch ยังไม่ทราบ

## 6. การออกแบบ warehouse ที่วางแผนไว้

ยังไม่ได้สร้าง ทิศทางคือ:

- **Fact:** `fact_transaction` หนึ่งแถวต่อหนึ่งธุรกรรม โดยใช้ `txn_id` เป็น degenerate dimension
- **Dimensions:** ประเภทธุรกรรม, เวลา (พร้อมธงวันหยุดและวันเงินเดือน), ช่องทาง และสาขา
- **SCD Type 2** ใน dimension ของสาขา (region และ tier เปลี่ยนระหว่างเดือน)
- **ชั้น Staging** รับทุกแหล่งข้อมูลดิบก่อนเข้า warehouse
- บทบาทของบัญชี (ลูกค้าหรือ merchant) ได้จากตัวอักษรนำหน้า ID

## 7. แหล่งข้อมูลเสริมที่วางแผนไว้

PaySim ยังเป็นแกนหลัก เราเพิ่มแหล่งข้อมูลที่เชื่อมกันได้ 3 ชุด สคริปต์ generator จะอยู่ใน repo นี้และใช้ random seed คงที่ เพื่อให้ใครก็รันซ้ำได้

| แหล่งข้อมูล | Format | เชื่อมด้วย | ปัญหาข้อมูลที่วางแผนใส่ |
|---|---|---|---|
| Channel log (ช่องทางและสาขาของแต่ละธุรกรรม) | CSV 2 ไฟล์ ชื่อคอลัมน์ต่างกัน | `txn_id` | channel เป็น null 3%, ตัวพิมพ์เล็ก 5%, แถวซ้ำ 2%, branch ID ที่ไม่มีใน master 1%, schema drift ระหว่างสองไฟล์ |
| Branch master (ประมาณ 500 สาขา พร้อมประวัติ) | JSON แบบ change log | `branch_id` | ประมาณ 100 สาขาเปลี่ยน region ระหว่างเดือน, สะกด region ไม่สม่ำเสมอ 2% |
| ปฏิทินวันหยุดและวันเงินเดือน | CSV สร้างจากแพ็กเกจ Python `holidays` (ไทย) | วันที่ | ไม่ใส่ (เป็นข้อมูลวันหยุดจริง) วันเงินเดือนเป็นกฎที่เรากำหนดเอง (วันที่ 25 และสิ้นเดือน) |

กฎเพื่อให้ผลลัพธ์ซื่อตรง:

1. สร้าง channel และ branch โดยไม่อิงกับ `isFraud` ไม่เช่นนั้น model จะเรียนรู้แค่ pattern ที่เราใส่เอง
2. รายงานต้องระบุว่าข้อมูลชุดไหนเราสร้างเอง และอัตราของปัญหาที่ใส่ไว้อย่างชัดเจน อัตราเหล่านี้คือ "เฉลย" ที่ใช้ตรวจว่า ETL ทำความสะอาดได้ดีแค่ไหน (`dq_ground_truth.json`)
3. สมมติฐาน: PaySim ไม่มีวันที่ เราจึงกำหนดให้ step 1 คือ 2025-12-01 00:00 และ timestamp = เวลาเริ่มต้น + (step - 1) ชั่วโมง โดยบันทึกไว้ว่าเป็นสมมติฐาน

## 8. Use case ของ OLAP (ฉบับร่าง รอยืนยันกับผู้ใช้จริง)

อาจารย์ต้องการ use case จากผู้ใช้จริง แผนคือสัมภาษณ์คนที่ทำงานด้าน fraud, risk หรือ compliance 1 ถึง 2 คน ประมาณ 15 นาที ด้วยสามคำถาม (ทุกวันหรือทุกสัปดาห์คุณดูอะไรเป็นอย่างแรก, คำถามอะไรที่ตอนนี้ต้องใช้ Excel ทำเป็นชั่วโมง, รายงานอะไรที่ต้องส่งผู้บริหารหรือหน่วยงานกำกับ) ถ้าหาคนไม่ได้ เราจะระบุว่าเป็น persona สมมติ query ร่างมีดังนี้:

1. Fraud ops: อัตรา fraud แยกตาม type, channel และชั่วโมง (ROLLUP/CUBE)
2. Fraud ops: moving average ของอัตรา fraud ราย 6 ชั่วโมงต่อสาขา (window function)
3. Compliance: top 10 สาขาที่มียอด fraud สูงสุดรายสัปดาห์ drill-down จาก region ลงสาขา โดยใช้เวอร์ชันของสาขาที่ใช้ได้ ณ เวลาของธุรกรรม
4. Compliance: ประสิทธิภาพของ flag ของแพลตฟอร์มเทียบกับ fraud จริง แยกตามสัปดาห์และ type
5. Risk: อัตรา fraud ในวันหยุดเทียบกับวันธรรมดา และช่วงวันเงินเดือน แยกตาม type

## 9. สถานะ

ทำแล้ว:

- [x] PostgreSQL 16 รันใน Docker พร้อม volume ถาวร
- [x] โหลด PaySim เข้า `paysim_raw` แล้ว (ยืนยันจำนวน 6,362,620 แถว)
- [x] รัน query สำรวจข้อมูลข้อ 1 ถึง 6 และอ่านผลแล้ว (หัวข้อ 5)

กำลังทำ:

- [ ] โหลด `paysim_raw` ใหม่พร้อม `txn_id` (DDL ที่ปรับแล้วอยู่ในหัวข้อ 4.5) และตรวจสามแถวแรก
- [ ] รัน `04_profile.sql`: อัตรา fraud เมื่อยอดปลายทางเป็นศูนย์ (TRANSFER และ CASH_OUT) และรูปแบบที่อยู่เบื้องหลัง mismatch ของยอดต้นทาง ผลจะใช้กำหนดกฎคุณภาพข้อมูล feature ของ model และ baseline ใหม่

วางแผนไว้:

- [ ] ยืนยันกับอาจารย์ว่าแหล่งข้อมูลเสริมที่สร้างเองรับได้
- [ ] สร้างแหล่งข้อมูลเสริมทั้ง 3 ชุด
- [ ] ETL: ตรวจ schema, dedup, imputation, surrogate key, SCD2, คุณภาพข้อมูลก่อนและหลัง
- [ ] Star schema, ERD และ bus matrix
- [ ] สัมภาษณ์ผู้ใช้ เขียน query OLAP 5 ข้อ ทำ index และ partition และวัดเวลา query ก่อนและหลัง
- [ ] Baseline model, EDA และรายงาน

คำถามที่ยังเปิดอยู่และต้องตรวจในข้อมูล:

- TRANSFER ที่เป็น fraud ไปยังบัญชีที่ต่อมาปรากฏเป็นต้นทางของ CASH_OUT หรือไม่ จำนวน fraud ที่ใกล้กัน (4,097 และ 4,116) ชวนให้สงสัยเช่นนั้น แต่เป็นการเดา ไม่ใช่ผลลัพธ์

## 10. กำหนดส่ง

| งานที่ส่ง | กำหนด | น้ำหนัก |
|---|---|---|
| Progress Report (DW ที่ใช้งานได้, รัน ETL, ERD, benchmark OLAP 5 query, mining เบื้องต้น) พร้อม live demo | อ. 13 ต.ค. 2026 | 25% |
| Presentation (พูดเชิงเทคนิค 10 นาที, ป้องกันสถาปัตยกรรม, live demo) | อ. 17 พ.ย. 2026 | 15% |
| Final Report และ code repository | จ. 30 พ.ย. 2026 | 45% |

ถ้าเวลาไม่พอก่อน Progress Report ให้เลื่อนการตั้งเวลารันด้วย Airflow/dbt และการ tune model ไปทำหลังจากนั้น

## 11. หมายเหตุเรื่องการทำซ้ำได้

- ทุกอย่างรันใน Docker ห้าม commit `.env` หรือ `data/`
- เก็บ DDL, โค้ด ETL และ data generator เป็นไฟล์ `.sql` และ `.py` ใน repo นี้ ส่วน notebook ใช้สำหรับสำรวจเท่านั้น
- ใช้ seed คงที่ในทุก generator
