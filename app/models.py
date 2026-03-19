import enum
from datetime import datetime, timedelta
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app.extensions import db, login_manager
import uuid


# --- ENUMS ---

class MovementType(enum.Enum):
    SALE = 'Sale'
    ADDITION = 'Addition'
    DEDUCTION = 'Deduction'
    ADJUSTMENT = 'Adjustment'
    VOID_RESTORE = 'VoidRestore'
    REFUND_RESTORE = 'RefundRestore'


# --- AUTH MODELS ---

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    password_hash = db.Column(db.String(256))
    role = db.Column(db.String(20), default='cashier')  # admin, manager, cashier, customer
    pos_pin = db.Column(db.String(10))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)

    # OTP for Password Reset
    otp_code = db.Column(db.String(6))
    otp_expiry = db.Column(db.DateTime)
    otp_attempts = db.Column(db.Integer, default=0)  # FIX: brute-force protection

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def clear_otp(self):
        self.otp_code = None
        self.otp_expiry = None
        self.otp_attempts = 0


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# --- SYSTEM MODELS ---

class Settings(db.Model):
    __tablename__ = 'settings'
    id = db.Column(db.Integer, primary_key=True)
    business_name = db.Column(db.String(100), default='AntiGravity Store')
    tagline = db.Column(db.String(255))
    logo_url = db.Column(db.String(255))
    phone = db.Column(db.String(20))
    email = db.Column(db.String(120))
    address = db.Column(db.Text)
    tax_rate = db.Column(db.Float, default=0.08)
    currency_symbol = db.Column(db.String(10), default='$')
    currency_code = db.Column(db.String(10), default='USD')
    theme_color = db.Column(db.String(20), default='#f5a623')
    enable_email_receipts = db.Column(db.Boolean, default=True)
    enable_sms_receipts = db.Column(db.Boolean, default=False)
    show_loyalty_points = db.Column(db.Boolean, default=True)
    receipt_header = db.Column(db.Text)
    receipt_footer = db.Column(db.Text)

    # SMTP Settings
    mail_server = db.Column(db.String(100))
    mail_port = db.Column(db.Integer, default=587)
    mail_username = db.Column(db.String(100))
    mail_password = db.Column(db.String(256))  # In production: encrypt this
    mail_use_tls = db.Column(db.Boolean, default=True)
    mail_default_sender = db.Column(db.String(100))

    # Twilio Settings
    twilio_account_sid = db.Column(db.String(100))
    twilio_auth_token = db.Column(db.String(100))
    twilio_from_number = db.Column(db.String(20))

    @classmethod
    def get_settings(cls):
        settings = cls.query.first()
        if not settings:
            settings = cls()
            db.session.add(settings)
            db.session.commit()
        return settings


# --- PRODUCT MODELS ---

class Category(db.Model):
    __tablename__ = 'categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    icon = db.Column(db.String(50), default='📦')
    color = db.Column(db.String(20), default='#f5a623')
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    products = db.relationship('Product', backref='category', lazy='dynamic')


class Product(db.Model):
    __tablename__ = 'products'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    sku = db.Column(db.String(100), unique=True, nullable=False)
    barcode = db.Column(db.String(100), unique=True)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    price = db.Column(db.Float, default=0.0)
    cost_price = db.Column(db.Float, default=0.0)
    stock_qty = db.Column(db.Integer, default=0)
    reorder_level = db.Column(db.Integer, default=10)
    image_url = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)

    def update_timestamp(self):
        self.updated_at = datetime.utcnow()


# --- SALES MODELS ---

class Customer(db.Model):
    __tablename__ = 'customers'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True)
    phone = db.Column(db.String(20), unique=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)  # FIX: link to User
    loyalty_points = db.Column(db.Integer, default=0)
    total_spent = db.Column(db.Float, default=0.0)
    tier = db.Column(db.String(20), default='Bronze')  # Bronze, Silver, Gold, Platinum
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    orders = db.relationship('Order', backref='customer', lazy='dynamic')

    def recalculate_tier(self):
        """Recalculate tier based on current total_spent — works for upgrades AND downgrades."""
        if self.total_spent > 5000:
            self.tier = 'Platinum'
        elif self.total_spent > 2000:
            self.tier = 'Gold'
        elif self.total_spent > 500:
            self.tier = 'Silver'
        else:
            self.tier = 'Bronze'


class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(50), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'))
    cashier_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    subtotal = db.Column(db.Float, default=0.0)
    tax_amount = db.Column(db.Float, default=0.0)
    discount_amount = db.Column(db.Float, default=0.0)
    discount_code = db.Column(db.String(50))
    total = db.Column(db.Float, default=0.0)
    payment_method = db.Column(db.String(20))  # Cash, Card, Wallet
    amount_paid = db.Column(db.Float, default=0.0)
    change_given = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='Completed')  # Completed, Voided, Refunded
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('OrderItem', backref='order', lazy='dynamic', cascade='all, delete-orphan')

    cashier = db.relationship('User', foreign_keys=[cashier_id], backref='orders_handled')

    @classmethod
    def generate_number(cls):
        return f"ORD-{datetime.utcnow().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


class OrderItem(db.Model):
    __tablename__ = 'order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'))
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'))
    product_name = db.Column(db.String(200))
    quantity = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Float, default=0.0)
    subtotal = db.Column(db.Float, default=0.0)


# --- INVENTORY & MARKETING ---

class StockMovement(db.Model):
    __tablename__ = 'stock_movements'
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'))
    movement_type = db.Column(db.String(20), nullable=False)  # Uses MovementType enum values
    quantity = db.Column(db.Integer)
    reason = db.Column(db.String(255))
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    product = db.relationship('Product', backref='movements')


class Discount(db.Model):
    __tablename__ = 'discounts'
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(100))
    discount_type = db.Column(db.String(20))  # Fixed, Percentage
    value = db.Column(db.Float, default=0.0)
    min_order_amount = db.Column(db.Float, default=0.0)
    max_uses = db.Column(db.Integer)
    current_uses = db.Column(db.Integer, default=0)
    expiry_date = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class NotificationLog(db.Model):
    __tablename__ = 'notification_logs'
    id = db.Column(db.Integer, primary_key=True)
    recipient = db.Column(db.String(120))
    channel = db.Column(db.String(20))  # Email, SMS
    subject = db.Column(db.String(200))
    body = db.Column(db.Text)
    status = db.Column(db.String(20))  # Sent, Failed
    error_msg = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
