"""Small script to send a test welcome SMS using the app's send_sms helper.

Usage (PowerShell):
    . .\venv\Scripts\Activate.ps1
    python send_sms_test.py +254700000000 "Test welcome message"

This script imports `send_sms` from `app.py` so run it from the project directory.
"""
import sys
import os

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(__file__))

try:
    from app import send_sms
except Exception as e:
    print("Failed to import send_sms from app.py:", e)
    raise


def main():
    if len(sys.argv) < 3:
        print("Usage: python send_sms_test.py <phone> <message>")
        return

    phone = sys.argv[1]
    message = sys.argv[2]

    ok = send_sms(phone, message)
    if ok:
        print("SMS send attempted (SDK reported success).")
    else:
        print("SMS not sent (SDK disabled or failed). Check logs and credentials.")


if __name__ == '__main__':
    main()
