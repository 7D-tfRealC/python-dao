"""Tầng nghiệp vụ của ứng dụng e_shop.

Giao diện (app.py) chỉ gọi các hàm ở đây; tầng này dùng các DAO viết tay
trong thư mục dao/ để truy cập database, không dùng ORM.

Mọi thao tác ghi nhiều bảng (tạo đơn, hủy đơn...) chạy trong một
transaction: lỗi ở bất kỳ bước nào sẽ rollback toàn bộ.
"""

from __future__ import annotations

import csv
import io
import re
import secrets
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Iterable, Iterator, Optional, Sequence

from dao import (
    Category,
    CategoryDAO,
    DatabaseConfig,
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

from .security import hash_password, is_hashed, verify_password

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ROLES = ("admin", "user")
ORDER_STATUSES = ("pending", "paid", "cancelled")
STATUS_LABELS = {
    "pending": "Chờ xử lý",
    "paid": "Đã thanh toán",
    "cancelled": "Đã hủy",
}
# Chuyển trạng thái hợp lệ: hủy đơn sẽ hoàn lại tồn kho.
_ALLOWED_TRANSITIONS = {
    "pending": {"paid", "cancelled"},
    "paid": {"cancelled"},
    "cancelled": set(),
}

DEFAULT_ADMIN_EMAIL = "admin@eshop.local"
DEFAULT_ADMIN_PASSWORD = "admin123"


class ShopError(ValueError):
    """Lỗi nghiệp vụ, thông điệp hiển thị trực tiếp cho người dùng."""


@dataclass
class DashboardStats:
    total_users: int = 0
    total_categories: int = 0
    total_products: int = 0
    total_orders: int = 0
    pending_orders: int = 0
    paid_orders: int = 0
    cancelled_orders: int = 0
    revenue_paid: Decimal = Decimal("0")
    low_stock_products: list[Product] = field(default_factory=list)
    top_viewed_products: list[Product] = field(default_factory=list)
    recent_orders: list[Order] = field(default_factory=list)


@dataclass
class OrderDetail:
    order: Order
    items: list[OrderItem]
    total: Decimal
    customer_email: str = ""


def money(value) -> str:
    return f"{Decimal(str(value)):,.0f} VND".replace(",", ".")


class _Daos:
    """Gom 5 DAO dùng chung một kết nối/transaction."""

    def __init__(self, connection, placeholder: str) -> None:
        kwargs = {"placeholder": placeholder, "commit_on_write": False}
        self.users = UserDAO(connection, **kwargs)
        self.categories = CategoryDAO(connection, **kwargs)
        self.products = ProductDAO(connection, **kwargs)
        self.orders = OrderDAO(connection, **kwargs)
        self.items = OrderItemDAO(connection, **kwargs)


class ShopService:
    def __init__(
        self,
        connection=None,
        *,
        placeholder: str = "%s",
        config: Optional[DatabaseConfig] = None,
    ) -> None:
        """
        connection: truyền sẵn một kết nối (dùng khi test bằng sqlite3).
            Để trống thì mỗi thao tác tự mở kết nối MySQL theo cấu hình
            biến môi trường DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME.
        """
        self._connection = connection
        self._placeholder = placeholder
        self._config = config

    @contextmanager
    def _session(self) -> Iterator[_Daos]:
        if self._connection is not None:
            try:
                yield _Daos(self._connection, self._placeholder)
                self._connection.commit()
            except Exception:
                self._connection.rollback()
                raise
        else:
            with transaction(self._config) as conn:
                yield _Daos(conn, self._placeholder)

    # ---------- kiểm tra dữ liệu ----------

    @staticmethod
    def _validate_email(email: str) -> str:
        email = (email or "").strip().lower()
        if not EMAIL_RE.match(email):
            raise ShopError("Email không hợp lệ.")
        return email

    @staticmethod
    def _validate_password(password: str) -> str:
        if not password or len(password) < 6:
            raise ShopError("Mật khẩu phải có ít nhất 6 ký tự.")
        return password

    @staticmethod
    def _validate_role(role: str) -> str:
        role = (role or "user").strip().lower()
        if role not in ROLES:
            raise ShopError("Vai trò chỉ được là 'admin' hoặc 'user'.")
        return role

    @staticmethod
    def _require_text(value: str, label: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ShopError(f"{label} không được để trống.")
        return value

    @staticmethod
    def _validate_price(value) -> Decimal:
        try:
            price = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ShopError("Giá sản phẩm không hợp lệ.") from None
        if price < 0:
            raise ShopError("Giá sản phẩm không được âm.")
        return price

    @staticmethod
    def _validate_quantity(value, label: str = "Số lượng") -> int:
        try:
            quantity = int(value)
        except (TypeError, ValueError):
            raise ShopError(f"{label} phải là số nguyên.") from None
        if quantity < 0:
            raise ShopError(f"{label} không được âm.")
        return quantity

    # ---------- tài khoản ----------

    def ensure_default_admin(self) -> tuple[User, bool]:
        """Tạo tài khoản admin mặc định nếu hệ thống chưa có admin nào.

        Trả về (user, vừa_tạo_mới). Người dùng nên đổi mật khẩu ngay
        sau lần đăng nhập đầu tiên.
        """
        with self._session() as dao:
            admins = dao.users.find_by_role("admin")
            if admins:
                return admins[0], False
            existing = dao.users.find_by_email(DEFAULT_ADMIN_EMAIL)
            if existing is not None:
                existing.role = "admin"
                dao.users.update(existing)
                return existing, False
            admin = dao.users.insert(
                User(
                    email=DEFAULT_ADMIN_EMAIL,
                    password=hash_password(DEFAULT_ADMIN_PASSWORD),
                    role="admin",
                )
            )
            return admin, True

    def register(self, email: str, password: str, role: str = "user") -> User:
        email = self._validate_email(email)
        self._validate_password(password)
        role = self._validate_role(role)
        with self._session() as dao:
            if dao.users.find_by_email(email) is not None:
                raise ShopError("Email này đã được đăng ký.")
            return dao.users.insert(
                User(email=email, password=hash_password(password), role=role)
            )

    def authenticate(self, email: str, password: str) -> Optional[User]:
        email = (email or "").strip().lower()
        with self._session() as dao:
            user = dao.users.find_by_email(email)
            if user is None or not verify_password(password or "", user.password):
                return None
            if not is_hashed(user.password):
                # Mật khẩu cũ lưu dạng rõ: nâng cấp lên bản băm ngay.
                user.password = hash_password(password)
                dao.users.update(user)
            return user

    def change_password(self, user_id: int, old_password: str, new_password: str) -> None:
        self._validate_password(new_password)
        with self._session() as dao:
            user = dao.users.find_by_id(user_id)
            if user is None:
                raise ShopError("Không tìm thấy người dùng.")
            if not verify_password(old_password or "", user.password):
                raise ShopError("Mật khẩu hiện tại không đúng.")
            user.password = hash_password(new_password)
            dao.users.update(user)

    def list_users(self, keyword: str = "") -> list[User]:
        with self._session() as dao:
            users = dao.users.find_all()
        keyword = (keyword or "").strip().lower()
        if keyword:
            users = [u for u in users if keyword in u.email.lower()]
        return users

    def update_user(
        self,
        user_id: int,
        email: str,
        role: str,
        new_password: str = "",
    ) -> User:
        email = self._validate_email(email)
        role = self._validate_role(role)
        if new_password:
            self._validate_password(new_password)
        with self._session() as dao:
            user = dao.users.find_by_id(user_id)
            if user is None:
                raise ShopError("Không tìm thấy người dùng.")
            other = dao.users.find_by_email(email)
            if other is not None and other.id != user_id:
                raise ShopError("Email này đã được người khác sử dụng.")
            if user.role == "admin" and role != "admin":
                admins = dao.users.find_by_role("admin")
                if len(admins) <= 1:
                    raise ShopError("Không thể hạ quyền admin duy nhất của hệ thống.")
            user.email = email
            user.role = role
            if new_password:
                user.password = hash_password(new_password)
            dao.users.update(user)
            return user

    def delete_user(self, user_id: int) -> None:
        with self._session() as dao:
            user = dao.users.find_by_id(user_id)
            if user is None:
                raise ShopError("Không tìm thấy người dùng.")
            if user.role == "admin" and len(dao.users.find_by_role("admin")) <= 1:
                raise ShopError("Không thể xóa admin duy nhất của hệ thống.")
            dao.users.delete(user_id)

    # ---------- danh mục ----------

    def list_categories(self, keyword: str = "") -> list[Category]:
        with self._session() as dao:
            if keyword.strip():
                return dao.categories.search_by_name(keyword.strip())
            return dao.categories.find_all()

    def create_category(self, name: str, thumbnail: str = "") -> Category:
        name = self._require_text(name, "Tên danh mục")
        with self._session() as dao:
            if dao.categories.find_by_name(name) is not None:
                raise ShopError("Danh mục này đã tồn tại.")
            return dao.categories.insert(
                Category(name=name, thumbnail=thumbnail.strip() or None)
            )

    def update_category(self, category_id: int, name: str, thumbnail: str = "") -> Category:
        name = self._require_text(name, "Tên danh mục")
        with self._session() as dao:
            category = dao.categories.find_by_id(category_id)
            if category is None:
                raise ShopError("Không tìm thấy danh mục.")
            other = dao.categories.find_by_name(name)
            if other is not None and other.id != category_id:
                raise ShopError("Danh mục này đã tồn tại.")
            category.name = name
            category.thumbnail = thumbnail.strip() or None
            dao.categories.update(category)
            return category

    def delete_category(self, category_id: int) -> None:
        """Xóa danh mục sẽ xóa luôn sản phẩm thuộc về nó (CASCADE)."""
        with self._session() as dao:
            if dao.categories.find_by_id(category_id) is None:
                raise ShopError("Không tìm thấy danh mục.")
            dao.categories.delete(category_id)

    # ---------- sản phẩm ----------

    def list_products(
        self, keyword: str = "", category_id: Optional[int] = None
    ) -> list[Product]:
        with self._session() as dao:
            if category_id is not None:
                products = dao.products.find_by_category(category_id)
            elif keyword.strip():
                products = dao.products.search_by_name(keyword.strip())
            else:
                products = dao.products.find_all()
        keyword = (keyword or "").strip().lower()
        if keyword and category_id is not None:
            products = [p for p in products if keyword in p.name.lower()]
        return products

    def get_product(self, product_id: int, *, count_view: bool = False) -> Product:
        with self._session() as dao:
            if count_view:
                dao.products.increment_view(product_id)
            product = dao.products.find_by_id(product_id)
            if product is None:
                raise ShopError("Không tìm thấy sản phẩm.")
            return product

    def create_product(
        self,
        name: str,
        category_id: int,
        price,
        quantity,
        description: str = "",
    ) -> Product:
        name = self._require_text(name, "Tên sản phẩm")
        price = self._validate_price(price)
        quantity = self._validate_quantity(quantity, "Số lượng tồn kho")
        with self._session() as dao:
            if dao.categories.find_by_id(category_id) is None:
                raise ShopError("Danh mục không tồn tại, hãy chọn lại.")
            return dao.products.insert(
                Product(
                    name=name,
                    category_id=category_id,
                    price=price,
                    quantity=quantity,
                    description=description.strip() or None,
                )
            )

    def update_product(
        self,
        product_id: int,
        name: str,
        category_id: int,
        price,
        quantity,
        description: str = "",
    ) -> Product:
        name = self._require_text(name, "Tên sản phẩm")
        price = self._validate_price(price)
        quantity = self._validate_quantity(quantity, "Số lượng tồn kho")
        with self._session() as dao:
            product = dao.products.find_by_id(product_id)
            if product is None:
                raise ShopError("Không tìm thấy sản phẩm.")
            if dao.categories.find_by_id(category_id) is None:
                raise ShopError("Danh mục không tồn tại, hãy chọn lại.")
            product.name = name
            product.category_id = category_id
            product.price = price
            product.quantity = quantity
            product.description = description.strip() or None
            dao.products.update(product)
            return product

    def delete_product(self, product_id: int) -> None:
        with self._session() as dao:
            if dao.products.find_by_id(product_id) is None:
                raise ShopError("Không tìm thấy sản phẩm.")
            dao.products.delete(product_id)

    # ---------- đơn hàng ----------

    @staticmethod
    def _generate_order_code() -> str:
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        return f"ORD-{stamp}-{secrets.token_hex(2).upper()}"

    def create_order(
        self,
        user_id: int,
        items: Iterable[tuple[int, int]],
        status: str = "pending",
    ) -> OrderDetail:
        """Tạo đơn từ giỏ hàng [(product_id, số lượng), ...] và trừ tồn kho."""
        if status not in ORDER_STATUSES or status == "cancelled":
            raise ShopError("Trạng thái đơn ban đầu chỉ được là pending hoặc paid.")
        merged: dict[int, int] = {}
        for product_id, quantity in items:
            quantity = self._validate_quantity(quantity)
            if quantity == 0:
                raise ShopError("Số lượng mua phải lớn hơn 0.")
            merged[int(product_id)] = merged.get(int(product_id), 0) + quantity
        if not merged:
            raise ShopError("Giỏ hàng đang trống, hãy thêm sản phẩm trước.")

        with self._session() as dao:
            customer = dao.users.find_by_id(user_id)
            if customer is None:
                raise ShopError("Khách hàng không tồn tại, hãy chọn lại.")
            products: dict[int, Product] = {}
            for product_id, quantity in merged.items():
                product = dao.products.find_by_id(product_id)
                if product is None:
                    raise ShopError(f"Sản phẩm #{product_id} không tồn tại.")
                if product.quantity < quantity:
                    raise ShopError(
                        f"Sản phẩm '{product.name}' chỉ còn {product.quantity} "
                        f"trong kho, không đủ {quantity}."
                    )
                products[product_id] = product

            order = dao.orders.insert(
                Order(code=self._generate_order_code(), status=status, user_id=user_id)
            )
            saved_items: list[OrderItem] = []
            total = Decimal("0")
            for product_id, quantity in merged.items():
                product = products[product_id]
                saved_items.append(
                    dao.items.insert(
                        OrderItem(
                            order_id=order.id,
                            product_id=product_id,
                            quantity=quantity,
                            price=product.price,
                        )
                    )
                )
                product.quantity -= quantity
                dao.products.update(product)
                total += Decimal(quantity) * Decimal(str(product.price))
            return OrderDetail(
                order=order, items=saved_items, total=total,
                customer_email=customer.email,
            )

    def list_orders(
        self,
        *,
        user_id: Optional[int] = None,
        status: Optional[str] = None,
        keyword: str = "",
    ) -> list[OrderDetail]:
        with self._session() as dao:
            if status:
                orders = dao.orders.find_by_status(status)
            elif user_id is not None:
                orders = dao.orders.find_by_user(user_id)
            else:
                orders = dao.orders.find_all()
            if user_id is not None and status:
                orders = [o for o in orders if o.user_id == user_id]
            keyword = (keyword or "").strip().lower()
            if keyword:
                orders = [o for o in orders if keyword in o.code.lower()]
            details = []
            for order in orders:
                customer = dao.users.find_by_id(order.user_id)
                details.append(
                    OrderDetail(
                        order=order,
                        items=dao.items.find_by_order(order.id),
                        total=dao.items.total_amount_by_order(order.id),
                        customer_email=customer.email if customer else "",
                    )
                )
            return details

    def get_order_detail(self, order_id: int) -> OrderDetail:
        with self._session() as dao:
            order = dao.orders.find_by_id(order_id)
            if order is None:
                raise ShopError("Không tìm thấy đơn hàng.")
            customer = dao.users.find_by_id(order.user_id)
            return OrderDetail(
                order=order,
                items=dao.items.find_by_order(order.id),
                total=dao.items.total_amount_by_order(order.id),
                customer_email=customer.email if customer else "",
            )

    def update_order_status(self, order_id: int, new_status: str) -> OrderDetail:
        if new_status not in ORDER_STATUSES:
            raise ShopError("Trạng thái đơn không hợp lệ.")
        with self._session() as dao:
            order = dao.orders.find_by_id(order_id)
            if order is None:
                raise ShopError("Không tìm thấy đơn hàng.")
            current = order.status or "pending"
            if new_status == current:
                raise ShopError(
                    f"Đơn hàng đã ở trạng thái '{STATUS_LABELS[current]}'."
                )
            if new_status not in _ALLOWED_TRANSITIONS.get(current, set()):
                raise ShopError(
                    f"Không thể chuyển đơn từ '{STATUS_LABELS[current]}' "
                    f"sang '{STATUS_LABELS[new_status]}'."
                )
            if new_status == "cancelled":
                # Hoàn lại tồn kho cho từng sản phẩm trong đơn.
                for item in dao.items.find_by_order(order.id):
                    product = dao.products.find_by_id(item.product_id)
                    if product is not None:
                        product.quantity += item.quantity
                        dao.products.update(product)
            dao.orders.update_status(order.id, new_status)
            order.status = new_status
            customer = dao.users.find_by_id(order.user_id)
            return OrderDetail(
                order=order,
                items=dao.items.find_by_order(order.id),
                total=dao.items.total_amount_by_order(order.id),
                customer_email=customer.email if customer else "",
            )

    def delete_order(self, order_id: int) -> None:
        """Xóa hẳn đơn hàng; đơn chưa hủy sẽ được hoàn tồn kho trước."""
        with self._session() as dao:
            order = dao.orders.find_by_id(order_id)
            if order is None:
                raise ShopError("Không tìm thấy đơn hàng.")
            if (order.status or "pending") != "cancelled":
                for item in dao.items.find_by_order(order.id):
                    product = dao.products.find_by_id(item.product_id)
                    if product is not None:
                        product.quantity += item.quantity
                        dao.products.update(product)
            dao.orders.delete(order_id)

    # ---------- tổng quan, dữ liệu mẫu, báo cáo ----------

    def dashboard(self) -> DashboardStats:
        with self._session() as dao:
            users = dao.users.find_all()
            categories = dao.categories.find_all()
            products = dao.products.find_all()
            orders = dao.orders.find_all()
            revenue = Decimal("0")
            for order in orders:
                if order.status == "paid":
                    revenue += dao.items.total_amount_by_order(order.id)
            return DashboardStats(
                total_users=len(users),
                total_categories=len(categories),
                total_products=len(products),
                total_orders=len(orders),
                pending_orders=sum(1 for o in orders if o.status == "pending"),
                paid_orders=sum(1 for o in orders if o.status == "paid"),
                cancelled_orders=sum(1 for o in orders if o.status == "cancelled"),
                revenue_paid=revenue,
                low_stock_products=sorted(
                    (p for p in products if p.quantity <= 5),
                    key=lambda p: p.quantity,
                )[:10],
                top_viewed_products=dao.products.find_most_viewed(5),
                recent_orders=orders[:5],
            )

    def seed_demo_data(self) -> bool:
        """Tạo dữ liệu mẫu nếu chưa có sản phẩm nào. Trả về True nếu đã tạo."""
        if self.list_products():
            return False
        phone = self.create_category("Điện thoại")
        laptop = self.create_category("Laptop")
        accessory = self.create_category("Phụ kiện")
        iphone = self.create_product(
            "iPhone 15", phone.id, Decimal("22990000"), 10, "Bản 128GB"
        )
        self.create_product(
            "Samsung Galaxy S24", phone.id, Decimal("18990000"), 8, "Bản 256GB"
        )
        self.create_product(
            "MacBook Air M3", laptop.id, Decimal("27990000"), 5, "RAM 16GB, SSD 512GB"
        )
        self.create_product(
            "Chuột không dây Logitech", accessory.id, Decimal("399000"), 50,
            "Kết nối Bluetooth",
        )
        self.create_product(
            "Bàn phím cơ AKKO", accessory.id, Decimal("1290000"), 3, "Switch linear"
        )
        try:
            customer = self.register("khachhang@example.com", "khach123", "user")
        except ShopError:
            customer = next(
                u for u in self.list_users() if u.email == "khachhang@example.com"
            )
        detail = self.create_order(customer.id, [(iphone.id, 1)])
        self.update_order_status(detail.order.id, "paid")
        return True

    def invoice_text(self, order_id: int) -> str:
        detail = self.get_order_detail(order_id)
        order = detail.order
        with self._session() as dao:
            product_names = {
                p.id: p.name for p in dao.products.find_all()
            }
        lines = [
            "=" * 60,
            "HÓA ĐƠN BÁN HÀNG - e_shop",
            "=" * 60,
            f"Mã đơn:      {order.code}",
            f"Khách hàng:  {detail.customer_email}",
            f"Trạng thái:  {STATUS_LABELS.get(order.status or 'pending', order.status)}",
            f"Ngày tạo:    {order.created_at}",
            "-" * 60,
        ]
        for item in detail.items:
            name = product_names.get(item.product_id, f"Sản phẩm #{item.product_id}")
            lines.append(
                f"- {name}: {item.quantity} x {money(item.price)} "
                f"= {money(item.subtotal)}"
            )
        lines += [
            "-" * 60,
            f"TỔNG TIỀN: {money(detail.total)}",
            "=" * 60,
            "Cảm ơn quý khách đã mua hàng!",
        ]
        return "\n".join(lines) + "\n"

    def report_text(self) -> str:
        stats = self.dashboard()
        lines = [
            "=" * 60,
            "BÁO CÁO TỔNG QUAN - e_shop",
            f"Thời gian xuất: {datetime.now():%d/%m/%Y %H:%M:%S}",
            "=" * 60,
            f"Người dùng:        {stats.total_users}",
            f"Danh mục:          {stats.total_categories}",
            f"Sản phẩm:          {stats.total_products}",
            f"Đơn hàng:          {stats.total_orders} "
            f"(chờ xử lý {stats.pending_orders}, đã thanh toán "
            f"{stats.paid_orders}, đã hủy {stats.cancelled_orders})",
            f"Doanh thu đã thu:  {money(stats.revenue_paid)}",
            "",
            "Sản phẩm sắp hết hàng (tồn kho <= 5):",
        ]
        if stats.low_stock_products:
            lines += [
                f"  - {p.name}: còn {p.quantity}" for p in stats.low_stock_products
            ]
        else:
            lines.append("  - Không có")
        lines += ["", "Sản phẩm được xem nhiều nhất:"]
        if stats.top_viewed_products:
            lines += [
                f"  - {p.name}: {p.view} lượt xem"
                for p in stats.top_viewed_products
            ]
        else:
            lines.append("  - Không có")
        lines += ["", "Đơn hàng gần đây:"]
        if stats.recent_orders:
            lines += [
                f"  - {o.code}: {STATUS_LABELS.get(o.status or 'pending', o.status)}"
                for o in stats.recent_orders
            ]
        else:
            lines.append("  - Không có")
        return "\n".join(lines) + "\n"

    def products_csv(self) -> str:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            ["id", "ten_san_pham", "danh_muc_id", "gia", "ton_kho",
             "luot_xem", "mo_ta", "ngay_tao"]
        )
        for p in self.list_products():
            writer.writerow(
                [p.id, p.name, p.category_id, str(p.price), p.quantity,
                 p.view, p.description or "", p.created_at or ""]
            )
        return buffer.getvalue()

    def orders_csv(self) -> str:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            ["id", "ma_don", "khach_hang", "trang_thai", "tong_tien", "ngay_tao"]
        )
        for detail in self.list_orders():
            order = detail.order
            writer.writerow(
                [order.id, order.code, detail.customer_email, order.status,
                 str(detail.total), order.created_at or ""]
            )
        return buffer.getvalue()
