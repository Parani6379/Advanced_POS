"""
fix_admin.py — Run this once to create admin and verify all accounts
Usage: python fix_admin.py
"""
from app import create_app
from app.extensions import db
from app.models import User

app = create_app()

with app.app_context():

    print("=" * 50)
    print("  AntiGravity POS — Account Fix")
    print("=" * 50)

    # --- CREATE ADMIN ---
    admin = User.query.filter_by(email='admin@store.com').first()
    if admin:
        admin.set_password('Admin@123')
        admin.is_active = True
        admin.role = 'admin'
        db.session.commit()
        print("✅  Admin already existed — password reset to Admin@123")
    else:
        admin = User(
            username='admin',
            email='admin@store.com',
            role='admin',
            is_active=True
        )
        admin.set_password('Admin@123')
        db.session.add(admin)
        db.session.commit()
        print("✅  Admin account CREATED")

    # --- VERIFY ALL USERS ---
    print()
    print("  All accounts in database:")
    print("  " + "-" * 46)
    all_users = User.query.order_by(User.role).all()
    for u in all_users:
        if u.role == 'admin':
            pwd_check = u.check_password('Admin@123')
            pwd_label = 'Admin@123'
        else:
            pwd_check = u.check_password('Staff@123')
            pwd_label = 'Staff@123'
        status = "✅" if pwd_check else "❌"
        print(f"  {status}  {u.email:<30} | {u.role:<8} | pw:{pwd_label} works:{pwd_check}")

    print()
    print("=" * 50)
    print("  Login at: http://localhost:5000/auth/login")
    print()
    print("  Admin   → admin@store.com    / Admin@123")
    print("  Manager → manager@store.com  / Staff@123")
    print("  Cashier → cashier1@store.com / Staff@123")
    print("=" * 50)