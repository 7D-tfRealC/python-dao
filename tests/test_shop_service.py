"""Test tầng nghiệp vụ bằng sqlite3 trong bộ nhớ (không cần MySQL)."""

import sqlite3
import unittest
from decimal import Decimal

from services import ShopError, ShopService
from services.security import hash_password, is_hashed, verify_password

sqlite3.register_adapter(Decimal, str)

SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(50) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    role VARCHAR(45) DEFAULT 'user'
);
CREATE TABLE categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(128) NOT NULL,
    thumbnail VARCHAR(1024)
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code VARCHAR(64) NOT NULL UNIQUE,
    status VARCHAR(32) DEFAULT 'pending',
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(128) NOT NULL,
    description TEXT,
    price DECIMAL(10,0) NOT NULL DEFAULT 0,
    quantity INTEGER NOT NULL DEFAULT 0,
    view INTEGER NOT NULL DEFAULT 0,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quantity INTEGER NOT NULL DEFAULT 1,
    price DECIMAL(10,0) NOT NULL DEFAULT 0,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE
);
"""


class ShopServiceTestCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self.service = ShopService(self.conn, placeholder="?")

    def tearDown(self):
        self.conn.close()

    def test_password_hashing(self):
        stored = hash_password("matkhau123")
        self.assertTrue(is_hashed(stored))
        self.assertNotIn("matkhau123", stored)
        self.assertTrue(verify_password("matkhau123", stored))
        self.assertFalse(verify_password("sai-mat-khau", stored))

    def test_default_admin_and_login(self):
        admin, created = self.service.ensure_default_admin()
        self.assertTrue(created)
        self.assertEqual(admin.role, "admin")
        _, created_again = self.service.ensure_default_admin()
        self.assertFalse(created_again)
        self.assertIsNotNone(
            self.service.authenticate("admin@eshop.local", "admin123")
        )
        self.assertIsNone(self.service.authenticate("admin@eshop.local", "sai"))

    def test_register_validation_and_duplicate_email(self):
        self.service.register("a@example.com", "123456")
        with self.assertRaises(ShopError):
            self.service.register("a@example.com", "123456")
        with self.assertRaises(ShopError):
            self.service.register("khong-phai-email", "123456")
        with self.assertRaises(ShopError):
            self.service.register("b@example.com", "123")

    def test_category_and_product_crud(self):
        category = self.service.create_category("Điện thoại")
        with self.assertRaises(ShopError):
            self.service.create_category("Điện thoại")
        product = self.service.create_product(
            "iPhone 15", category.id, Decimal("22990000"), 10
        )
        self.assertEqual(len(self.service.list_products(keyword="iPhone")), 1)
        self.assertEqual(
            len(self.service.list_products(category_id=category.id)), 1
        )
        updated = self.service.update_product(
            product.id, "iPhone 15 Pro", category.id, Decimal("25990000"), 7
        )
        self.assertEqual(updated.quantity, 7)
        with self.assertRaises(ShopError):
            self.service.create_product("Lỗi", 999999, Decimal("1"), 1)
        with self.assertRaises(ShopError):
            self.service.create_product("Lỗi", category.id, Decimal("-1"), 1)

    def test_create_order_decrements_stock_and_cancel_restores(self):
        self.service.ensure_default_admin()
        customer = self.service.register("khach@example.com", "123456")
        category = self.service.create_category("Điện thoại")
        product = self.service.create_product(
            "iPhone 15", category.id, Decimal("10000000"), 5
        )
        detail = self.service.create_order(customer.id, [(product.id, 2)])
        self.assertEqual(detail.total, Decimal("20000000"))
        self.assertEqual(self.service.get_product(product.id).quantity, 3)

        with self.assertRaises(ShopError):
            self.service.create_order(customer.id, [(product.id, 99)])
        # Đơn lỗi không được trừ tồn kho.
        self.assertEqual(self.service.get_product(product.id).quantity, 3)

        paid = self.service.update_order_status(detail.order.id, "paid")
        self.assertEqual(paid.order.status, "paid")
        with self.assertRaises(ShopError):
            self.service.update_order_status(detail.order.id, "pending")

        cancelled = self.service.update_order_status(detail.order.id, "cancelled")
        self.assertEqual(cancelled.order.status, "cancelled")
        self.assertEqual(self.service.get_product(product.id).quantity, 5)
        with self.assertRaises(ShopError):
            self.service.update_order_status(detail.order.id, "paid")

    def test_dashboard_seed_and_exports(self):
        self.assertTrue(self.service.seed_demo_data())
        self.assertFalse(self.service.seed_demo_data())
        stats = self.service.dashboard()
        self.assertGreaterEqual(stats.total_products, 5)
        self.assertEqual(stats.paid_orders, 1)
        self.assertEqual(stats.revenue_paid, Decimal("22990000"))

        orders = self.service.list_orders(status="paid")
        invoice = self.service.invoice_text(orders[0].order.id)
        self.assertIn("HÓA ĐƠN BÁN HÀNG", invoice)
        self.assertIn("22.990.000 VND", invoice)

        report = self.service.report_text()
        self.assertIn("BÁO CÁO TỔNG QUAN", report)
        self.assertIn("ten_san_pham", self.service.products_csv())
        self.assertIn("ma_don", self.service.orders_csv())

    def test_cannot_delete_last_admin(self):
        admin, _ = self.service.ensure_default_admin()
        with self.assertRaises(ShopError):
            self.service.delete_user(admin.id)
        with self.assertRaises(ShopError):
            self.service.update_user(admin.id, admin.email, "user")


if __name__ == "__main__":
    unittest.main()
