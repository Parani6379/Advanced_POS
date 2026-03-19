import os
import uuid
import secrets
import string
import csv
from io import StringIO
from datetime import datetime, timedelta
from functools import wraps

from flask import render_template, redirect, url_for, flash, request, jsonify, make_response, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename

from app.models import (
    db, User, Product, Category, Order, Customer,
    Discount, Settings, StockMovement, NotificationLog, MovementType
)
from . import admin_bp


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Admin access required', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


def manager_or_admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ['admin', 'manager']:
            flash('Manager or Admin access required', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated


def allowed_file(filename):
    allowed = current_app.config.get('ALLOWED_EXTENSIONS', {'png', 'jpg', 'jpeg', 'gif', 'webp'})
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed


# --- DASHBOARD ---

@admin_bp.route('/')
@admin_bp.route('/dashboard')
@login_required
@admin_required
def dashboard():
    today = datetime.utcnow().date()
    today_revenue = db.session.query(db.func.sum(Order.total)).filter(
        db.func.date(Order.created_at) == today,
        Order.status == 'Completed'
    ).scalar() or 0

    today_orders = Order.query.filter(
        db.func.date(Order.created_at) == today,
        Order.status == 'Completed'
    ).count()

    total_products = Product.query.filter_by(is_active=True).count()
    low_stock_count = Product.query.filter(
        Product.stock_qty <= Product.reorder_level,
        Product.is_active == True
    ).count()

    total_customers = Customer.query.count()

    # Week revenue for sparkline
    week_revenue = []
    for i in range(6, -1, -1):
        day = datetime.utcnow().date() - timedelta(days=i)
        rev = db.session.query(db.func.sum(Order.total)).filter(
            db.func.date(Order.created_at) == day,
            Order.status == 'Completed'
        ).scalar() or 0
        week_revenue.append({'date': str(day), 'revenue': float(rev)})

    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(8).all()
    low_stock_items = Product.query.filter(
        Product.stock_qty <= Product.reorder_level,
        Product.is_active == True
    ).limit(6).all()

    return render_template('admin/dashboard.html',
                           revenue=today_revenue,
                           orders_count=today_orders,
                           products_count=total_products,
                           low_stock_count=low_stock_count,
                           total_customers=total_customers,
                           week_revenue=week_revenue,
                           recent_orders=recent_orders,
                           low_stock_items=low_stock_items)


# --- PRODUCTS ---

@admin_bp.route('/products')
@login_required
@admin_required
def products():
    cats = Category.query.all()
    all_products = Product.query.order_by(Product.name).all()
    return render_template('admin/products.html', products=all_products, categories=cats)


@admin_bp.route('/products/add', methods=['POST'])
@login_required
@admin_required
def add_product():
    name = request.form.get('name', '').strip()
    sku = request.form.get('sku', '').strip()

    # FIX: Input validation
    if not name or not sku:
        flash('Product name and SKU are required.', 'danger')
        return redirect(url_for('admin.products'))

    if Product.query.filter_by(sku=sku).first():
        flash(f'SKU "{sku}" already exists.', 'danger')
        return redirect(url_for('admin.products'))

    image_url = None
    if 'image' in request.files:
        file = request.files['image']
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(f"{uuid.uuid4().hex}_{file.filename}")
            file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], filename))
            image_url = f"/static/uploads/{filename}"

    try:
        product = Product(
            name=name,
            sku=sku,
            barcode=request.form.get('barcode', '').strip() or None,
            price=float(request.form.get('price', 0)),
            cost_price=float(request.form.get('cost_price', 0)),
            stock_qty=int(request.form.get('stock_qty', 0)),
            reorder_level=int(request.form.get('reorder_level', 5)),
            category_id=request.form.get('category_id') or None,
            image_url=image_url
        )
        db.session.add(product)
        db.session.commit()
        flash(f'Product "{product.name}" created successfully', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error creating product: {str(e)}', 'danger')

    return redirect(url_for('admin.products'))


@admin_bp.route('/products/<int:product_id>/edit', methods=['POST'])
@login_required
@admin_required
def edit_product(product_id):
    product = Product.query.get_or_404(product_id)

    name = request.form.get('name', '').strip()
    if not name:
        flash('Product name is required.', 'danger')
        return redirect(url_for('admin.products'))

    product.name = name
    product.sku = request.form.get('sku', '').strip()
    product.barcode = request.form.get('barcode', '').strip() or None
    product.price = float(request.form.get('price', 0))
    product.cost_price = float(request.form.get('cost_price', 0))
    product.stock_qty = int(request.form.get('stock_qty', 0))
    product.reorder_level = int(request.form.get('reorder_level', 5))
    product.category_id = request.form.get('category_id') or None
    product.update_timestamp()

    if 'image' in request.files:
        file = request.files['image']
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(f"{uuid.uuid4().hex}_{file.filename}")
            file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], filename))
            product.image_url = f"/static/uploads/{filename}"

    db.session.commit()
    flash(f'Product "{product.name}" updated successfully', 'success')
    return redirect(url_for('admin.products'))


@admin_bp.route('/products/<int:product_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    product.is_active = False
    product.update_timestamp()
    db.session.commit()
    return jsonify({'success': True, 'message': f'Product "{product.name}" deactivated'})


# --- CATEGORIES ---

@admin_bp.route('/categories')
@login_required
@admin_required
def categories():
    cats = Category.query.order_by(Category.sort_order).all()
    return render_template('admin/categories.html', categories=cats)


@admin_bp.route('/categories/add', methods=['POST'])
@login_required
@admin_required
def add_category():
    name = request.form.get('name', '').strip()
    if not name:
        flash('Category name is required.', 'danger')
        return redirect(url_for('admin.categories'))
    if Category.query.filter_by(name=name).first():
        flash(f'Category "{name}" already exists.', 'danger')
        return redirect(url_for('admin.categories'))
    cat = Category(
        name=name,
        icon=request.form.get('icon', '📦'),
        color=request.form.get('color', '#f5a623'),
        sort_order=int(request.form.get('sort_order', 0))
    )
    db.session.add(cat)
    db.session.commit()
    flash(f'Category "{cat.name}" created.', 'success')
    return redirect(url_for('admin.categories'))


@admin_bp.route('/categories/<int:cat_id>/edit', methods=['POST'])
@login_required
@admin_required
def edit_category(cat_id):
    cat = Category.query.get_or_404(cat_id)
    name = request.form.get('name', '').strip()
    if not name:
        flash('Category name is required.', 'danger')
        return redirect(url_for('admin.categories'))
    existing = Category.query.filter_by(name=name).first()
    if existing and existing.id != cat_id:
        flash(f'Category "{name}" already exists.', 'danger')
        return redirect(url_for('admin.categories'))
    cat.name       = name
    cat.icon       = request.form.get('icon', cat.icon)
    cat.color      = request.form.get('color', cat.color)
    cat.sort_order = int(request.form.get('sort_order', cat.sort_order))
    db.session.commit()
    flash(f'Category "{cat.name}" updated.', 'success')
    return redirect(url_for('admin.categories'))


@admin_bp.route('/categories/<int:cat_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_category(cat_id):
    cat = Category.query.get_or_404(cat_id)
    if cat.products.count() > 0:
        return jsonify({'success': False,
                        'message': f'Cannot delete — {cat.products.count()} products are assigned to this category.'})
    db.session.delete(cat)
    db.session.commit()
    return jsonify({'success': True, 'message': f'Category "{cat.name}" deleted.'})


# --- INVENTORY ---

@admin_bp.route('/inventory')
@login_required
@manager_or_admin_required
def inventory():
    all_products = Product.query.order_by(Product.name).all()
    movements = StockMovement.query.order_by(
        StockMovement.created_at.desc()
    ).limit(100).all()
    return render_template('admin/inventory.html', products=all_products, movements=movements)


# --- ORDERS ---

@admin_bp.route('/orders')
@login_required
@manager_or_admin_required
def orders():
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', '')
    query = Order.query.order_by(Order.created_at.desc())
    if status_filter:
        query = query.filter_by(status=status_filter)
    paginated = query.paginate(page=page, per_page=50, error_out=False)
    settings = Settings.get_settings()
    return render_template('admin/orders.html', orders=paginated, status_filter=status_filter, settings=settings)


@admin_bp.route('/orders/export')
@login_required
@admin_required
def export_orders():
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['Order#', 'Date', 'Customer', 'Cashier', 'Subtotal', 'Tax', 'Discount', 'Total', 'Payment', 'Status'])

    # FIX: yield_per for memory efficiency
    for order in Order.query.yield_per(100):
        cw.writerow([
            order.order_number,
            order.created_at.strftime('%Y-%m-%d %H:%M'),
            order.customer.name if order.customer else 'Guest',
            order.cashier.username if order.cashier else 'Unknown',
            f"{order.subtotal:.2f}",
            f"{order.tax_amount:.2f}",
            f"{order.discount_amount:.2f}",
            f"{order.total:.2f}",
            order.payment_method,
            order.status
        ])

    output = make_response(si.getvalue())
    output.headers["Content-Disposition"] = "attachment; filename=orders_export.csv"
    output.headers["Content-type"] = "text/csv"
    return output


# --- CUSTOMERS ---

@admin_bp.route('/customers')
@login_required
@manager_or_admin_required
def customers():
    all_customers = Customer.query.order_by(Customer.name).all()
    return render_template('admin/customers.html', customers=all_customers)


@admin_bp.route('/customers/add', methods=['POST'])
@login_required
@manager_or_admin_required
def add_customer():
    name  = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip().lower() or None
    phone = request.form.get('phone', '').strip() or None

    if not name:
        flash('Customer name is required.', 'danger')
        return redirect(url_for('admin.customers'))

    if email and Customer.query.filter_by(email=email).first():
        flash(f'A customer with email "{email}" already exists.', 'danger')
        return redirect(url_for('admin.customers'))

    if phone and Customer.query.filter_by(phone=phone).first():
        flash(f'A customer with phone "{phone}" already exists.', 'danger')
        return redirect(url_for('admin.customers'))

    customer = Customer(name=name, email=email, phone=phone,
                        loyalty_points=0, total_spent=0.0, tier='Bronze')
    db.session.add(customer)
    db.session.commit()
    flash(f'Customer "{name}" added successfully.', 'success')
    return redirect(url_for('admin.customers'))


@admin_bp.route('/customers/<int:customer_id>/edit', methods=['POST'])
@login_required
@manager_or_admin_required
def edit_customer(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    name  = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip().lower() or None
    phone = request.form.get('phone', '').strip() or None

    if not name:
        flash('Customer name is required.', 'danger')
        return redirect(url_for('admin.customers'))

    # Check email uniqueness (exclude self)
    if email:
        existing = Customer.query.filter_by(email=email).first()
        if existing and existing.id != customer_id:
            flash(f'Email "{email}" is already used by another customer.', 'danger')
            return redirect(url_for('admin.customers'))

    # Check phone uniqueness (exclude self)
    if phone:
        existing = Customer.query.filter_by(phone=phone).first()
        if existing and existing.id != customer_id:
            flash(f'Phone "{phone}" is already used by another customer.', 'danger')
            return redirect(url_for('admin.customers'))

    customer.name  = name
    customer.email = email
    customer.phone = phone
    db.session.commit()
    flash(f'Customer "{name}" updated successfully.', 'success')
    return redirect(url_for('admin.customers'))


@admin_bp.route('/customers/<int:customer_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_customer(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    # Don't hard-delete if they have orders — just clear personal data
    if customer.orders.count() > 0:
        return jsonify({'success': False,
                        'message': f'Cannot delete — customer has {customer.orders.count()} orders. Edit their details instead.'})
    db.session.delete(customer)
    db.session.commit()
    return jsonify({'success': True, 'message': f'Customer "{customer.name}" deleted.'})


# --- STAFF ---

@admin_bp.route('/staff')
@login_required
@admin_required
def staff():
    staff_list = User.query.filter(User.role != 'customer').order_by(User.username).all()
    return render_template('admin/staff.html', staff=staff_list)


@admin_bp.route('/staff/<int:staff_id>/edit', methods=['POST'])
@login_required
@admin_required
def edit_staff(staff_id):
    staff = User.query.get_or_404(staff_id)
    username = request.form.get('username', '').strip()
    email    = request.form.get('email', '').strip().lower()
    phone    = request.form.get('phone', '').strip() or None
    role     = request.form.get('role', staff.role)

    if not username or not email:
        flash('Username and email are required.', 'danger')
        return redirect(url_for('admin.staff'))

    # Check uniqueness excluding self
    existing_email = User.query.filter_by(email=email).first()
    if existing_email and existing_email.id != staff_id:
        flash(f'Email "{email}" is already in use.', 'danger')
        return redirect(url_for('admin.staff'))

    existing_user = User.query.filter_by(username=username).first()
    if existing_user and existing_user.id != staff_id:
        flash(f'Username "{username}" is already taken.', 'danger')
        return redirect(url_for('admin.staff'))

    # Prevent admin from changing their own role
    if staff_id == current_user.id and role != current_user.role:
        flash('You cannot change your own role.', 'danger')
        return redirect(url_for('admin.staff'))

    staff.username = username
    staff.email    = email
    staff.phone    = phone
    staff.role     = role
    staff.pos_pin  = request.form.get('pos_pin', '').strip() or staff.pos_pin

    new_password = request.form.get('new_password', '').strip()
    if new_password:
        if len(new_password) < 8:
            flash('Password must be at least 8 characters.', 'danger')
            return redirect(url_for('admin.staff'))
        staff.set_password(new_password)

    db.session.commit()
    flash(f'Staff "{staff.username}" updated.', 'success')
    return redirect(url_for('admin.staff'))


@admin_bp.route('/staff/add', methods=['POST'])
@login_required
@admin_required
def add_staff():
    username = request.form.get('username', '').strip()
    email = request.form.get('email', '').strip().lower()
    role = request.form.get('role', 'cashier')

    if not username or not email:
        flash('Username and email are required.', 'danger')
        return redirect(url_for('admin.staff'))

    if User.query.filter_by(email=email).first():
        flash(f'Email "{email}" is already registered.', 'danger')
        return redirect(url_for('admin.staff'))

    # FIX: Generate random temp password instead of hardcoded 'staff123'
    temp_password = ''.join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(12)
    )
    staff_member = User(
        username=username,
        email=email,
        role=role,
        pos_pin=request.form.get('pos_pin', '').strip() or None
    )
    staff_member.set_password(temp_password)
    db.session.add(staff_member)
    db.session.commit()
    flash(
        f'Staff "{username}" added. Temporary password: <strong>{temp_password}</strong> — Share this securely.',
        'success'
    )
    return redirect(url_for('admin.staff'))


# --- DISCOUNTS ---

@admin_bp.route('/discounts')
@login_required
@admin_required
def discounts():
    all_discounts = Discount.query.order_by(Discount.created_at.desc()).all()
    return render_template('admin/discounts.html', discounts=all_discounts)


@admin_bp.route('/discounts/add', methods=['POST'])
@login_required
@admin_required
def add_discount():
    code = request.form.get('code', '').strip().upper()
    if not code:
        flash('Discount code is required.', 'danger')
        return redirect(url_for('admin.discounts'))

    if Discount.query.filter_by(code=code).first():
        flash(f'Discount code "{code}" already exists.', 'danger')
        return redirect(url_for('admin.discounts'))

    expiry = request.form.get('expiry_date', '').strip()
    max_uses_raw = request.form.get('max_uses', '').strip()

    discount = Discount(
        code=code,
        name=request.form.get('name', '').strip(),
        discount_type=request.form.get('discount_type', 'Fixed'),
        value=float(request.form.get('value', 0)),
        min_order_amount=float(request.form.get('min_order_amount', 0)),
        max_uses=int(max_uses_raw) if max_uses_raw else None,
        expiry_date=datetime.strptime(expiry, '%Y-%m-%d') if expiry else None
    )
    db.session.add(discount)
    db.session.commit()
    flash(f'Discount "{code}" created.', 'success')
    return redirect(url_for('admin.discounts'))


# --- REPORTS ---

@admin_bp.route('/reports')
@login_required
@manager_or_admin_required
def reports():
    return render_template('admin/reports.html')


# --- NOTIFICATIONS ---

@admin_bp.route('/notifications')
@login_required
@admin_required
def notifications():
    page = request.args.get('page', 1, type=int)
    logs = NotificationLog.query.order_by(
        NotificationLog.created_at.desc()
    ).paginate(page=page, per_page=50, error_out=False)
    return render_template('admin/notification_logs.html', logs=logs)


# --- SETTINGS ---

@admin_bp.route('/settings', methods=['GET', 'POST'])
@login_required
@admin_required
def settings():
    s = Settings.get_settings()
    if request.method == 'POST':
        # Business info
        s.business_name = request.form.get('business_name', '').strip() or s.business_name
        s.tagline = request.form.get('tagline', '').strip()
        s.phone = request.form.get('phone', '').strip()
        s.email = request.form.get('email', '').strip()
        s.address = request.form.get('address', '').strip()

        # POS & financial
        try:
            s.tax_rate = float(request.form.get('tax_rate', 8)) / 100
        except ValueError:
            pass
        s.currency_symbol = request.form.get('currency_symbol', '$').strip()
        s.currency_code = request.form.get('currency_code', 'USD').strip()
        s.theme_color = request.form.get('theme_color', '#f5a623').strip()
        s.enable_email_receipts = 'enable_email' in request.form
        s.enable_sms_receipts = 'enable_sms' in request.form
        s.show_loyalty_points = 'show_loyalty' in request.form

        # Receipt content
        s.receipt_header = request.form.get('receipt_header', '').strip()
        s.receipt_footer = request.form.get('receipt_footer', '').strip()

        # SMTP email settings
        s.mail_server = request.form.get('mail_server', '').strip()
        try:
            s.mail_port = int(request.form.get('mail_port', 587))
        except ValueError:
            s.mail_port = 587
        s.mail_username = request.form.get('mail_username', '').strip()
        s.mail_use_tls = 'mail_use_tls' in request.form
        s.mail_default_sender = request.form.get('mail_default_sender', '').strip()
        # Only update password if a new one was provided
        new_mail_password = request.form.get('mail_password', '').strip()
        if new_mail_password:
            s.mail_password = new_mail_password

        # Twilio SMS settings
        s.twilio_account_sid = request.form.get('twilio_sid', '').strip()
        s.twilio_from_number = request.form.get('twilio_from', '').strip()
        # Only update token if a new one was provided
        new_twilio_token = request.form.get('twilio_token', '').strip()
        if new_twilio_token:
            s.twilio_auth_token = new_twilio_token

        db.session.commit()
        flash('Settings saved successfully', 'success')
        return redirect(url_for('admin.settings'))

    return render_template('admin/settings.html', settings=s)
