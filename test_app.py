"""Unit tests for the USSD Table-Banking Flask app.

Run tests with:
    pytest test_app.py -v
    
Or with coverage:
    pytest test_app.py --cov=app --cov-report=html
"""
import pytest
import os
import tempfile
from app import app, db, User, Transaction


@pytest.fixture
def client():
    """Create a test client with a temporary database."""
    # Use an in-memory SQLite database for testing
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    app.config['TESTING'] = True
    
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


@pytest.fixture
def app_context():
    """Provide app context for database operations."""
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    with app.app_context():
        db.create_all()
        yield
        db.drop_all()


class TestUSSDMenu:
    """Test the main USSD menu."""
    
    def test_main_menu_empty_text(self, client):
        """Test main menu is shown when text is empty."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000000',
            'text': ''
        })
        assert response.status_code == 200
        assert 'CON' in response.data.decode()
        assert 'Welcome to TableBank' in response.data.decode()
        assert '1. Make contribution' in response.data.decode()
        assert '2. Check balance' in response.data.decode()
        assert '3. Request loan' in response.data.decode()
        assert '4. Repay loan' in response.data.decode()
        assert '5. Create account' in response.data.decode()

    def test_index_route(self, client):
        """Test the index route."""
        response = client.get('/')
        assert response.status_code == 200
        assert 'USSD Table-Banking Service' in response.data.decode()


class TestContribution:
    """Test contribution flow."""
    
    def test_contribution_prompt_amount(self, client):
        """Test contribution prompts for amount."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000000',
            'text': '1'
        })
        assert response.status_code == 200
        assert 'CON' in response.data.decode()
        assert 'Enter contribution amount' in response.data.decode()

    def test_contribution_valid_amount(self, client):
        """Test valid contribution."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000000',
            'text': '1*500'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Contribution of 500.00 received' in response.data.decode()
        
        # Verify user was created and contribution recorded
        user = User.query.filter_by(phone='+254700000000').first()
        assert user is not None
        assert user.total_contributions == 500.0

    def test_contribution_invalid_amount(self, client):
        """Test invalid contribution amount."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000000',
            'text': '1*abc'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Invalid amount' in response.data.decode()

    def test_contribution_negative_amount(self, client):
        """Test negative contribution amount."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000000',
            'text': '1*-100'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Invalid amount' in response.data.decode()


class TestCheckBalance:
    """Test balance check flow."""
    
    def test_check_balance_new_user(self, client):
        """Test balance check for new user."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000001',
            'text': '2'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Total contributions: 0.00' in response.data.decode()
        assert 'Outstanding loan: 0.00' in response.data.decode()

    def test_check_balance_with_contributions(self, client):
        """Test balance check with existing contributions."""
        phone = '+254700000002'
        # Make a contribution first
        client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '1*1000'
        })
        
        # Check balance
        response = client.post('/ussd', data={
            'sessionId': 'test-2',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '2'
        })
        assert response.status_code == 200
        assert 'Total contributions: 1,000.00' in response.data.decode()


class TestLoanRequest:
    """Test loan request flow."""
    
    def test_loan_prompt_amount(self, client):
        """Test loan request prompts for amount."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000003',
            'text': '3'
        })
        assert response.status_code == 200
        assert 'CON' in response.data.decode()
        assert 'Enter loan amount to request' in response.data.decode()

    def test_loan_approved(self, client):
        """Test loan approval when eligible."""
        phone = '+254700000004'
        # Make contribution first
        client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '1*1000'
        })
        
        # Request loan (eligible: 2x contributions = 2000)
        response = client.post('/ussd', data={
            'sessionId': 'test-2',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '3*1500'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Loan approved: 1,500.00' in response.data.decode()
        
        # Verify loan recorded
        user = User.query.filter_by(phone=phone).first()
        assert user.outstanding_loan == 1500.0

    def test_loan_denied_exceeds_limit(self, client):
        """Test loan denial when exceeding eligibility."""
        phone = '+254700000005'
        # Make contribution
        client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '1*500'
        })
        
        # Request loan exceeding limit (eligible: 2x500 = 1000)
        response = client.post('/ussd', data={
            'sessionId': 'test-2',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '3*2000'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Loan denied' in response.data.decode()
        assert 'eligible for up to 1,000.00' in response.data.decode()


class TestRepayment:
    """Test loan repayment flow."""
    
    def test_repay_no_loan(self, client):
        """Test repayment when user has no outstanding loan."""
        phone = '+254700000006'
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '4'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'no outstanding loan' in response.data.decode()

    def test_repay_prompt_amount(self, client):
        """Test repayment prompts for amount."""
        phone = '+254700000007'
        # Create contribution and loan
        client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '1*1000'
        })
        client.post('/ussd', data={
            'sessionId': 'test-2',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '3*500'
        })
        
        # Prompt for repayment amount
        response = client.post('/ussd', data={
            'sessionId': 'test-3',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '4'
        })
        assert response.status_code == 200
        assert 'CON' in response.data.decode()
        assert 'outstanding loan is 500.00' in response.data.decode()

    def test_repay_exact_amount(self, client):
        """Test repayment of exact loan amount."""
        phone = '+254700000008'
        # Create contribution and loan
        client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '1*1000'
        })
        client.post('/ussd', data={
            'sessionId': 'test-2',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '3*500'
        })
        
        # Repay exact amount
        response = client.post('/ussd', data={
            'sessionId': 'test-3',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '4*500'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Repayment received 500.00' in response.data.decode()
        assert 'Outstanding loan: 0.00' in response.data.decode()
        
        # Verify loan cleared
        user = User.query.filter_by(phone=phone).first()
        assert user.outstanding_loan == 0.0

    def test_repay_more_than_outstanding(self, client):
        """Test repayment with overpayment (change returned)."""
        phone = '+254700000009'
        # Create contribution and loan
        client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '1*1000'
        })
        client.post('/ussd', data={
            'sessionId': 'test-2',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '3*500'
        })
        
        # Repay more than outstanding
        response = client.post('/ussd', data={
            'sessionId': 'test-3',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '4*600'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Repayment received 500.00' in response.data.decode()
        assert 'Change: 100.00' in response.data.decode()


class TestAccountCreation:
    """Test account creation flow."""
    
    def test_create_account_prompt_name(self, client):
        """Test account creation prompts for name."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000010',
            'text': '5'
        })
        assert response.status_code == 200
        assert 'CON' in response.data.decode()
        assert 'Enter your full name' in response.data.decode()

    def test_create_account_success(self, client):
        """Test successful account creation."""
        phone = '+254700000011'
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '5*John Doe'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Account created for John Doe' in response.data.decode()
        
        # Verify user stored with name
        user = User.query.filter_by(phone=phone).first()
        assert user is not None
        assert user.name == 'John Doe'

    def test_create_account_empty_name(self, client):
        """Test account creation with empty name."""
        response = client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': '+254700000012',
            'text': '5*'
        })
        assert response.status_code == 200
        assert 'END' in response.data.decode()
        assert 'Invalid name' in response.data.decode()


class TestExitEndpoint:
    """Test the exit endpoint."""
    
    def test_exit_no_token_configured(self, client):
        """Test /exit returns 403 when ADMIN_EXIT_TOKEN not set."""
        response = client.post('/exit', data={'token': 'any'})
        assert response.status_code == 403

    def test_exit_wrong_token(self, client, monkeypatch):
        """Test /exit returns 401 with wrong token."""
        monkeypatch.setenv('ADMIN_EXIT_TOKEN', 'correct-token')
        response = client.post('/exit', data={'token': 'wrong-token'})
        assert response.status_code == 401

    def test_exit_correct_token(self, client, monkeypatch):
        """Test /exit with correct token."""
        monkeypatch.setenv('ADMIN_EXIT_TOKEN', 'test-token')
        response = client.post('/exit', data={'token': 'test-token'})
        # Can't easily test the actual shutdown in tests, but verify endpoint accepts it
        assert response.status_code == 200


class TestMultipleTransactions:
    """Test multiple transactions for same user."""
    
    def test_multiple_contributions(self, client):
        """Test user making multiple contributions."""
        phone = '+254700000020'
        
        # First contribution
        client.post('/ussd', data={
            'sessionId': 'test-1',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '1*500'
        })
        
        # Second contribution
        client.post('/ussd', data={
            'sessionId': 'test-2',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '1*700'
        })
        
        # Check balance
        response = client.post('/ussd', data={
            'sessionId': 'test-3',
            'serviceCode': '*123#',
            'phoneNumber': phone,
            'text': '2'
        })
        assert '1,200.00' in response.data.decode()
        
        # Verify in database
        user = User.query.filter_by(phone=phone).first()
        assert user.total_contributions == 1200.0
        
        # Verify transactions recorded
        txs = Transaction.query.filter_by(user_id=user.id, type='contribution').all()
        assert len(txs) == 2


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
