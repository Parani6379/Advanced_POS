from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from app.models import User, db
from app.services.notification import send_otp_email
from app.extensions import limiter
from . import auth_bp
import random
from datetime import datetime, timedelta


def redirect_role_based():
    if current_user.role == 'admin':
        return redirect(url_for('admin.dashboard'))
    elif current_user.role == 'customer':
        return redirect(url_for('customer.dashboard'))
    else:
        return redirect(url_for('pos.terminal'))


@auth_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("20 per minute")  # FIX: Rate limit login
def login():
    if current_user.is_authenticated:
        return redirect_role_based()

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash('Invalid email or password', 'error')
            return render_template('auth/login.html')

        if not user.is_active:
            flash('Your account has been disabled. Contact an administrator.', 'error')
            return render_template('auth/login.html')

        login_user(user, remember=remember)
        user.last_login = datetime.utcnow()
        db.session.commit()
        return redirect_role_based()

    return render_template('auth/login.html')


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('customer.dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip().lower()
        phone    = request.form.get('phone', '').strip() or None
        password = request.form.get('password', '')
        confirm  = request.form.get('confirm_password', '')

        # Validation
        if not username or not email or not password:
            flash('Username, email and password are required.', 'error')
            return render_template('auth/register.html')
        if len(password) < 8:
            flash('Password must be at least 8 characters.', 'error')
            return render_template('auth/register.html')
        if password != confirm:
            flash('Passwords do not match.', 'error')
            return render_template('auth/register.html')
        if User.query.filter_by(email=email).first():
            flash('An account with that email already exists.', 'error')
            return render_template('auth/register.html')
        if User.query.filter_by(username=username).first():
            flash('That username is already taken.', 'error')
            return render_template('auth/register.html')

        # Create user with customer role
        user = User(username=username, email=email, role='customer', is_active=True)
        user.set_password(password)
        db.session.add(user)
        db.session.flush()

        # Create linked customer profile
        from app.models import Customer
        existing_customer = Customer.query.filter_by(email=email).first()
        if existing_customer:
            existing_customer.user_id = user.id
        else:
            customer = Customer(
                name=username, email=email, phone=phone,
                user_id=user.id, loyalty_points=0, total_spent=0.0, tier='Bronze'
            )
            db.session.add(customer)

        db.session.commit()
        login_user(user)
        flash(f'Welcome, {username}! Your account has been created.', 'success')
        return redirect(url_for('customer.dashboard'))

    return render_template('auth/register.html')


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/reset-request', methods=['GET', 'POST'])
@limiter.limit("5 per hour")  # FIX: Rate limit OTP requests
def reset_request():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        user = User.query.filter_by(email=email).first()
        if user:
            otp = str(random.randint(100000, 999999))
            user.otp_code = otp
            user.otp_expiry = datetime.utcnow() + timedelta(minutes=10)
            user.otp_attempts = 0
            db.session.commit()
            send_otp_email(user, otp)
        # Always show same message — don't reveal if email exists
        flash('If that email is registered, an OTP has been sent. Check your inbox.', 'success')
        return redirect(url_for('auth.reset_verify', email=email))

    return render_template('auth/reset_request.html')


@auth_bp.route('/reset-verify', methods=['GET', 'POST'])
@limiter.limit("10 per hour")
def reset_verify():
    email = request.args.get('email', '')
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        otp = request.form.get('otp', '').strip()
        new_password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if new_password != confirm_password:
            flash('Passwords do not match', 'error')
            return render_template('auth/reset_verify.html', email=email)

        if len(new_password) < 8:
            flash('Password must be at least 8 characters', 'error')
            return render_template('auth/reset_verify.html', email=email)

        user = User.query.filter_by(email=email).first()

        # FIX: OTP lockout after 5 attempts
        if user and user.otp_attempts >= 5:
            flash('Too many failed attempts. Please request a new OTP.', 'error')
            user.clear_otp()
            db.session.commit()
            return redirect(url_for('auth.reset_request'))

        if user and user.otp_expiry and user.otp_expiry > datetime.utcnow():
            if user.otp_code == otp:
                user.set_password(new_password)
                user.clear_otp()
                db.session.commit()
                flash('Password reset successful! Please log in.', 'success')
                return redirect(url_for('auth.login'))
            else:
                user.otp_attempts = (user.otp_attempts or 0) + 1
                remaining = 5 - user.otp_attempts
                db.session.commit()
                flash(f'Invalid OTP. {remaining} attempt(s) remaining.', 'error')
        else:
            flash('OTP is invalid or has expired. Please request a new one.', 'error')

    return render_template('auth/reset_verify.html', email=email)
