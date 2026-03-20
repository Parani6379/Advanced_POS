"""
seed.py — Run this once to insert dummy data
Usage: python seed.py
"""
from app import create_app
from app.extensions import db
from app.models import (
    User, Category, Product, Customer,
    Order, OrderItem, StockMovement, Discount, Settings
)
from datetime import datetime, timedelta
import random

app = create_app()

with app.app_context():

    # ── SETTINGS ──────────────────────────────────────────────────
    s = Settings.get_settings()
    s.business_name  = 'AntiGravity Store'
    s.tagline        = 'Elevate Your Experience'
    s.phone          = '+1 (555) 010-2030'
    s.email          = 'store@antigravity.com'
    s.address        = '42 Orbit Street, New York, NY 10001'
    s.tax_rate       = 0.08
    s.currency_symbol = '$'
    s.currency_code  = 'USD'
    s.receipt_footer = 'Thank you for shopping with us! Returns accepted within 30 days.'
    db.session.commit()
    print('✅  Settings done')

    # ── STAFF USERS ───────────────────────────────────────────────
    staff_list = [
        ('manager1', 'manager@store.com',  'manager'),
        ('cashier1', 'cashier1@store.com', 'cashier'),
        ('cashier2', 'cashier2@store.com', 'cashier'),
    ]
    for uname, email, role in staff_list:
        if not User.query.filter_by(email=email).first():
            u = User(username=uname, email=email, role=role, is_active=True)
            u.set_password('Staff@123')
            db.session.add(u)
    db.session.commit()
    print('✅  Staff done')

    # ── CATEGORIES ────────────────────────────────────────────────
    cats_data = [
        ('Footwear',    '👟', '#f5a623', 1),
        ('Apparel',     '👕', '#3498db', 2),
        ('Accessories', '🎒', '#2ecc71', 3),
        ('Electronics', '🎧', '#9b59b6', 4),
        ('Nutrition',   '🧴', '#e74c3c', 5),
    ]
    cats = {}
    for name, icon, color, order in cats_data:
        c = Category.query.filter_by(name=name).first()
        if not c:
            c = Category(name=name, icon=icon, color=color, sort_order=order)
            db.session.add(c)
            db.session.flush()
        cats[name] = c
    db.session.commit()
    print('✅  Categories done')

    # ── PRODUCTS ──────────────────────────────────────────────────
    products_data = [
        # name,                 sku,       barcode,   category,       price,  cost,  stock, reorder
        ('AG Runner Pro X',    'SKU-001', '8901001', 'Footwear',    149.99,  89.00,  42,  10),
        ('CloudStep Trainer',  'SKU-002', '8901002', 'Footwear',     99.99,  55.00,   8,   5),
        ('Zero-G Slide',       'SKU-003', '8901003', 'Footwear',     59.99,  28.00,   0,   5),
        ('Orbit Hoodie',       'SKU-004', '8901004', 'Apparel',      79.99,  38.00,  25,  10),
        ('Stellar Shorts',     'SKU-005', '8901005', 'Apparel',      39.99,  18.00,  60,  15),
        ('Gravity Backpack',   'SKU-006', '8901006', 'Accessories',  89.99,  42.00,   4,   5),
        ('AG Cap',             'SKU-007', '8901007', 'Accessories',  24.99,  10.00,  80,  20),
        ('Pulse Earbuds Pro',  'SKU-008', '8901008', 'Electronics', 129.99,  65.00,  15,   5),
        ('SmartBand 3',        'SKU-009', '8901009', 'Electronics',  79.99,  38.00,   3,   5),
        ('Hydro Fuel Shake',   'SKU-010', '8901010', 'Nutrition',    34.99,  14.00, 110,  25),
    ]
    prods = {}
    for name, sku, barcode, cat, price, cost, stock, reorder in products_data:
        p = Product.query.filter_by(sku=sku).first()
        if not p:
            p = Product(
                name=name, sku=sku, barcode=barcode,
                category_id=cats[cat].id,
                price=price, cost_price=cost,
                stock_qty=stock, reorder_level=reorder,
                is_active=True
            )
            db.session.add(p)
            db.session.flush()
        prods[sku] = p
    db.session.commit()
    print('✅  Products done')

    # ── CUSTOMERS ─────────────────────────────────────────────────
    customers_data = [
        ('James Carter',  'james@email.com',  '+1-555-0101', 1200,  850.00, 'Silver'),
        ('Aisha Patel',   'aisha@email.com',  '+1-555-0102', 3500, 2400.00, 'Gold'),
        ('Marcus Lee',    'marcus@email.com', '+1-555-0103',  200,  180.00, 'Bronze'),
        ('Sofia Rivera',  'sofia@email.com',  '+1-555-0104', 7800, 5600.00, 'Platinum'),
        ('Ethan Brown',   'ethan@email.com',  '+1-555-0105',  450,  390.00, 'Bronze'),
        ('Luna Kim',      'luna@email.com',   '+1-555-0106',  900,  640.00, 'Silver'),
        ('Noah Williams', 'noah@email.com',   '+1-555-0107', 2100, 1750.00, 'Gold'),
        ('Zara Hassan',   'zara@email.com',   '+1-555-0108',   80,   65.00, 'Bronze'),
        ('Caleb Foster',  'caleb@email.com',  '+1-555-0109', 1600, 1200.00, 'Silver'),
        ('Maya Singh',    'maya@email.com',   '+1-555-0110', 4200, 3100.00, 'Gold'),
    ]
    custs = []
    for name, email, phone, points, spent, tier in customers_data:
        c = Customer.query.filter_by(email=email).first()
        if not c:
            c = Customer(
                name=name, email=email, phone=phone,
                loyalty_points=points, total_spent=spent, tier=tier
            )
            db.session.add(c)
            db.session.flush()
        custs.append(c)
    db.session.commit()
    print('✅  Customers done')

    # ── DISCOUNTS ─────────────────────────────────────────────────
    discounts_data = [
        ('WELCOME10', 'Welcome Discount',   'Percentage', 10.0,   0.0,  None, datetime(2026, 12, 31)),
        ('SAVE20',    'Save $20',           'Fixed',      20.0, 100.0,   500, datetime(2026,  6, 30)),
        ('VIP15',     'VIP Member 15% Off', 'Percentage', 15.0, 200.0,  None, datetime(2026, 12, 31)),
        ('FLASH5',    'Flash Sale $5 Off',  'Fixed',       5.0,  50.0,  1000, datetime(2025, 12, 31)),
        ('NEWUSER',   'New User Offer',     'Percentage', 25.0,   0.0,   200, datetime(2026,  9, 30)),
    ]
    for code, name, dtype, val, minamt, maxuses, expiry in discounts_data:
        if not Discount.query.filter_by(code=code).first():
            d = Discount(
                code=code, name=name, discount_type=dtype,
                value=val, min_order_amount=minamt,
                max_uses=maxuses,
                current_uses=random.randint(0, 20),
                expiry_date=expiry,
                is_active=True
            )
            db.session.add(d)
    db.session.commit()
    print('✅  Discounts done')

    # ── ORDERS ────────────────────────────────────────────────────
    cashier = User.query.filter_by(role='cashier').first()

    order_templates = [
        ([('SKU-001', 1), ('SKU-007', 2)], 'Card',   custs[0], 7),
        ([('SKU-004', 1), ('SKU-005', 2)], 'Cash',   custs[1], 6),
        ([('SKU-008', 1)],                 'Card',   custs[2], 5),
        ([('SKU-002', 1), ('SKU-010', 3)], 'Wallet', custs[3], 4),
        ([('SKU-006', 1), ('SKU-007', 1)], 'Cash',   custs[4], 3),
        ([('SKU-009', 1), ('SKU-005', 1)], 'Card',   custs[5], 2),
        ([('SKU-001', 2)],                 'Card',   custs[6], 1),
        ([('SKU-010', 5), ('SKU-007', 2)], 'Cash',   None,     1),
        ([('SKU-004', 1), ('SKU-008', 1)], 'Card',   custs[7], 0),
        ([('SKU-002', 1), ('SKU-006', 1)], 'Wallet', custs[8], 0),
    ]

    for items_list, pay_method, customer, days_ago in order_templates:
        subtotal = round(sum(prods[sku].price * qty for sku, qty in items_list), 2)
        tax      = round(subtotal * 0.08, 2)
        total    = round(subtotal + tax, 2)

        order = Order(
            order_number=Order.generate_number(),
            customer_id=customer.id if customer else None,
            cashier_id=cashier.id if cashier else None,
            subtotal=subtotal,
            tax_amount=tax,
            discount_amount=0.0,
            total=total,
            payment_method=pay_method,
            amount_paid=total,
            change_given=0.0,
            status='Completed',
            created_at=datetime.utcnow() - timedelta(
                days=days_ago, hours=random.randint(0, 8)
            )
        )
        db.session.add(order)
        db.session.flush()

        for sku, qty in items_list:
            p = prods[sku]
            db.session.add(OrderItem(
                order_id=order.id,
                product_id=p.id,
                product_name=p.name,
                quantity=qty,
                unit_price=p.price,
                subtotal=round(p.price * qty, 2)
            ))
            p.stock_qty = max(0, p.stock_qty - qty)
            db.session.add(StockMovement(
                product_id=p.id,
                movement_type='Sale',
                quantity=-qty,
                reason='Sale ' + order.order_number,
                created_by=cashier.id if cashier else None
            ))

        if customer:
            customer.loyalty_points += int(total)
            customer.total_spent    += total

    db.session.commit()
    print('✅  Orders done')

    # ── SUMMARY ───────────────────────────────────────────────────
    print()
    print('====================================')
    print('  Dummy data inserted successfully!')
    print('====================================')
    print('  Categories :', Category.query.count())
    print('  Products   :', Product.query.count())
    print('  Customers  :', Customer.query.count())
    print('  Orders     :', Order.query.count())
    print('  Discounts  :', Discount.query.count())
    print('  Staff      :', User.query.filter(User.role != 'customer').count())
    print('====================================')
    print()
    print('  Login credentials:')
    print('  Admin   → admin@store.com   / Admin@123')
    print('  Manager → manager@store.com / Staff@123')
    print('  Cashier → cashier1@store.com / Staff@123')
    print('====================================')
