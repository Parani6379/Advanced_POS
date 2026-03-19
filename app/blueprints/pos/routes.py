from flask import render_template, redirect, url_for, flash, send_file
from flask_login import login_required, current_user
from functools import wraps
from app.models import Product, Category, Settings, Order
from app.services.receipt import generate_receipt_pdf
from . import pos_bp


def cashier_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ['admin', 'manager', 'cashier']:
            flash('Access denied', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


@pos_bp.route('/')
@pos_bp.route('/terminal')
@login_required
@cashier_required
def terminal():
    categories = Category.query.order_by(Category.sort_order).all()
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    settings = Settings.get_settings()
    return render_template('pos/terminal.html',
                           categories=categories,
                           products=products,
                           settings=settings)


@pos_bp.route('/orders/<int:order_id>/print')
@login_required
@cashier_required
def print_receipt(order_id):
    order = Order.query.get_or_404(order_id)
    settings = Settings.get_settings()
    return render_template('pos/receipt_print.html', order=order, settings=settings)


@pos_bp.route('/orders/<int:order_id>/pdf')
@login_required
@cashier_required
def download_pdf(order_id):
    order = Order.query.get_or_404(order_id)
    buffer = generate_receipt_pdf(order_id)
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"receipt_{order.order_number}.pdf",
        mimetype='application/pdf'
    )
