"""Demo CRUD đầy đủ trên MySQL thật.

Chạy:  python main.py
Demo tạo dữ liệu mẫu, đọc/cập nhật/tìm kiếm, rồi xóa dữ liệu mẫu
để không để lại rác trong database.
"""

from __future__ import annotations

import sys
from datetime import datetime
from decimal import Decimal

from dao import (
    Category,
    CategoryDAO,
    Order,
    OrderDAO,
    OrderItem,
    OrderItemDAO,
    Product,
    ProductDAO,
    User,
    UserDAO,
    transaction,
)


def demo() -> None:
    suffix = datetime.now().strftime("%Y%m%d%H%M%S")

    # commit_on_write=False: cả demo nằm trong một transaction,
    # lỗi ở bất kỳ bước nào sẽ rollback toàn bộ.
    with transaction() as conn:
        users = UserDAO(conn, commit_on_write=False)
        categories = CategoryDAO(conn, commit_on_write=False)
        products = ProductDAO(conn, commit_on_write=False)
        orders = OrderDAO(conn, commit_on_write=False)
        items = OrderItemDAO(conn, commit_on_write=False)

        # ----- INSERT -----
        category = categories.insert(Category(name=f"Điện thoại {suffix}"))
        product = products.insert(
            Product(
                name="iPhone 15",
                description="Bản demo",
                price=Decimal("22990000"),
                quantity=10,
                category_id=category.id,
            )
        )
        user = users.insert(
            User(email=f"demo-{suffix}@example.com", password="hashed-password")
        )
        order = orders.insert(
            Order(code=f"ORD-{suffix}", status="pending", user_id=user.id)
        )
        item = items.insert(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                quantity=2,
                price=product.price,
            )
        )
        print("Đã tạo:", category)
        print("Đã tạo:", product)
        print("Đã tạo:", user)
        print("Đã tạo:", order)
        print("Đã tạo:", item)

        # ----- SELECT -----
        print("\nTìm user theo email:", users.find_by_email(user.email))
        print("Sản phẩm theo danh mục:", products.find_by_category(category.id))
        print("Tìm sản phẩm chứa 'iPhone':", products.search_by_name("iPhone"))
        print("Đơn của user:", orders.find_by_user(user.id))
        print("Chi tiết đơn:", items.find_by_order(order.id))
        print("Tổng tiền đơn:", items.total_amount_by_order(order.id))

        # ----- UPDATE -----
        product.price = Decimal("21990000")
        products.update(product)
        products.increment_view(product.id)
        orders.update_status(order.id, "paid")
        print("\nSau update:", products.find_by_id(product.id))
        print("Sau update:", orders.find_by_id(order.id))

        # ----- DELETE (dọn dữ liệu demo) -----
        # Xóa order -> order_items tự xóa theo (CASCADE).
        # Xóa category -> product tự xóa theo (CASCADE).
        orders.delete(order.id)
        users.delete(user.id)
        categories.delete(category.id)
        print("\nĐã xóa dữ liệu demo, product còn lại:",
              products.find_by_id(product.id))


if __name__ == "__main__":
    try:
        demo()
    except Exception as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        print(
            "Kiểm tra: MySQL đã chạy chưa, đã import schema.sql chưa, "
            "và biến môi trường DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME.",
            file=sys.stderr,
        )
        raise SystemExit(1)
