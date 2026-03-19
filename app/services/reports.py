from app.models import Order, OrderItem, Product, Customer, Category
from app.extensions import db
from sqlalchemy import func
from datetime import datetime, timedelta


def get_sales_summary(days=30):
    """Returns daily sales and top products for the given number of past days."""
    start_date = datetime.utcnow() - timedelta(days=days)

    # FIX: Chronological order (oldest to newest) — no off-by-one
    daily_sales_raw = db.session.query(
        func.date(Order.created_at).label('date'),
        func.sum(Order.total).label('revenue'),
        func.count(Order.id).label('count')
    ).filter(
        Order.created_at >= start_date,
        Order.status == 'Completed'
    ).group_by(func.date(Order.created_at)).all()

    # Build a full date map (fill gaps with 0)
    date_map = {}
    for i in range(days - 1, -1, -1):  # FIX: correct range for past N days
        d = (datetime.utcnow() - timedelta(days=i)).strftime('%Y-%m-%d')
        date_map[d] = {'date': d, 'revenue': 0.0, 'count': 0}

    for row in daily_sales_raw:
        d = str(row.date)
        if d in date_map:
            date_map[d]['revenue'] = float(row.revenue or 0)
            date_map[d]['count'] = row.count

    daily_sales = list(date_map.values())

    # Top products by revenue
    top_products = db.session.query(
        OrderItem.product_name,
        func.sum(OrderItem.quantity).label('qty'),
        func.sum(OrderItem.subtotal).label('revenue')
    ).join(Order).filter(
        Order.created_at >= start_date,
        Order.status == 'Completed'
    ).group_by(OrderItem.product_name).order_by(
        func.sum(OrderItem.subtotal).desc()
    ).limit(10).all()

    return {
        'daily_sales': daily_sales,
        'top_products': [{
            'name': p.product_name,
            'qty': p.qty,
            'revenue': float(p.revenue or 0)
        } for p in top_products]
    }


def get_inventory_status():
    """Returns inventory overview using SQL aggregation."""
    products = Product.query.filter_by(is_active=True).all()

    # SQL-level aggregation per category
    category_stock = db.session.query(
        Category.name,
        func.coalesce(func.sum(Product.stock_qty), 0).label('total_stock')
    ).outerjoin(Product, Product.category_id == Category.id)\
     .filter(Product.is_active == True)\
     .group_by(Category.id, Category.name).all()

    return {
        'total_items': len(products),
        'low_stock': [p.name for p in products if 0 < p.stock_qty <= p.reorder_level],
        'out_of_stock': [p.name for p in products if p.stock_qty <= 0],
        'category_stock': [{'name': r.name, 'stock': int(r.total_stock)} for r in category_stock]
    }


def get_revenue_summary():
    """Returns total revenue stats: today, this week, this month."""
    now = datetime.utcnow()
    today = now.date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)

    def rev(start):
        return db.session.query(func.sum(Order.total)).filter(
            func.date(Order.created_at) >= start,
            Order.status == 'Completed'
        ).scalar() or 0.0

    return {
        'today': float(rev(today)),
        'this_week': float(rev(week_start)),
        'this_month': float(rev(month_start)),
    }
