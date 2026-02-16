from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_bcrypt import Bcrypt
from datetime import datetime, date, timedelta
import requests
import random

app = Flask(__name__)
app.config['SECRET_KEY'] = 'super_secret_water_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///water_app.db'

import os
basedir = os.path.abspath(os.path.dirname(__file__))

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'water_app.db')

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# PASTE YOUR MAKE.COM WEBHOOK URL HERE
MAKE_WEBHOOK_URL = "https://hook.us2.make.com/87pkp7cweitui6er0av3r195ng1q4ffn"

# --- DATABASE MODELS ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    account_number = db.Column(db.String(50), unique=True, nullable=False)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)
    # NEW: Saves the user's custom bottle size! Defaults to 250.
    default_amount = db.Column(db.Integer, default=250) 

class WaterLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    amount = db.Column(db.Integer, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.now)
    date_only = db.Column(db.Date, default=date.today)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- ROUTES ---
@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user_exists = User.query.filter_by(username=username).first()
        if user_exists:
            flash('Username already exists. Try logging in!')
            return redirect(url_for('register'))
            
        while True:
            new_acc_num = str(random.randint(100000, 999999))
            if not User.query.filter_by(account_number=new_acc_num).first():
                break 
                
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        new_user = User(account_number=new_acc_num, username=username, password=hashed_password)
        db.session.add(new_user)
        db.session.commit()
        
        flash('Account created! You can now login.')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username')).first()
        if user and bcrypt.check_password_hash(user.password, request.form.get('password')):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            flash('Login Failed. Check your username and password.')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# NEW: Route to handle the text box update
@app.route('/update_amount', methods=['POST'])
@login_required
def update_amount():
    new_amount = request.form.get('amount')
    if new_amount and new_amount.isdigit():
        current_user.default_amount = int(new_amount)
        db.session.commit()
        flash('Bottle size updated successfully!')
    return redirect(url_for('dashboard'))

@app.route('/dashboard')
@login_required
def dashboard():
    today = date.today()
    last_week = today - timedelta(days=7)

    today_logs = WaterLog.query.filter_by(user_id=current_user.id, date_only=today).all()
    today_total = sum(log.amount for log in today_logs)

    weekly_logs = WaterLog.query.filter(WaterLog.user_id == current_user.id, WaterLog.date_only >= last_week).all()
    weekly_total = sum(log.amount for log in weekly_logs)

    return render_template('dashboard.html', 
                           today_total=today_total, 
                           weekly_total=weekly_total, 
                           logs=today_logs)

# REVERTED: Back to the clean, simple URL
@app.route('/scan/<account_number>')
def nfc_scan(account_number):
    user = User.query.filter_by(account_number=account_number).first()
    
    if user:
        # PULLS FROM THE USER'S SETTINGS INSTEAD OF THE URL!
        amount_drunk = user.default_amount 
        
        new_log = WaterLog(user_id=user.id, amount=amount_drunk)
        db.session.add(new_log)
        db.session.commit()
        
        timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        webhook_data = {
            "account_number": user.account_number,
            "timestamp": timestamp_str,
            "amount": amount_drunk
        }
        
        try:
            requests.post(MAKE_WEBHOOK_URL, json=webhook_data)
        except Exception as e:
            print("Failed to send to webhook:", e)
            
    return redirect(url_for('dashboard'))

with app.app_context():
    db.create_all()

if __name__ == '__main__':

    app.run(debug=True, port=5000)
