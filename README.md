USSD Table-Banking Service (Flask)

Overview
- Small Flask-based USSD service for a table-banking platform.
- Supports: contributions, check balance, request loan, repay loan.
- Uses SQLite for persistence (`database.db`).
- Designed to be used with Africa's Talking USSD gateway.

Setup
1. Clone or open this workspace.
2. Create a Python virtual environment and activate it.

PowerShell example:

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

3. (Optional) Create a `.env` with your Africa's Talking credentials if you will use the SDK later:

```
AT_USERNAME=your_username
AT_API_KEY=your_api_key
```

To enable SMS confirmations the app will read `AT_USERNAME` and `AT_API_KEY` from the environment (or from `.env` when using `python-dotenv`). When these are present the server will attempt to send SMS on contribution, loan approval/denial, and repayment events via Africa's Talking.

Sample `.env` for SMS (replace with your real credentials):

```
AT_USERNAME=my_at_username
AT_API_KEY=my_at_api_key
```

Run locally

```powershell
python app.py
```

This starts the Flask app on port 5000.

Expose to the internet for Africa's Talking (testing)
- Use `ngrok` (or similar) to create a public HTTPS URL for `http://localhost:5000/ussd`.

PowerShell ngrok example:

```powershell
# start ngrok on port 5000
ngrok http 5000
```

Register the generated `https://...` URL as your USSD callback in the Africa's Talking Dashboard (USSD -> Manage Applications) or via their API. Africa's Talking will POST these fields to your `/ussd` endpoint: `sessionId`, `serviceCode`, `phoneNumber`, `text`.

USSD behavior summary
- Main menu (first request):
  1. Make contribution -> prompts amount -> adds to user's total contributions
  2. Check balance -> shows total contributions and outstanding loan
  3. Request loan -> prompts amount -> checks eligibility (2x contributions - outstanding) and either grants or denies
  4. Repay loan -> prompts amount -> applies repayment to outstanding loan

Notes & Next steps
- This implementation uses a simple eligibility rule; adjust loan rules, approvals, and repayment rules as needed.
- For production: use a real database, HTTPS, authentication, proper logging and error handling.
- Optionally integrate Africa's Talking SDK (SMS, payments) by using `africastalking` package and env vars from the `.env` file.
 - SMS confirmations are enabled automatically when `AT_USERNAME` and `AT_API_KEY` are set. The code uses `africastalking.SMS.send(message, [phone])`.

Security & secrets
- **Do not commit** the `.env` file or any secret keys to source control. A `.env` file is convenient for local testing but must be kept out of your repository.
- A `.gitignore` has been added to exclude `.env`, the local SQLite DB and typical Python cache files; confirm it is present before committing.
- If you shared an API key publicly (e.g., in a message or pushed to a remote), rotate the key immediately in the Africa's Talking dashboard.

Setting environment variables (PowerShell)
```powershell
# Temporary (current session):
$env:AT_API_KEY = 'your_api_key_here'

# Persistent for your Windows user (requires opening a new shell to take effect):
setx AT_API_KEY "your_api_key_here"
setx AT_USERNAME "your_at_username"
```

If you'd like, I can:
- Add unit tests for the USSD flows.
- Add Dockerfile or a simple deployment guide.
- Implement SMS/Push notifications for loan approvals using Africa's Talking SDK.
