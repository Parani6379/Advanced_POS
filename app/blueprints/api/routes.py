from flask import jsonify, request, current_app
from flask_login import login_required, current_user
from functools import wraps
from sqlalchemy import func
from app.models import (
    db, Product, Category, Customer, Order, OrderItem,
    Discount, StockMovement, User, Settings, MovementType
)
from app.services.notification import send_receipt_email, send_receipt_sms, send_low_stock_alert
from app.services.reports import get_sales_summary, get_inventory_status
from . import api_bp
import datetime


# --- ROLE DECORATORS ---

def admin_or_manager_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ['admin', 'manager']:
            return jsonify({'success': False, 'message': 'Insufficient permissions'}), 403
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            return jsonify({'success': False, 'message': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated


# --- PRODUCT ENDPOINTS ---

@api_bp.route('/products/search')
@login_required
def search_products():
    q = request.args.get('q', '')
    cat_id = request.args.get('category_id')

    query = Product.query.filter_by(is_active=True)
    if q:
        query = query.filter(
            Product.name.ilike(f'%{q}%') |
            Product.sku.ilike(f'%{q}%') |
            Product.barcode.ilike(f'%{q}%')
        )
    if cat_id:
        query = query.filter_by(category_id=cat_id)

    products = query.order_by(Product.name).all()
    return jsonify({
        'success': True,
        'data': [{
            'id': p.id, 'name': p.name, 'price': p.price, 'sku': p.sku,
            'image_url': p.image_url, 'stock_qty': p.stock_qty, 'barcode': p.barcode
        } for p in products]
    })


@api_bp.route('/products/<int:product_id>/full')
@login_required
def get_product_full(product_id):
    product = Product.query.get_or_404(product_id)
    return jsonify({
        'success': True,
        'data': {
            'id': product.id, 'name': product.name, 'sku': product.sku,
            'barcode': product.barcode, 'price': product.price,
            'cost_price': product.cost_price, 'stock_qty': product.stock_qty,
            'reorder_level': product.reorder_level, 'category_id': product.category_id,
            'is_active': product.is_active, 'image_url': product.image_url
        }
    })


# --- ORDER ENDPOINTS ---

@api_bp.route('/orders', methods=['POST'])
@login_required
def create_order():
    data = request.get_json()
    if not data or 'items' not in data or not data['items']:
        return jsonify({'success': False, 'message': 'Missing or empty order items'}), 400

    try:
        settings = Settings.get_settings()

        # FIX: Validate stock availability BEFORE processing
        for item in data['items']:
            product = Product.query.get(item.get('product_id'))
            if not product:
                return jsonify({'success': False, 'message': f"Product ID {item.get('product_id')} not found"}), 400
            if product.stock_qty < item['quantity']:
                return jsonify({
                    'success': False,
                    'message': f"Insufficient stock for '{product.name}'. Available: {product.stock_qty}, Requested: {item['quantity']}"
                }), 400

        # FIX: Recalculate totals server-side — never trust frontend
        calculated_subtotal = 0.0
        order_items_data = []

        for item in data['items']:
            product = Product.query.get(item['product_id'])
            line_total = round(product.price * item['quantity'], 2)
            calculated_subtotal += line_total
            order_items_data.append({
                'product': product,
                'quantity': item['quantity'],
                'unit_price': product.price,
                'subtotal': line_total
            })

        calculated_subtotal = round(calculated_subtotal, 2)
        calculated_tax = round(calculated_subtotal * settings.tax_rate, 2)
        calculated_discount = 0.0
        applied_discount = None
        discount_code = data.get('discount_code', '').strip().upper()

        # FIX: Validate discount and enforce min_order_amount
        if discount_code:
            discount = Discount.query.filter_by(code=discount_code, is_active=True).first()
            if discount:
                if discount.expiry_date and discount.expiry_date < datetime.datetime.utcnow():
                    return jsonify({'success': False, 'message': 'Discount code has expired'}), 400
                if discount.max_uses and discount.current_uses >= discount.max_uses:
                    return jsonify({'success': False, 'message': 'Discount usage limit reached'}), 400
                if calculated_subtotal < discount.min_order_amount:
                    return jsonify({
                        'success': False,
                        'message': f'Minimum order amount for this discount is {settings.currency_symbol}{discount.min_order_amount:.2f}'
                    }), 400
                if discount.discount_type == 'Percentage':
                    calculated_discount = round(calculated_subtotal * (discount.value / 100), 2)
                else:
                    calculated_discount = min(discount.value, calculated_subtotal)
                applied_discount = discount

        calculated_total = round(calculated_subtotal + calculated_tax - calculated_discount, 2)
        amount_paid = float(data.get('amount_paid', calculated_total))
        change_given = max(0.0, round(amount_paid - calculated_total, 2))

        # Create order
        order = Order(
            order_number=Order.generate_number(),
            customer_id=data.get('customer_id'),
            cashier_id=current_user.id,
            subtotal=calculated_subtotal,
            tax_amount=calculated_tax,
            discount_amount=calculated_discount,
            discount_code=discount_code if applied_discount else None,
            total=calculated_total,
            payment_method=data.get('payment_method', 'Cash'),
            amount_paid=amount_paid,
            change_given=change_given,
            status='Completed'
        )
        db.session.add(order)

        # Create order items + deduct stock
        for item_data in order_items_data:
            product = item_data['product']
            order_item = OrderItem(
                order=order,
                product_id=product.id,
                product_name=product.name,
                quantity=item_data['quantity'],
                unit_price=item_data['unit_price'],
                subtotal=item_data['subtotal']
            )
            db.session.add(order_item)

            product.stock_qty -= item_data['quantity']
            product.update_timestamp()

            movement = StockMovement(
                product_id=product.id,
                movement_type=MovementType.SALE.value,
                quantity=-item_data['quantity'],
                reason=f"Sale {order.order_number}",
                created_by=current_user.id
            )
            db.session.add(movement)

            if product.stock_qty <= product.reorder_level:
                send_low_stock_alert(product)

        # FIX: Increment discount current_uses
        if applied_discount:
            applied_discount.current_uses += 1

        # Loyalty calculation
        if data.get('customer_id'):
            customer = Customer.query.get(data['customer_id'])
            if customer:
                points = int(calculated_total)
                customer.loyalty_points += points
                customer.total_spent += calculated_total
                customer.recalculate_tier()

        db.session.commit()
        return jsonify({
            'success': True,
            'data': {
                'id': order.id,
                'order_number': order.order_number,
                'total': order.total,
                'change_given': order.change_given
            }
        })

    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Order creation failed: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500


@api_bp.route('/orders/<int:order_id>')
@login_required
def get_order_detail(order_id):
    order = Order.query.get_or_404(order_id)
    return jsonify({
        'success': True,
        'data': {
            'id': order.id,
            'order_number': order.order_number,
            'created_at': order.created_at.strftime('%Y-%m-%d %H:%M'),
            'status': order.status,
            'payment_method': order.payment_method,
            'subtotal': order.subtotal,
            'tax_amount': order.tax_amount,
            'discount_amount': order.discount_amount,
            'discount_code': order.discount_code,
            'total': order.total,
            'amount_paid': order.amount_paid,
            'change_given': order.change_given,
            'customer': {
                'name': order.customer.name,
                'email': order.customer.email,
                'phone': order.customer.phone
            } if order.customer else None,
            'cashier': order.cashier.username if order.cashier else 'Unknown',
            'items': [{
                'product_name': i.product_name,
                'quantity': i.quantity,
                'unit_price': i.unit_price,
                'subtotal': i.subtotal
            } for i in order.items]
        }
    })


@api_bp.route('/orders/<int:order_id>/void', methods=['POST'])
@login_required
@admin_or_manager_required
def void_order(order_id):
    order = Order.query.get_or_404(order_id)
    if order.status == 'Voided':
        return jsonify({'success': False, 'message': 'Order is already voided'}), 400
    if order.status == 'Refunded':
        return jsonify({'success': False, 'message': 'Cannot void a refunded order'}), 400

    # Restore stock
    for item in order.items:
        product = Product.query.get(item.product_id)
        if product:
            product.stock_qty += item.quantity
            product.update_timestamp()
            db.session.add(StockMovement(
                product_id=product.id,
                movement_type=MovementType.VOID_RESTORE.value,
                quantity=item.quantity,
                reason=f"Voided {order.order_number}",
                created_by=current_user.id
            ))

    # FIX: Reverse loyalty points on void
    if order.customer_id:
        customer = Customer.query.get(order.customer_id)
        if customer:
            customer.loyalty_points = max(0, customer.loyalty_points - int(order.total))
            customer.total_spent = max(0.0, customer.total_spent - order.total)
            customer.recalculate_tier()

    order.status = 'Voided'
    db.session.commit()
    return jsonify({'success': True, 'message': 'Order voided and stock restored'})


@api_bp.route('/orders/<int:order_id>/refund', methods=['POST'])
@login_required
@admin_or_manager_required
def refund_order(order_id):
    order = Order.query.get_or_404(order_id)
    if order.status in ['Refunded', 'Voided']:
        return jsonify({'success': False, 'message': f'Order is already {order.status}'}), 400

    # FIX: Restore stock on refund
    for item in order.items:
        product = Product.query.get(item.product_id)
        if product:
            product.stock_qty += item.quantity
            product.update_timestamp()
            db.session.add(StockMovement(
                product_id=product.id,
                movement_type=MovementType.REFUND_RESTORE.value,
                quantity=item.quantity,
                reason=f"Refund {order.order_number}",
                created_by=current_user.id
            ))

    # FIX: Reverse loyalty on refund
    if order.customer_id:
        customer = Customer.query.get(order.customer_id)
        if customer:
            customer.loyalty_points = max(0, customer.loyalty_points - int(order.total))
            customer.total_spent = max(0.0, customer.total_spent - order.total)
            customer.recalculate_tier()

    order.status = 'Refunded'
    db.session.commit()
    return jsonify({'success': True, 'message': 'Order refunded, stock restored, loyalty reversed'})


@api_bp.route('/orders/<int:order_id>/receipt', methods=['POST'])
@login_required
def send_receipt(order_id):
    data = request.get_json()
    channel = data.get('channel', '').lower()
    recipient = data.get('recipient', '').strip()

    if not recipient:
        return jsonify({'success': False, 'message': 'Recipient is required'}), 400

    if channel == 'email':
        success = send_receipt_email(order_id, recipient)
    elif channel == 'sms':
        success = send_receipt_sms(order_id, recipient)
    else:
        return jsonify({'success': False, 'message': f'Invalid channel "{channel}". Use email or sms.'}), 400

    return jsonify({'success': success, 'message': 'Receipt sent' if success else 'Failed to send receipt'})


# --- CUSTOMER ENDPOINTS ---

@api_bp.route('/customers', methods=['POST'])
@login_required
def create_customer():
    data = request.get_json()
    if not data or not data.get('name', '').strip():
        return jsonify({'success': False, 'message': 'Customer name is required'}), 400

    name  = data['name'].strip()
    email = data.get('email', '').strip().lower() or None
    phone = data.get('phone', '').strip() or None

    if email and Customer.query.filter_by(email=email).first():
        return jsonify({'success': False, 'message': f'Email already registered to another customer'}), 400
    if phone and Customer.query.filter_by(phone=phone).first():
        return jsonify({'success': False, 'message': f'Phone already registered to another customer'}), 400

    customer = Customer(name=name, email=email, phone=phone,
                        loyalty_points=0, total_spent=0.0, tier='Bronze')
    db.session.add(customer)
    db.session.commit()
    return jsonify({
        'success': True,
        'data': {'id': customer.id, 'name': customer.name, 'phone': customer.phone,
                 'points': customer.loyalty_points, 'tier': customer.tier}
    })


@api_bp.route('/customers/search')
@login_required
def search_customers():
    q = request.args.get('q', '')
    customers = Customer.query.filter(
        Customer.name.ilike(f'%{q}%') | Customer.phone.ilike(f'%{q}%')
    ).limit(10).all()
    return jsonify({
        'success': True,
        'data': [{'id': c.id, 'name': c.name, 'phone': c.phone, 'points': c.loyalty_points, 'tier': c.tier} for c in customers]
    })


@api_bp.route('/customers/<int:customer_id>')
@login_required
def get_customer_detail(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    return jsonify({
        'success': True,
        'data': {
            'id': customer.id, 'name': customer.name, 'email': customer.email,
            'phone': customer.phone, 'loyalty_points': customer.loyalty_points,
            'total_spent': customer.total_spent, 'tier': customer.tier,
            'created_at': customer.created_at.strftime('%Y-%m-%d'),
            'orders': [{
                'id': o.id, 'order_number': o.order_number,
                'total': o.total, 'status': o.status,
                'created_at': o.created_at.strftime('%Y-%m-%d')
            } for o in customer.orders.order_by(Order.created_at.desc()).limit(10).all()]
        }
    })


@api_bp.route('/customers/<int:customer_id>/loyalty', methods=['POST'])
@login_required
@admin_or_manager_required  # FIX: Role check added
def adjust_loyalty(customer_id):
    data = request.get_json()
    customer = Customer.query.get_or_404(customer_id)
    delta = int(data.get('delta', 0))
    customer.loyalty_points = max(0, customer.loyalty_points + delta)
    db.session.commit()
    return jsonify({'success': True, 'points': customer.loyalty_points})


@api_bp.route('/customers/<int:customer_id>', methods=['DELETE'])
@login_required
@admin_or_manager_required
def delete_customer_api(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    if customer.orders.count() > 0:
        return jsonify({'success': False,
                        'message': f'Cannot delete — customer has {customer.orders.count()} orders. Edit their details instead.'})
    db.session.delete(customer)
    db.session.commit()
    return jsonify({'success': True, 'message': f'Customer "{customer.name}" deleted.'})


# --- DISCOUNT ENDPOINTS ---

@api_bp.route('/discounts/validate', methods=['POST'])
@login_required
def validate_discount():
    data = request.get_json()
    code = data.get('code', '').strip().upper()
    subtotal = float(data.get('subtotal', 0))

    discount = Discount.query.filter_by(code=code, is_active=True).first()
    if not discount:
        return jsonify({'success': False, 'message': 'Invalid discount code'})
    if discount.expiry_date and discount.expiry_date < datetime.datetime.utcnow():
        return jsonify({'success': False, 'message': 'Discount code has expired'})
    if discount.max_uses and discount.current_uses >= discount.max_uses:
        return jsonify({'success': False, 'message': 'Usage limit reached'})
    if subtotal < discount.min_order_amount:
        settings = Settings.get_settings()
        return jsonify({
            'success': False,
            'message': f'Minimum order {settings.currency_symbol}{discount.min_order_amount:.2f} required'
        })

    return jsonify({
        'success': True,
        'data': {
            'type': discount.discount_type,
            'value': discount.value,
            'min_order': discount.min_order_amount,
            'name': discount.name
        }
    })


@api_bp.route('/discounts/<int:discount_id>')
@login_required
def get_discount_detail(discount_id):
    discount = Discount.query.get_or_404(discount_id)
    return jsonify({
        'success': True,
        'data': {
            'id': discount.id, 'code': discount.code, 'name': discount.name,
            'discount_type': discount.discount_type, 'value': discount.value,
            'min_order_amount': discount.min_order_amount, 'is_active': discount.is_active,
            'current_uses': discount.current_uses, 'max_uses': discount.max_uses,
            'expiry_date': discount.expiry_date.strftime('%Y-%m-%d') if discount.expiry_date else None
        }
    })


@api_bp.route('/discounts/<int:discount_id>/toggle', methods=['POST'])
@login_required
@admin_or_manager_required  # FIX: Role check added
def toggle_discount_active(discount_id):
    discount = Discount.query.get_or_404(discount_id)
    discount.is_active = not discount.is_active
    db.session.commit()
    return jsonify({'success': True, 'is_active': discount.is_active})


# --- STAFF ENDPOINTS ---

@api_bp.route('/staff/<int:staff_id>')
@login_required
@admin_or_manager_required
def get_staff_detail(staff_id):
    staff = User.query.get_or_404(staff_id)
    return jsonify({
        'success': True,
        'data': {
            'id': staff.id, 'username': staff.username, 'email': staff.email,
            'phone': staff.phone, 'role': staff.role, 'is_active': staff.is_active,
            'last_login': staff.last_login.strftime('%Y-%m-%d %H:%M') if staff.last_login else None
        }
    })


@api_bp.route('/staff/<int:staff_id>/toggle', methods=['POST'])
@login_required
@admin_required  # FIX: Only admin can disable staff
def toggle_staff_active(staff_id):
    staff = User.query.get_or_404(staff_id)
    if staff.id == current_user.id:
        return jsonify({'success': False, 'message': 'Cannot deactivate yourself'}), 400
    staff.is_active = not staff.is_active
    db.session.commit()
    return jsonify({'success': True, 'is_active': staff.is_active})


# --- REPORT ENDPOINTS ---

@api_bp.route('/reports/sales')
@login_required
def get_sales_report():
    days = int(request.args.get('days', 7))
    # FIX: Use the reports service + fixed date range
    data = get_sales_summary(days=days)
    labels = [str(d['date']) for d in data['daily_sales']]
    values = [d['revenue'] for d in data['daily_sales']]
    return jsonify({'success': True, 'labels': labels, 'values': values})


@api_bp.route('/reports/inventory')
@login_required
def get_inventory_report():
    # FIX: SQL aggregation instead of Python loops
    results = db.session.query(
        Category.name,
        func.coalesce(func.sum(Product.stock_qty), 0).label('total_stock')
    ).outerjoin(Product, Product.category_id == Category.id)\
     .group_by(Category.id, Category.name).all()

    return jsonify({
        'success': True,
        'labels': [r.name for r in results],
        'values': [int(r.total_stock) for r in results]
    })


@api_bp.route('/reports/top-products')
@login_required
def get_top_products():
    days = int(request.args.get('days', 7))
    data = get_sales_summary(days=days)
    return jsonify({'success': True, 'data': data['top_products']})


@api_bp.route('/reports/summary')
@login_required
def get_reports_summary():
    from app.services.reports import get_revenue_summary, get_inventory_status
    revenue = get_revenue_summary()
    inventory = get_inventory_status()
    return jsonify({'success': True, 'revenue': revenue, 'inventory': inventory})


# --- STOCK ENDPOINTS ---

@api_bp.route('/stock/adjust', methods=['POST'])
@login_required
@admin_or_manager_required
def adjust_stock():
    data = request.get_json()
    product_id = data.get('product_id')
    if not product_id:
        return jsonify({'success': False, 'message': 'product_id is required'}), 400

    product = Product.query.get_or_404(product_id)
    delta = int(data.get('quantity', 0))

    if delta == 0:
        return jsonify({'success': False, 'message': 'Quantity delta cannot be zero'}), 400

    product.stock_qty += delta
    product.update_timestamp()

    movement_type = MovementType.ADDITION.value if delta > 0 else MovementType.DEDUCTION.value
    movement = StockMovement(
        product_id=product.id,
        movement_type=movement_type,
        quantity=delta,
        reason=data.get('reason', 'Manual Adjustment'),
        created_by=current_user.id
    )
    db.session.add(movement)
    db.session.commit()
    return jsonify({'success': True, 'stock_qty': product.stock_qty})


# --- SETTINGS ENDPOINTS ---

@api_bp.route('/settings/update', methods=['POST'])
@login_required
@admin_required
def update_settings_api():
    data = request.get_json()
    settings = Settings.get_settings()

    field_map = {
        'business_name': 'business_name',
        'tax_rate': 'tax_rate',
        'currency_symbol': 'currency_symbol',
        'theme_color': 'theme_color',
        'mail_server': 'mail_server',
        'mail_port': 'mail_port',
        'mail_username': 'mail_username',
        'mail_password': 'mail_password',
        'mail_use_tls': 'mail_use_tls',
        'mail_default_sender': 'mail_default_sender',
        'enable_email': 'enable_email_receipts',
        'twilio_sid': 'twilio_account_sid',
        'twilio_token': 'twilio_auth_token',
        'twilio_from': 'twilio_from_number',
        'enable_sms': 'enable_sms_receipts',
    }

    for key, attr in field_map.items():
        if key in data:
            val = data[key]
            if key == 'tax_rate': val = float(val)
            if key == 'mail_port': val = int(val)
            setattr(settings, attr, val)

    db.session.commit()
    return jsonify({'success': True, 'message': 'Settings updated successfully'})


@api_bp.route('/settings/test-email', methods=['POST'])
@login_required
@admin_required
def test_email_settings():
    settings = Settings.get_settings()

    # Get recipient from request body
    data = request.get_json(silent=True) or {}
    recipient = (data.get('to_email') or '').strip() or current_user.email

    if not recipient or '@' not in recipient:
        return jsonify({
            'success': False,
            'message': 'Enter a valid recipient email address in the test field.'
        })

    # Validate SMTP config exists
    mail_server   = settings.mail_server   or current_app.config.get('MAIL_SERVER')
    mail_username = settings.mail_username or current_app.config.get('MAIL_USERNAME')
    mail_password = settings.mail_password or current_app.config.get('MAIL_PASSWORD')

    if not mail_server or not mail_username or not mail_password:
        return jsonify({
            'success': False,
            'message': 'SMTP not fully configured. Fill in Server, Username and Password then save settings first.'
        })

    # Apply DB settings to app config for this request
    current_app.config['MAIL_SERVER']         = mail_server
    current_app.config['MAIL_PORT']           = settings.mail_port or 587
    current_app.config['MAIL_USERNAME']       = mail_username
    current_app.config['MAIL_PASSWORD']       = mail_password
    current_app.config['MAIL_USE_TLS']        = settings.mail_use_tls if settings.mail_server else current_app.config.get('MAIL_USE_TLS', True)
    current_app.config['MAIL_DEFAULT_SENDER'] = settings.mail_default_sender or mail_username

    try:
        from app.extensions import mail
        from flask_mail import Message
        msg = Message(
            subject=f'✅ Test Email — {settings.business_name} POS',
            recipients=[recipient],
            html=f'''
            <div style="font-family:Arial,sans-serif;max-width:480px;margin:0 auto;padding:24px;background:#fff;">
              <div style="background:#0d0d14;padding:20px 24px;border-radius:10px 10px 0 0;text-align:center;">
                <div style="font-size:22px;font-weight:800;color:#f5a623;letter-spacing:1px;">{settings.business_name}</div>
              </div>
              <div style="border:1px solid #eee;border-top:none;border-radius:0 0 10px 10px;padding:24px;">
                <h2 style="color:#1a1a2e;margin:0 0 12px;">📧 Test Email Successful!</h2>
                <p style="color:#555;font-size:14px;line-height:1.6;">
                  Your SMTP settings are configured correctly. Email receipts, OTP resets, and low-stock alerts will work.
                </p>
                <hr style="border:none;border-top:1px solid #eee;margin:16px 0;"/>
                <table style="font-size:12px;color:#888;width:100%;">
                  <tr><td>SMTP Server</td><td><strong>{mail_server}:{settings.mail_port or 587}</strong></td></tr>
                  <tr><td>Username</td><td><strong>{mail_username}</strong></td></tr>
                  <tr><td>TLS</td><td><strong>{"Enabled" if settings.mail_use_tls else "Disabled"}</strong></td></tr>
                  <tr><td>Sent to</td><td><strong>{recipient}</strong></td></tr>
                </table>
              </div>
            </div>
            '''
        )
        mail.send(msg)
        return jsonify({
            'success': True,
            'message': f'✅ Test email sent to {recipient} — check your inbox!'
        })
    except Exception as e:
        current_app.logger.error(f'Test email failed: {e}')
        error_msg = str(e)
        if '535' in error_msg or 'authenticate' in error_msg.lower() or 'credentials' in error_msg.lower():
            error_msg = 'Authentication failed — check your username and app password. For Gmail use an App Password, not your login password.'
        elif 'Connection refused' in error_msg or 'timed out' in error_msg.lower():
            error_msg = f'Could not connect to {mail_server}. Check the server address and port.'
        elif 'SSL' in error_msg or 'TLS' in error_msg:
            error_msg = 'SSL/TLS error — try toggling the TLS checkbox and saving again.'
        return jsonify({
            'success': False,
            'message': f'❌ {error_msg}'
        })


@api_bp.route('/settings/test-sms', methods=['POST'])
@login_required
@admin_required
def test_sms_settings():
    settings = Settings.get_settings()

    # Pull from DB settings first, fall back to .env
    account_sid = settings.twilio_account_sid or current_app.config.get('TWILIO_ACCOUNT_SID', '')
    auth_token  = settings.twilio_auth_token  or current_app.config.get('TWILIO_AUTH_TOKEN', '')
    from_number = settings.twilio_from_number or current_app.config.get('TWILIO_FROM_NUMBER', '')

    # Validate
    if not account_sid or account_sid.startswith('ACxxx') or len(account_sid) < 10:
        return jsonify({'success': False, 'message': 'Twilio Account SID is not configured. Save settings first.'})
    if not auth_token or len(auth_token) < 10:
        return jsonify({'success': False, 'message': 'Twilio Auth Token is not configured. Save settings first.'})
    if not from_number:
        return jsonify({'success': False, 'message': 'Twilio From Number is not configured. Save settings first.'})

    # Get recipient from request body first, then admin profile
    data = request.get_json(silent=True) or {}
    to_number = (data.get('to_number') or '').strip() or (current_user.phone or '').strip()

    if not to_number:
        return jsonify({
            'success': False,
            'message': 'Enter a recipient phone number in the test field (E.164 format e.g. +12025551234)'
        })

    if to_number == from_number:
        return jsonify({
            'success': False,
            'message': 'To and From number cannot be the same. Enter a different recipient number.'
        })

    try:
        from twilio.rest import Client

        client = Client(account_sid, auth_token)
        message = client.messages.create(
            body=f'✅ Test SMS from {settings.business_name} POS — Twilio is configured correctly!',
            from_=from_number,
            to=to_number
        )
        return jsonify({
            'success': True,
            'message': f'✅ Test SMS sent to {to_number} (SID: {message.sid[:12]}...)'
        })
    except Exception as e:
        current_app.logger.error(f'Test SMS failed: {e}')
        error_msg = str(e)
        if '21608' in error_msg or '21266' in error_msg:
            error_msg = 'Trial account: you can only send to verified numbers. Go to twilio.com/console → Phone Numbers → Verified Caller IDs and add your number.'
        elif '20003' in error_msg or 'authenticate' in error_msg.lower():
            error_msg = 'Authentication failed — double-check your Account SID and Auth Token.'
        elif '21211' in error_msg:
            error_msg = 'Invalid recipient number format. Use E.164 format: +12025551234'
        elif '21212' in error_msg:
            error_msg = 'Invalid From number. Make sure your Twilio number is active.'
        elif '21266' in error_msg:
            error_msg = 'To and From number cannot be the same. Enter a different recipient number.'
        return jsonify({
            'success': False,
            'message': f'❌ {error_msg}'
        })
