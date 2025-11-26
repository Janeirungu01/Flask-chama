from flask import Flask, request, Response
from flask_sqlalchemy import SQLAlchemy
import os
from datetime import datetime
from dotenv import load_dotenv
from flask_migrate import Migrate

# Africa's Talking SDK (optional)
try:
    import africastalking
except Exception:
    africastalking = None

app = Flask(__name__)
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'database.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
migrate = Migrate(app, db)

# Load environment variables
load_dotenv()

# Initialize Africa's Talking if credentials present
AT_USERNAME = os.environ.get('AT_USERNAME')
AT_API_KEY = os.environ.get('AT_API_KEY')
afr_available = False
sms = None
if africastalking is not None and AT_USERNAME and AT_API_KEY:
    try:
        africastalking.initialize(AT_USERNAME, AT_API_KEY)
        sms = africastalking.SMS
        afr_available = True
    except Exception as e:
        afr_available = False


def send_sms(to_phone, message):
    """Send SMS using Africa's Talking if available. Returns True on attempt, False otherwise."""
    if not afr_available or sms is None:
        # Fallback: log to stdout so developer can see messages during local testing
        try:
            print(f"[sms-disabled] To: {to_phone} Message: {message}")
        except Exception:
            pass
        return False

    try:
        # `sms.send` expects a list of recipients
        response = sms.send(message, [to_phone])
        print("SMS response:", response)
        return True
    except Exception as e:
        print("Failed to send SMS:", e)
        return False


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    phone = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=True)
    total_contributions = db.Column(db.Float, default=0.0)
    outstanding_loan = db.Column(db.Float, default=0.0)

    def __repr__(self):
        return f"<User {self.phone}>"


class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    type = db.Column(db.String(20), nullable=False)  # contribution, loan, repayment
    amount = db.Column(db.Float, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)


def get_or_create_user(phone):
    user = User.query.filter_by(phone=phone).first()
    if not user:
        user = User(phone=phone)
        db.session.add(user)
        db.session.commit()
    return user


def format_money(x):
    return f"{x:,.2f}"


@app.route('/', methods=['GET'])
def index():
    return 'USSD Table-Banking Service (Flask)'


@app.route('/ussd', methods=['POST'])
def ussd():
    # Africa's Talking sends: sessionId, serviceCode, phoneNumber, text
    session_id = request.values.get('sessionId', '')
    service_code = request.values.get('serviceCode', '')
    phone = request.values.get('phoneNumber', '')
    text = request.values.get('text', '')  # full session text separated by *

    # Normalize phone
    phone = phone.strip()

    user = get_or_create_user(phone)

    # Split input
    if text is None:
        text = ''
    parts = text.split('*') if text != '' else []

    response = ''

    # Main menu
    if text == '' or len(parts) == 0:
        response = 'CON Welcome to TableBank\n'
        response += '1. Make contribution\n'
        response += '2. Check balance\n'
        response += '3. Request loan\n'
        response += '4. Repay loan\n'
        response += '5. Create account'
        return Response(response, mimetype='text/plain')

    choice = parts[0]

    # 1. Make contribution
    if choice == '1':
        # If user entered amount already: text = 1*amount
        if len(parts) == 1 or parts[1] == '':
            response = 'CON Enter contribution amount (e.g. 500)'
            return Response(response, mimetype='text/plain')
        else:
            try:
                amount = float(parts[1])
                if amount <= 0:
                    raise ValueError()
            except Exception:
                response = 'END Invalid amount. Session ended.'
                return Response(response, mimetype='text/plain')

            user.total_contributions += amount
            tx = Transaction(user_id=user.id, type='contribution', amount=amount)
            db.session.add(tx)
            db.session.commit()
            response = f"END Contribution of {format_money(amount)} received. Total contributions: {format_money(user.total_contributions)}"
            # Send SMS confirmation
            try:
                sms_msg = f"Thank you. Contribution of {format_money(amount)} received. Total contributions: {format_money(user.total_contributions)}"
                send_sms(phone, sms_msg)
            except Exception:
                pass
            return Response(response, mimetype='text/plain')

    # 2. Check balance
    if choice == '2':
        response = f"END Balance for {phone}:\nTotal contributions: {format_money(user.total_contributions)}\nOutstanding loan: {format_money(user.outstanding_loan)}"
        return Response(response, mimetype='text/plain')

    # 3. Request loan
    if choice == '3':
        # Prompt for amount
        if len(parts) == 1 or parts[1] == '':
            response = 'CON Enter loan amount to request'
            return Response(response, mimetype='text/plain')
        else:
            try:
                amount = float(parts[1])
                if amount <= 0:
                    raise ValueError()
            except Exception:
                response = 'END Invalid amount. Session ended.'
                return Response(response, mimetype='text/plain')

            # Simple eligibility: loan limit = 2x contributions - outstanding
            eligible = max(0.0, user.total_contributions * 2 - user.outstanding_loan)
            if amount <= eligible:
                user.outstanding_loan += amount
                tx = Transaction(user_id=user.id, type='loan', amount=amount)
                db.session.add(tx)
                db.session.commit()
                response = f"END Loan approved: {format_money(amount)}. Outstanding loan: {format_money(user.outstanding_loan)}"
                # Send SMS notification
                try:
                    sms_msg = f"Loan approved: {format_money(amount)}. Outstanding loan: {format_money(user.outstanding_loan)}"
                    send_sms(phone, sms_msg)
                except Exception:
                    pass
            else:
                response = f"END Loan denied. You are eligible for up to {format_money(eligible)}"
                try:
                    sms_msg = f"Loan request denied. Eligible up to {format_money(eligible)}"
                    send_sms(phone, sms_msg)
                except Exception:
                    pass
            return Response(response, mimetype='text/plain')

    # 4. Repay loan
    if choice == '4':
        if user.outstanding_loan <= 0:
            response = 'END You have no outstanding loan.'
            return Response(response, mimetype='text/plain')

    # 5. Create account
    if choice == '5':
        # flow: 5 -> prompt name, or 5*Name to submit
        if len(parts) == 1 or parts[1] == '':
            response = 'CON Enter your full name to create an account'
            return Response(response, mimetype='text/plain')
        else:
            name = parts[1].strip()
            if not name:
                response = 'END Invalid name. Session ended.'
                return Response(response, mimetype='text/plain')

            # update or create user record with name
            user.name = name
            db.session.add(user)
            db.session.commit()

            # Send welcome SMS
            try:
                sms_msg = 'Thank you for creating an account with us. We value your future.'
                send_sms(phone, sms_msg)
            except Exception:
                pass

            response = f'END Account created for {name}. A welcome message has been sent to {phone}.'
            return Response(response, mimetype='text/plain')

        if len(parts) == 1 or parts[1] == '':
            response = f'CON Your outstanding loan is {format_money(user.outstanding_loan)}\nEnter repayment amount'
            return Response(response, mimetype='text/plain')
        else:
            try:
                amount = float(parts[1])
                if amount <= 0:
                    raise ValueError()
            except Exception:
                response = 'END Invalid amount. Session ended.'
                return Response(response, mimetype='text/plain')

            repay_amount = min(amount, user.outstanding_loan)
            user.outstanding_loan -= repay_amount
            tx = Transaction(user_id=user.id, type='repayment', amount=repay_amount)
            db.session.add(tx)
            db.session.commit()

            if amount > repay_amount:
                change = amount - repay_amount
                response = f"END Repayment received {format_money(repay_amount)}. Outstanding loan: {format_money(user.outstanding_loan)}. Change: {format_money(change)}"
                try:
                    sms_msg = f"Repayment received {format_money(repay_amount)}. Outstanding loan: {format_money(user.outstanding_loan)}. Change: {format_money(change)}"
                    send_sms(phone, sms_msg)
                except Exception:
                    pass
            else:
                response = f"END Repayment received {format_money(repay_amount)}. Outstanding loan: {format_money(user.outstanding_loan)}"
                try:
                    sms_msg = f"Repayment received {format_money(repay_amount)}. Outstanding loan: {format_money(user.outstanding_loan)}"
                    send_sms(phone, sms_msg)
                except Exception:
                    pass
            return Response(response, mimetype='text/plain')

    # Unknown option
    response = 'END Invalid option. Session ended.'
    return Response(response, mimetype='text/plain')


@app.route('/exit', methods=['POST'])
def exit_app():
    """Shutdown the development server. Protect with ADMIN_EXIT_TOKEN in environment."""
    # Token may be sent as form param `token` or header `X-Exit-Token`
    req_token = request.values.get('token') or request.headers.get('X-Exit-Token')
    admin_token = os.environ.get('ADMIN_EXIT_TOKEN')
    if not admin_token:
        return Response('Exit token not configured on server.', status=403)
    if not req_token or req_token != admin_token:
        return Response('Unauthorized', status=401)

    shutdown = request.environ.get('werkzeug.server.shutdown')
    if shutdown is None:
        # If not running under the Werkzeug server (gunicorn/uvicorn), try os._exit
        try:
            resp = Response('Server shutting down (forced).', status=200)
            def _exit_later():
                import time
                time.sleep(0.5)
                os._exit(0)
            import threading
            threading.Thread(target=_exit_later).start()
            return resp
        except Exception:
            return Response('Unable to shut down server.', status=500)

    shutdown()
    return Response('Server shutting down...', status=200)


if __name__ == '__main__':
    # Initialize database on startup
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5000, debug=True)
