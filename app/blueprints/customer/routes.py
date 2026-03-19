from flask import render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from app.models import db, Customer, Order
from . import customer_bp


def get_customer_for_user():
    """Get the Customer record linked to the current user — by user_id first, email fallback."""
    customer = Customer.query.filter_by(user_id=current_user.id).first()
    if not customer and current_user.email:
        customer = Customer.query.filter_by(email=current_user.email).first()
        if customer and not customer.user_id:
            # FIX: Link customer to user for future lookups
            customer.user_id = current_user.id
            db.session.commit()
    return customer


@customer_bp.route('/')
@customer_bp.route('/dashboard')
@login_required
def dashboard():
    if current_user.role != 'customer':
        return redirect(url_for('auth.login'))

    customer = get_customer_for_user()
    recent_orders = []
    if customer:
        recent_orders = Order.query.filter_by(
            customer_id=customer.id
        ).order_by(Order.created_at.desc()).limit(5).all()

    from app.models import Settings
    settings = Settings.get_settings()
    return render_template('customer/dashboard.html', customer=customer, recent_orders=recent_orders, settings=settings)


@customer_bp.route('/orders')
@login_required
def orders():
    if current_user.role != 'customer':
        return redirect(url_for('auth.login'))

    customer = get_customer_for_user()
    all_orders = []
    if customer:
        all_orders = Order.query.filter_by(
            customer_id=customer.id
        ).order_by(Order.created_at.desc()).all()

    from app.models import Settings
    settings = Settings.get_settings()
    return render_template('customer/orders.html', orders=all_orders, customer=customer, settings=settings)


@customer_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if current_user.role != 'customer':
        return redirect(url_for('auth.login'))

    customer = get_customer_for_user()
    if request.method == 'POST':
        new_password = request.form.get('new_password', '').strip()
        confirm = request.form.get('confirm_password', '').strip()
        if new_password:
            if new_password != confirm:
                flash('Passwords do not match.', 'danger')
                return render_template('customer/profile.html', customer=customer)
            if len(new_password) < 8:
                flash('Password must be at least 8 characters.', 'danger')
                return render_template('customer/profile.html', customer=customer)
            current_user.set_password(new_password)
            db.session.commit()
            flash('Password updated successfully.', 'success')
        else:
            flash('Profile updated.', 'success')
        return redirect(url_for('customer.profile'))

    return render_template('customer/profile.html', customer=customer)
