"""Add `name` column to `user` table in database.db if missing.

Usage (PowerShell):
    . .\venv\Scripts\Activate.ps1
    python .\scripts\add_name_column.py

This script makes a backup copy of database.db to database.db.bak before altering.
"""
import sqlite3
import shutil
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'database.db')
BACKUP_PATH = DB_PATH + '.bak'

if not os.path.exists(DB_PATH):
    print(f"Database not found at {DB_PATH}")
    raise SystemExit(1)

print(f"Backing up {DB_PATH} to {BACKUP_PATH}...")
shutil.copy2(DB_PATH, BACKUP_PATH)

con = sqlite3.connect(DB_PATH)
cur = con.cursor()

# Check if column exists
cur.execute("PRAGMA table_info(user)")
cols = [r[1] for r in cur.fetchall()]
if 'name' in cols:
    print("Column 'name' already exists. Nothing to do.")
else:
    print("Adding column 'name' to 'user' table...")
    try:
        cur.execute("ALTER TABLE user ADD COLUMN name VARCHAR(100)")
        con.commit()
        print("Column added successfully.")
    except Exception as e:
        print("Failed to add column:", e)
        print("Restoring backup...")
        con.close()
        shutil.copy2(BACKUP_PATH, DB_PATH)
        print("Backup restored.")
        raise

con.close()
print("Done. You can now restart the Flask app.")
