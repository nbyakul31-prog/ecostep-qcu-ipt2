# EcoStep QCU (IPT2) — Rubric Analysis & Defense Checklist

> **Prepared against:** `IPT-Rubrics.docx` (Group System Development, Group Project Documentation, Individual Grade, and Peer-to-Peer Evaluation)
>
> **Status:** Software app (`ecostep_app/`) and database (`schema.sql`) are in great shape, while **Project Documentation**, **physical ESP32 flashing (`ADS1115` + `D13`)**, **live SIA `.env` testing**, and a **repo `tests/` folder** are the main items left before defense.

---

## Quick Plain-English Cheat Sheet (Read This First!)

If you don't want to read through long grading tables, here is the honest status of our whole project in 4 simple points:

1. **Our Python app & database can already score high (`~76%–82%` right now, easily `~90%+` after quick fixes):** We have real working pages (`Live Telemetry`, `Time & Equivalences`, `100-Step Runs`, `5V Sign Tests`, `Asset Inventory`), real PostgreSQL saving, `½CV²` supercapacitor energy math, offline saving if Wi-Fi drops, and an XML bridge to the SIA101 web app.
2. **Our biggest weak spot right now is our Paperwork / Documentation (`~62%–70%`):** Our Proposal file still has `[ INSERT ... ]` blanks, some old files still talk about parts we changed (`ATmega328P`, `battery bank`, `D34/D35/D32`), and we haven't combined everything into one clean final document with diagrams (ERD, Flowchart, Use Case), screenshots, test cases, and a user manual yet.
3. **3 quick technical gaps can lose easy points if a strict panelist catches them:**
   - The new `ADS1115` + `D13` button code in `esp32_micropython/main.py` hasn't been uploaded and tested on the actual plugged-in ESP32 yet.
   - Our desktop app currently has **no login screen or Admin PIN** (strict graders sometimes look for `"Authentication & authorization"` under Security).
   - Our test scripts are sitting in temporary folders instead of a proper `tests/` folder inside GitHub.
4. **Defense Tip (Own the pivot honestly):** If panelists ask why the old proposal said *"web dashboard & battery bank"* while this app is a *"desktop app tracking a supercapacitor"*, explain clearly: desktop + USB-C serial reads footsteps smoothly without browser lag, local supercapacitor (`KAMCAP 1.0F`) tracks real `½CV²` energy, and the app still syncs XML straight to the SIA101 web dashboard.

---

## 1. Where Your Points Stand Right Now (At a Glance)

> **Plain English:** Code is already strong; paperwork and final hardware/SIA live testing are what separate a passing grade from a `90%+` defense.

- **I. Group Grade – System Development (`100%`):** **~76% – 82% right now → ~90% – 94% after pre-defense fixes**
  - *Main things holding it back:* No desktop login/PIN (`Security 10%`), ESP32 not flashed/tested live yet, `.env` SIA link not configured yet, no `tests/` folder in the repo.
- **II. Group Grade – Project Documentation (`100%`):** **~62% – 70% right now → ~88% – 93% after assembling final docs**
  - *Main things holding it back:* Hardware/app changed (`ADS1115` on `D15/D2`, `D13` button, `1N5399`, `KAMCAP 1.0F`, Supercap `½CV²`) while Proposal, `README.md`, ERD/UML diagrams, UI screenshots, Test Matrix, and User Manual still need updating/combining.
- **III. Individual Grade (`100%`):** **Depends on rehearsal → 90%+ if everyone knows their assigned part**
  - *Main thing needed:* Split who demos Desktop/DB, who demos Hardware/ESP32, and who demos SIA XML/Docs, and practice the Q&A answers below.
- **IV. Peer-to-Peer Evaluation (`100%`):** **Trackable → 95%+**
  - *Main thing needed:* Give documentation-heavy and hardware-heavy members clear tasks now so everybody has real proof of contribution.

---

## 2. Part I: Group Grade — System Development (`100%`)

> **Plain English:** This is how the teacher/panel grades our actual working app, ESP32 setup, PostgreSQL database, safety checks, and live demo.

### 1. Functionality and Features (`20%`)
*Plain English: Does the app actually do everything promised—add/edit/delete records, do the right energy math, and match our project goals?*
- **What's already strong:**
  - All 5 tabs work: **Live Telemetry** (animated voltage gauge, **Supercap Energy `½CV²`**, live graph, `Serial Diagnostics`, offline `Quick Step` button), **Time & Equivalences** (`1h / 10h / 24h / 48h / 7d` charts, walking speed, `Seed/Clear Demo`, Device Equivalence Calculator), **100-Step Runs** (Create/Edit/Soft-Delete/Restore + CSV export), **5V Sign Tests** (`1.5 kΩ` Full vs `10 kΩ` Dim tests), and **Asset Inventory** (3-panel list + filters).
- **What needs fixing / watching out for:**
  - **Proposal mismatch:** `EcoStep_Analytics_Software_Project_Proposal.md` talks about an *"intermediate battery bank"*, *"USB phone charging ports"*, and a *"12V pathway light"*, while our real tile only has the **`1.0F` supercapacitor** + **5V sign load** (the battery `%` and 12V runtime numbers in `analytics.py` are campus-scale projections/calculators). Make sure you update the proposal wording so they match!
  - **Old seed list in `db.py`:** `DEFAULT_COMPONENTS` in `ecostep_app/db.py` still seeds older specs (`4x 1N5819 Schottky`, `6600uF` cap) instead of your real parts (`1N5399` diodes, `KAMCAP 1.0F`, `ADS1115`, `D13` button).

### 2. Integration of Programming Technologies (`20%`)
*Plain English: Did we properly connect multiple tech pieces together (hardware + desktop UI + database + web API) cleanly instead of cramming everything into one messy script?*
- **What's already strong:**
  - **ESP32 + `ADS1115` (`esp32_micropython/main.py`):** Reads supercap voltage on `A0` (`D15` `SCL` / `D2` `SDA`) + counts steps on `D13`, sending `DATA` and `CAP` lines at `115200` baud over USB-C.
  - **Desktop App + Background Serial (`ecostep_app/serial_worker.py`, `app.py`, `views.py`, `theme.py`):** Non-blocking background listener keeps the CustomTkinter + Matplotlib UI (`Forest Dark` & `Eco Light`) smooth without freezing.
  - **PostgreSQL (`ecostep_app/db.py`, `schema.sql`):** Thread-safe DB layer (`threading.RLock`) that even auto-starts the local workspace Postgres cluster (`127.0.0.1:5433`).
  - **SIA101 XML Bridge (`ecostep_app/sia_sync.py`):** Background thread turns runs, live batches, soft-deletes, and 5V sign tests into XSD-compliant XML and sends them to `/api/ingest` and `/api/runs/<id>`.
- **What needs fixing:**
  - **ESP32 code isn't flashed onto the real board yet** (only tested with a simulator/mock so far), and `.env` still needs the live SIA Render URL + API key.
  - **`sqlalchemy` is listed in `ecostep-qcu-ipt2/requirements.txt` even though `db.py` uses `psycopg2` directly:** Either remove `sqlalchemy` from `requirements.txt` so panelists don't ask about ORM models we don't use, and explain our clean 3-layer split (UI → Analytics/XML → DB + Serial Worker).

### 3. System Design and User Interface (`10%`)
*Plain English: Does the app look clean, consistent, easy to click around, and readable on screen?*
- **What's already strong:** Custom neon KPI cards (`NeonKpiCard`, `NeonHorizonCard`), animated analog meter (`VoltageMeterCanvas`), battery ring (`BatteryRingCanvas`), Dark/Light theme switcher, CSV export, and `SerialDiagnosticsDrawer` (passed `verify_ui.py` at `1600x975`).
- **What to watch out for:** Test the app on your actual **presentation laptop + classroom projector** (`1280x720` or `1366x768`, `125%/150%` scaling) beforehand so nothing gets cut off at the bottom or sides.

### 4. Database Design and Management (`10%`)
*Plain English: Is PostgreSQL cleanly structured into proper tables with keys and rules so data doesn't get corrupted?*
- **What's already strong:** Proper 4-table **3NF schema** in `ecostep_app/schema.sql` (`components`, `measurement_runs`, `telemetry_logs`, `sign_tests`), `ON DELETE RESTRICT` on `components` (protects used hardware from accidental deletion), `ON DELETE CASCADE` on logs/sign tests, `is_deleted` soft-delete + restore, indexes, and SQL-injection-safe `%s` queries throughout `db.py`.
- **Minor gaps:** Status/path text fields (`charging_path`, `status`, `sign_mode`) are checked by UI dropdowns rather than SQL `CHECK (... IN (...))` rules, and timestamps mix local `datetime.now()` with Postgres `NOW()`.

### 5. Data Validation and Error Handling (`10%`)
*Plain English: Does the app block bad inputs (like negative numbers or blank names) and handle Wi-Fi/USB errors without crashing?*
- **What's already strong:** `db.py` blocks blank names, `quantity <= 0`, `steps_count <= 0`, negative energy, invalid `load_ma` (`0..5000`), and negative runtime when adding runs/tests; forms show clean popup errors; `serial_worker.py` reports USB errors safely; `sia_sync.py` catches offline errors (`requests.RequestException`), `401` auth errors, and skips sign tests above SIA's `500 mA` polyfuse limit.
- **Easy 5-minute fixes to make:**
  - `db.update_sign_test()` (`db.py:621`) forgot the `rt_min < 0` check that `db.add_sign_test()` (`db.py:595`) has — copy that check over!
  - Add sane voltage bounds on `adc_peak_volts` inside `create_run()` / `update_run()`, and double-check malformed boot lines when first plugging in the real ESP32.

### 6. Security and Reliability (`10%`)
*Plain English: Is data protected from tampering, crashes, unauthorized access, and Wi-Fi dropouts?*
- **What's already strong:** `X-API-Key` header check for SIA (`/api/verify-key`), XML special-character escaping (`xml.sax.saxutils.escape()`), **strips `operator_name` (student privacy)** before sending XML online, parameterized SQL queries, `.gitignore` hides `.env`, and **offline PostgreSQL buffering** keeps every footstep even with zero Wi-Fi.
- **BIGGEST RUBRIC QUESTION HERE:** Right now `README.md` describes the desktop app as *"Direct Open-Access (no login barriers)"*. Because the rubric explicitly lists **"Authentication, authorization"**, a strict panelist might ask where the desktop login is.
  - *Best quick fix:* Add a simple hashed **Operator / Admin PIN lock** (so anyone can view telemetry, while Admin PIN unlocks editing/deleting runs or changing DB/SIA settings).
  - *Backup defense if kept open-access:* Explain that it's a single-operator lab workstation protected by **PostgreSQL login (`PG_USER`/`PG_PASSWORD`)**, `.env` local secrets, and **SIA `X-API-Key` auth**.

### 7. Testing and Quality Assurance (`5%`)
*Plain English: Did we properly test features and prove bugs were checked and fixed?*
- **What's missing:** Earlier check scripts (`test_ecostep_e2e.py`, `test_full_ipt2.py`, `verify_ui.py`) are in temporary folders, **not inside a `tests/` folder in the GitHub repo**, and the physical ESP32 (`ADS1115` + `D13`) still needs a live hardware test run after flashing.

### 8. System Demonstration and Presentation (`5%`)
*Plain English: Will our live demo flow smoothly without awkward crashes or fumbling?*
- **Built-in safety net:** You can demo **real ESP32 hardware** AND show `Serial Diagnostics` raw packets live — plus you have `Quick Step` and `Seed Demo (7D)` ready as instant backup if classroom cables act up.
- **Rehearse a tight 5-minute flow:** Plug ESP32 → stomp/press `D13` button & show Voltage + `½CV²` → show `1H..7D` charts & Equivalences → add/edit/soft-delete a `100-Step Run` & `5V Sign Test` → hit SIA sync & show it on the live web dashboard.

### 9. Innovation and Practical Application (`5%`)
*Plain English: Is this actually useful and creative for QCU?*
- **Very strong:** Solves real campus energy waste at QCU San Bartolome entrances, aligns with Philippine clean-energy laws (RA 11285 / RA 9513), measures real **`½CV²` supercapacitor energy**, translates Joules into relatable phone `%` and LED runtime, and stays under **₱500** for a working prototype.

### 10. Deployment and System Readiness (`5%`)
*Plain English: Could someone install and actually use this right now?*
- **Blockers left before demo day:** (1) Flash `esp32_micropython/boot.py` + `main.py` onto the ESP32, (2) fill `.env` and confirm SIA shows green `● Online`, (3) add `tests/` folder, (4) push everything to `ecostep-qcu-ipt2`.

---

## 3. Part II: Group Grade — Project Documentation (`100%`)

> **Plain English:** Right now our written files are scattered and slightly outdated compared to the code. Merging and updating them into ONE clean PDF/DOCX manuscript is the fastest way to jump from `~65%` to `90%+`.

1. **Introduction & Project Background (`10%`) — *Needs updates***
   - *Have:* `EcoStep_Analytics_Software_Project_Proposal.md` & `QCU_Piezoelectric_Floor_Generator_Research_and_SRS.md`.
   - *Fix:* Fill in the **`[ INSERT YOUR PROJECT TITLE HERE ]`** and **`[ Insert Member Name 2..10 ]`** blanks, and update the overview to match the real **Desktop App + PostgreSQL + ESP32/ADS1115 + 1.0F Supercap + SIA101 XML Bridge**.
2. **System Analysis & Requirements (`10%`) — *Needs software update***
   - *Fix:* List our real software Functional Requirements (FR1–FR6: Serial UART reading, `½CV²` energy calculation, Runs/Sign/Inventory CRUD, Horizon charts, SIA XML sync) and Non-Functional Requirements (offline saving, smooth UI, SQL/XML safety) instead of only the older AR101 hardware specs.
3. **System Design & Architecture (`15%`) — *Needs UML diagrams + pinout sync***
   - *Have:* Great hardware wiring schematics (`ecostep_complete_wiring.html`, `ecostep_complete_circuit.svg`, `WIRE_REQUIREMENTS.md`).
   - *Fix:* Add software **Block Architecture Diagram**, **Use Case Diagram**, **Flowchart** (Step → `ADS1115`/`D13` → ESP32 → `serial_worker` → `db.py` → `sia_sync` XML → Render), and **Sequence Diagram**. Also update `ecostep-qcu-ipt2/README.md` so it shows `ADS1115` (`D15/D2`) + `D13` instead of old `D34/D35/D32`.
4. **Database Documentation (`10%`) — *Needs visual ERD + table list***
   - *Have:* Exact SQL tables in `ecostep_app/schema.sql`.
   - *Fix:* Draw a clean **ERD** of the 4 tables (`components`, `measurement_runs`, `telemetry_logs`, `sign_tests`) showing `1:N` links and `RESTRICT`/`CASCADE` rules, plus a **Data Dictionary** table (column name, type, constraints, meaning).
5. **System Implementation & Integration (`15%`) — *Needs plain write-up***
   - *Fix:* Add a short explanation of each module (`app.py`, `views.py`, `theme.py`, `db.py`, `analytics.py`, `serial_worker.py`, `sia_sync.py`, `config.py`), MicroPython (`main.py`), and how the SIA101 REST + XSD XML endpoints work (`/api/health`, `/api/verify-key`, `/api/ingest`, `/api/runs/<id>`).
6. **User Interface Documentation (`10%`) — *Missing***
   - *Fix:* Take clean screenshots (Dark & Light themes) of every tab + the DB & SIA Setup dialogs, with short callouts explaining what each screen/button does.
7. **Testing & Evaluation (`10%`) — *Needs formal matrix***
   - *Fix:* Write a **Test Case Table (`TC-01` to `TC-12`)** showing Expected vs. Actual Result (Passed) for: live ESP32 serial read, `ADS1115` voltage read, `D13` step count, `½CV²` math, CRUD + negative-value blocking, soft-delete/restore, CSV export, and SIA offline queue + auto-sync.
8. **User Manual / Installation Guide (`5%`) — *Needs combining***
   - *Fix:* Merge setup steps from `README.md` + `WIRE_REQUIREMENTS.md` into one beginner-friendly guide (installing Python & PostgreSQL, flashing ESP32 via `esptool`/`mpremote`, setting up `.env`, and fixing common errors like wrong COM port or `401`).
9. **Conclusion & Recommendations (`5%`) — *Missing for IPT2***
   - *Fix:* Summarize what the system achieved, honest limits of piezoelectric output vs. `1.0F` supercap storage, and future upgrades (multi-user Admin RBAC, encrypted OS credential storage, solar-hybrid input, wireless MQTT/Wi-Fi tiles).
10. **Technical Writing & Formatting (`10%`) — *Needs final consistency pass***
    - *Fix:* Remove leftovers mentioning *"ATmega328P"* or *"12V battery wired"* where we mean the **ESP32 + ADS1115 + KAMCAP 1.0F** prototype, standardize references (JR East, TIP Manila, RA 11285), and clean up headings/page numbers before exporting to PDF.

---

## 4. Part III: Individual Grade (`100%`) & Defense Questions

> **Plain English:** Even in a group grade, **`100%` of your Individual Grade** comes from proving *you personally* built/understand your part (`Contribution 25%`, `Technical Knowledge 20%`, `Live Demo 15%`, `Oral Presentation 15%`, `Q&A 15%`, `Teamwork 5%`, `Time Management 5%`).

### Easy 3-Lane Role Split for Presentation Day
1. **Desktop UI, Analytics & Database Lead:** Explains `app.py`, `views.py`, `analytics.py`, `db.py`, `schema.sql` — demos live gauge, `½CV²` supercap card, CRUD runs, soft-delete, and CSV export.
2. **Hardware & ESP32 Telemetry Lead(s):** Explains tile box, `1N5399` bridge, `KAMCAP 1.0F` supercap, `ADS1115` (`D15/D2`) + `D13` button, and `esp32_micropython/main.py` — demos live `DATA`/`CAP` packets in `Serial Diagnostics`.
3. **SIA101 Web Bridge, QA & Docs Lead(s):** Explains `sia_sync.py` XML format, offline PostgreSQL queue, `config.py`, Test Cases, ERD/UML, and final manuscript — demos `Test Connection` and live SIA web sync.

### Top 6 Likely Panel Questions (Memorize These Short Answers!)
1. **"Why did your proposal say 'web dashboard & battery bank', when this is a desktop app with a supercapacitor?"**
   - *Say:* Desktop + USB-C serial captures fast footsteps reliably without browser lag, while still pushing automated XSD XML to our SIA101 web dashboard. On hardware, we wired a real `KAMCAP 1.0F` supercapacitor (`E = ½CV²`) to measure real step-by-step voltage gain safely, while the Battery `%` & 12V modules project campus scaling.
2. **"How does the app calculate Supercapacitor Energy?"**
   - *Say:* In `analytics.py` (`compute_supercap_energy()`), it uses `E = 0.5 × C × V²` (`C = 1.0 F`) from the `ADS1115` (`A0`) voltage reading (`CAP` / peak `V_cap`), then converts Joules to `mWh` (`J ÷ 3.6`).
3. **"Why use an external `ADS1115` and `D13` button instead of only ESP32 built-in pins?"**
   - *Say:* ESP32's built-in ADC is noisy at tiny millivolt changes on a `1.0F` supercap, whereas `ADS1115` (`A0` over `D15/D2` I2C) gives clean 16-bit accuracy. And `D13` (`Pin.PULL_UP`) cleanly counts each step press without noise triggers.
4. **"Where is the login / security authentication?"**
   - *Say:* (Demo our Admin/Operator PIN if we add it; otherwise say:) It's a single-station lab collector secured by PostgreSQL user/password auth, parameterized `%s` SQL queries, gitignored `.env` secrets, PII stripping (`operator_name` removed from XML), XML escaping, and `X-API-Key` authentication to SIA101.
5. **"What happens if the internet/Wi-Fi disconnects during testing?"**
   - *Say:* Nothing is lost. Every step, run, and sign test saves to local PostgreSQL first (`sia_synced = FALSE`). `sia_sync.py` catches connection failures, displays `Offline (N queued)`, and auto-syncs everything once Wi-Fi returns.
6. **"Why `ON DELETE RESTRICT` on `components`, but `ON DELETE CASCADE` on `telemetry_logs`?"**
   - *Say:* `RESTRICT` stops anyone from accidentally deleting hardware components that old experiment runs point to. `CASCADE` (plus soft-delete `is_deleted` on runs) keeps child step logs and sign tests clean if a run is removed.

---

## 5. Part IV: Peer-to-Peer Evaluation (`100%`)

> **Plain English:** Groupmates rate each other on **Contribution (`25%`)**, **Cooperation (`20%`)**, **Responsibility (`20%`)**, **Communication (`15%`)**, **Problem-Solving (`10%`)**, and **Professionalism (`10%`)**.

- Keep everyone's tasks visible in group chat / GitHub commits so nobody is left out when peer grading starts.
- Give documentation/QA members clear right-now jobs (filling Proposal blanks, drawing ERD/Flowchart, screenshotting every tab, and running the Test Case table) while coders/hardware members finish flashing the ESP32 and live SIA sync.

---

## 6. Simple Before-Defense To-Do List (In Priority Order)

> **Plain English:** Follow this exact order so you get the biggest grade boost with the least wasted time:

1. **[MUST DO — Hardware] Flash & Live-Test the ESP32:** Upload `esp32_micropython/boot.py` and `main.py` (`ADS1115` + `D13`), plug into `ecostep_app`, and verify real `DATA` and `CAP` lines move the Voltage Meter & `½CV²` KPI card.
2. **[MUST DO — Config & Quick Code Fixes] Set `.env` + Patch Small Validation Bugs:** Enter live `SIA_URL` & `SIA_API_KEY` and test `● Online`; add `rt_min < 0` check to `db.update_sign_test()`; add voltage bounds; update `DEFAULT_COMPONENTS` (`1N5399` + `KAMCAP 1.0F`); remove unused `sqlalchemy` from `requirements.txt`.
3. **[HIGH ROI — Security `10%`] Consider Adding a Simple Operator/Admin PIN Gate:** A quick hashed PIN lock for editing/deleting/settings completely shuts down any *"missing login/auth"* deduction.
4. **[HIGH ROI — Testing `5%` & Docs `10%`] Add a `tests/` Folder in the Repo:** Put clean automated tests (Supercap math, DB CRUD/validation, XML escaping/offline queue) inside `ecostep-qcu-ipt2/tests/`.
5. **[MUST DO — Paperwork `100%`] Build One Final Updated DOCX/PDF Manuscript:** Combine filled Proposal + updated SRS + ERD/Data Dictionary + UML/Flowchart + Screenshots + Test Matrix + User Manual.
6. **[FINAL PUSH] Sync Everything to GitHub (`ecostep-qcu-ipt2`):** Push updated `main.py`, `WIRE_REQUIREMENTS.md`, updated `README.md` pinout, `tests/`, and final polish before presentation day.
