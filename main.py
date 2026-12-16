"""Demo CRUD đầy đủ trên MySQL thật.

Chạy:  python main.py
Demo tạo dữ liệu mẫu, đọc/cập nhật/tìm kiếm, rồi xóa dữ liệu mẫu
để không để lại rác trong database.

Kết quả vừa in ra màn hình, vừa ghi vào file ket_qua_demo.txt
(mở bằng Notepad để xem rõ hơn). Tùy chọn:
    python main.py --open            # chạy xong tự mở file kết quả
    python main.py --output kq.txt   # đổi tên file kết quả
    python main.py --no-file         # chỉ in ra màn hình, không ghi file
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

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

DEFAULT_OUTPUT = "ket_qua_demo.txt"


class Output:
    """In ra màn hình đồng thời gom lại để ghi ra file text."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def emit(self, text: str = "") -> None:
        print(text)
        self.lines.append(text)

    def section(self, title: str) -> None:
        self.emit()
        self.emit("=" * 60)
        self.emit(title)
        self.emit("=" * 60)

    def write_to(self, path: Path) -> Path:
        # utf-8-sig: Notepad trên Windows nhận diện đúng tiếng Việt.
        path.write_text("\n".join(self.lines) + "\n", encoding="utf-8-sig")
        return path


def money(value) -> str:
    return f"{Decimal(str(value)):,.0f} VND".replace(",", ".")


def fmt_category(c: Category) -> str:
    return f"  - Danh mục #{c.id}: {c.name} (thumbnail: {c.thumbnail or 'không có'})"


def fmt_product(p: Product) -> str:
    return (
        f"  - Sản phẩm #{p.id}: {p.name}\n"
        f"      Giá: {money(p.price)} | Tồn kho: {p.quantity} | "
        f"Lượt xem: {p.view} | Danh mục: #{p.category_id}\n"
        f"      Mô tả: {p.description or 'không có'} | Ngày tạo: {p.created_at}"
    )


def fmt_user(u: User) -> str:
    return f"  - User #{u.id}: {u.email} (role: {u.role})"


def fmt_order(o: Order) -> str:
    return (
        f"  - Đơn hàng #{o.id}: mã {o.code} | Trạng thái: {o.status} | "
        f"User: #{o.user_id} | Ngày tạo: {o.created_at}"
    )


def fmt_item(i: OrderItem) -> str:
    return (
        f"  - Chi tiết đơn #{i.id}: sản phẩm #{i.product_id} | "
        f"Số lượng: {i.quantity} | Đơn giá: {money(i.price)} | "
        f"Thành tiền: {money(i.subtotal)}"
    )


def demo(out: Output) -> None:
    suffix = datetime.now().strftime("%Y%m%d%H%M%S")
    out.emit("KẾT QUẢ DEMO DAO - DATABASE e_shop")
    out.emit(f"Thời gian chạy: {datetime.now():%d/%m/%Y %H:%M:%S}")

    # commit_on_write=False: cả demo nằm trong một transaction,
    # lỗi ở bất kỳ bước nào sẽ rollback toàn bộ.
    with transaction() as conn:
        users = UserDAO(conn, commit_on_write=False)
        categories = CategoryDAO(conn, commit_on_write=False)
        products = ProductDAO(conn, commit_on_write=False)
        orders = OrderDAO(conn, commit_on_write=False)
        items = OrderItemDAO(conn, commit_on_write=False)

        # ----- INSERT -----
        out.section("1. TẠO DỮ LIỆU (INSERT)")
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
        out.emit(fmt_category(category))
        out.emit(fmt_product(product))
        out.emit(fmt_user(user))
        out.emit(fmt_order(order))
        out.emit(fmt_item(item))

        # ----- SELECT -----
        out.section("2. TRUY VẤN DỮ LIỆU (SELECT)")
        out.emit("Tìm user theo email:")
        found_user = users.find_by_email(user.email)
        out.emit(fmt_user(found_user) if found_user else "  - Không tìm thấy")

        out.emit("Sản phẩm theo danh mục:")
        for p in products.find_by_category(category.id):
            out.emit(fmt_product(p))

        out.emit("Tìm sản phẩm chứa 'iPhone':")
        for p in products.search_by_name("iPhone"):
            out.emit(fmt_product(p))

        out.emit("Đơn hàng của user:")
        for o in orders.find_by_user(user.id):
            out.emit(fmt_order(o))

        out.emit("Chi tiết đơn hàng:")
        for i in items.find_by_order(order.id):
            out.emit(fmt_item(i))

        out.emit(f"Tổng tiền đơn hàng: {money(items.total_amount_by_order(order.id))}")

        # ----- UPDATE -----
        out.section("3. CẬP NHẬT DỮ LIỆU (UPDATE)")
        product.price = Decimal("21990000")
        products.update(product)
        products.increment_view(product.id)
        orders.update_status(order.id, "paid")
        out.emit("Sản phẩm sau khi giảm giá và tăng lượt xem:")
        out.emit(fmt_product(products.find_by_id(product.id)))
        out.emit("Đơn hàng sau khi chuyển trạng thái sang 'paid':")
        out.emit(fmt_order(orders.find_by_id(order.id)))

        # ----- DELETE (dọn dữ liệu demo) -----
        out.section("4. XÓA DỮ LIỆU DEMO (DELETE)")
        # Xóa order -> order_items tự xóa theo (CASCADE).
        # Xóa category -> product tự xóa theo (CASCADE).
        orders.delete(order.id)
        users.delete(user.id)
        categories.delete(category.id)
        remaining = products.find_by_id(product.id)
        out.emit(
            "Đã xóa dữ liệu demo. Sản phẩm còn lại trong database: "
            + ("vẫn còn" if remaining else "không còn (đã xóa theo CASCADE)")
        )
        out.emit()
        out.emit("Demo chạy thành công!")


def open_file(path: Path) -> None:
    """Mở file kết quả bằng chương trình mặc định (Notepad trên Windows)."""
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Demo DAO cho e_shop")
    parser.add_argument(
        "--output",
        default=DEFAULT_OUTPUT,
        help=f"File ghi kết quả (mặc định: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--no-file", action="store_true", help="Không ghi file, chỉ in ra màn hình"
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Chạy xong tự mở file kết quả (Notepad trên Windows)",
    )
    args = parser.parse_args(argv)

    out = Output()
    exit_code = 0
    try:
        demo(out)
    except Exception as exc:
        exit_code = 1
        out.emit()
        out.emit(f"Lỗi: {exc}")
        out.emit(
            "Kiểm tra: MySQL đã chạy chưa, đã import schema.sql chưa, "
            "và biến môi trường DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME."
        )

    if not args.no_file:
        output_path = Path(args.output).resolve()
        out.write_to(output_path)
        print(f"\nĐã ghi kết quả vào file: {output_path}")
        print("Mở file này bằng Notepad để xem rõ hơn.")
        if args.open:
            open_file(output_path)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
