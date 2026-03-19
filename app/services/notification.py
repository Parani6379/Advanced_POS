import logging
from datetime import datetime, timedelta
from flask import render_template, current_app
from flask_mail import Message
from app.extensions import mail, db
from app.models import NotificationLog, Order, Settings, User

logger = logging.getLogger(__name__)


def log_notification(recipient, channel, subject, body, status, error=None):
    """Log all notification attempts to the DB."""
    log = NotificationLog(
        recipient=recipient,
        channel=channel,
        subject=subject,
        body=body[:500] if body else '',  # FIX: limit body size stored
        status=status,
        error_msg=str(error)[:255] if error else None
    )
    db.session.add(log)
    db.session.commit()


def _get_mail_instance(settings):
    """Configure mail dynamically from DB settings if available."""
    if settings.mail_server:
        current_app.config['MAIL_SERVER'] = settings.mail_server
        current_app.config['MAIL_PORT'] = settings.mail_port or 587
        current_app.config['MAIL_USERNAME'] = settings.mail_username
        current_app.config['MAIL_PASSWORD'] = settings.mail_password
        current_app.config['MAIL_USE_TLS'] = settings.mail_use_tls
        current_app.config['MAIL_DEFAULT_SENDER'] = settings.mail_default_sender
    return mail


def send_receipt_email(order_id, recipient_email):
    order = Order.query.get(order_id)
    settings = Settings.get_settings()
    if not order:
        return False

    subject = f"Receipt — {order.order_number} | {settings.business_name}"
    try:
        mail_instance = _get_mail_instance(settings)
        html_body = render_template('emails/receipt.html', order=order, settings=settings)
        msg = Message(subject, recipients=[recipient_email], html=html_body)
        mail_instance.send(msg)
        log_notification(recipient_email, 'Email', subject, html_body, 'Sent')
        return True
    except Exception as e:
        logger.error(f"Failed to send receipt email to {recipient_email}: {e}")
        log_notification(recipient_email, 'Email', subject, '', 'Failed', e)
        return False


def send_receipt_sms(order_id, recipient_phone):
    order = Order.query.get(order_id)
    settings = Settings.get_settings()
    if not order:
        return False

    currency = settings.currency_symbol or '$'
    body = (
        f"{settings.business_name}\n"
        f"Order: {order.order_number}\n"
        f"Total: {currency}{order.total:.2f}\n"
        f"Items: {order.items.count()}\n"
        f"Thank you!"
    )

    try:
        from twilio.rest import Client
        sid = current_app.config.get('TWILIO_ACCOUNT_SID') or settings.twilio_account_sid
        token = current_app.config.get('TWILIO_AUTH_TOKEN') or settings.twilio_auth_token
        from_num = current_app.config.get('TWILIO_FROM_NUMBER') or settings.twilio_from_number

        if not sid or not token or not from_num:
            raise ValueError("Twilio credentials not configured")

        client = Client(sid, token)
        client.messages.create(body=body, from_=from_num, to=recipient_phone)
        log_notification(recipient_phone, 'SMS', 'Receipt', body, 'Sent')
        return True
    except Exception as e:
        logger.error(f"Failed to send receipt SMS to {recipient_phone}: {e}")
        log_notification(recipient_phone, 'SMS', 'Receipt', body, 'Failed', e)
        return False


def send_otp_email(user, otp_code):
    settings = Settings.get_settings()
    subject = f"{settings.business_name} — Password Reset OTP"
    try:
        mail_instance = _get_mail_instance(settings)
        html_body = render_template('emails/otp.html', user=user, otp=otp_code)
        msg = Message(subject, recipients=[user.email], html=html_body)
        mail_instance.send(msg)
        log_notification(user.email, 'Email', subject, '', 'Sent')
        return True
    except Exception as e:
        logger.error(f"Failed to send OTP email to {user.email}: {e}")
        log_notification(user.email, 'Email', subject, '', 'Failed', e)
        return False


def send_low_stock_alert(product):
    """Send low-stock alert to admins — max once per 24 hours per product."""
    # FIX: Deduplication — skip if already alerted in last 24h
    recent = NotificationLog.query.filter(
        NotificationLog.subject.contains(product.name),
        NotificationLog.status == 'Sent',
        NotificationLog.created_at >= datetime.utcnow() - timedelta(hours=24)
    ).first()
    if recent:
        return

    settings = Settings.get_settings()
    currency = settings.currency_symbol or '$'
    subject = f"⚠️ Low Stock: {product.name} ({product.stock_qty} left)"
    body = (
        f"Product '{product.name}' (SKU: {product.sku}) is low on stock.\n"
        f"Current: {product.stock_qty} units | Reorder at: {product.reorder_level} units"
    )

    # FIX: cap to 5 admins, proper error logging
    admins = User.query.filter_by(role='admin', is_active=True).limit(5).all()

    for admin in admins:
        if admin.email:
            try:
                mail_instance = _get_mail_instance(settings)
                html_body = render_template('emails/low_stock.html', product=product, settings=settings)
                msg = Message(subject, recipients=[admin.email], html=html_body)
                mail_instance.send(msg)
                log_notification(admin.email, 'Email', subject, body, 'Sent')
            except Exception as e:
                logger.error(f"Low-stock email failed for admin {admin.email}: {e}")
                log_notification(admin.email, 'Email', subject, body, 'Failed', e)

        if admin.phone and settings.enable_sms_receipts:
            try:
                from twilio.rest import Client
                sid = current_app.config.get('TWILIO_ACCOUNT_SID') or settings.twilio_account_sid
                token = current_app.config.get('TWILIO_AUTH_TOKEN') or settings.twilio_auth_token
                from_num = current_app.config.get('TWILIO_FROM_NUMBER') or settings.twilio_from_number
                if sid and token and from_num:
                    client = Client(sid, token)
                    client.messages.create(body=body, from_=from_num, to=admin.phone)
            except Exception as e:
                logger.error(f"Low-stock SMS failed for admin {admin.phone}: {e}")
