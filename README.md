# Aarogya Hospital — local demonstration
Fictional hospital; never use real patient data. Python 3.12 / FastAPI / Jinja2 / SQLAlchemy / MariaDB. All times Asia/Kolkata. Bootstrap loads from a CDN.

## Ubuntu 24.04 setup
```bash
sudo apt update
sudo apt install -y python3-venv mariadb-server
sudo systemctl enable --now mariadb
sudo mariadb
```
Run SQL (choose your own password):
```sql
CREATE DATABASE hospital CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'hospital'@'127.0.0.1' IDENTIFIED BY 'CHANGE_ME';
GRANT ALL PRIVILEGES ON hospital.* TO 'hospital'@'127.0.0.1';
EXIT;
```
From the extracted project directory:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -c 'import secrets; print(secrets.token_hex(32))'
nano .env
```
Set the generated SESSION_SECRET, database password (URL-encode special characters in DATABASE_URL), and separate strong admin and doctor passwords (at least 12 characters). Then:
```bash
python seed.py
uvicorn main:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000. Admin: admin@example.test. Doctors: doctor1@example.test through doctor12@example.test. Use the passwords you configured. Register a fictional patient separately. Seed creates dated slots for the next 30 days; admin can add more. Seed is intended for an empty database.

## Verification
Register patient, filter by department/date, book a slot, check dashboard, reschedule and cancel. Verify the slot is released. Use another patient to check that booked slots disappear. Login as doctor and verify only own appointments appear. Login as admin and add a department, doctor and schedule. Check /health. Run `python -m unittest discover -s tests` for template syntax checks.

## Design and limits
Reservations have a unique primary key on slot_id; appointment and reservation changes commit atomically. Cancellation preserves appointment history. Admin can edit doctors/departments/facilities and remove unused slots; no destructive doctor deletion. Dated schedules are explicit, not recurring rules. Doctor portal is read-only. No email, payment, doctor photos, password reset, audit log, or medical records. No real emergency contact is supplied. This is a local MVP, not production healthcare software. Before public deployment add HTTPS (SECURE_COOKIES=true), rate limiting, account recovery, migrations, audit logging, privacy review, backups and comprehensive integration/concurrency tests. Nginx, systemd, Terraform, GitHub Actions, Key Vault and Azure Monitor are later deployment phases.
