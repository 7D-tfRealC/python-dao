"""Test tầng Web bằng sqlite3 trong bộ nhớ, không cần mở cổng HTTP."""

import re
import sqlite3
import unittest
from decimal import Decimal

from services import ShopService
from tests.test_shop_service import SCHEMA
from web_app import WebApp

sqlite3.register_adapter(Decimal, str)


class WebAppTest(unittest.TestCase):
    def setUp(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        self.service = ShopService(conn, placeholder="?")
        self.service.ensure_default_admin()
        self.service.seed_demo_data()
        self.app = WebApp(lambda: self.service)
        self.cookies = {}

    def call(self, method, path, form=None):
        response = self.app.handle(method, path, form or {}, self.cookies)
        for name, value in response.headers:
            if name == "Set-Cookie":
                pair = value.split(";", 1)[0]
                key, _, val = pair.partition("=")
                self.cookies[key] = val
        return response

    def csrf(self, path="/"):
        body = self.call("GET", path).body.decode("utf-8")
        match = re.search(r'name="csrf" value="([^"]+)"', body)
        self.assertIsNotNone(match, f"Không thấy CSRF token ở {path}")
        return match.group(1)

    def login_admin(self):
        token = self.csrf("/login")
        response = self.call("POST", "/login", {
            "csrf": token, "email": "admin@eshop.local", "password": "admin123",
        })
        self.assertEqual(response.status, 303)
        self.assertEqual(dict(response.headers).get("Location"), "/admin")

    def test_home_lists_products(self):
        response = self.call("GET", "/")
        self.assertEqual(response.status, 200)
        body = response.body.decode("utf-8")
        self.assertIn("iPhone 15", body)
        self.assertIn("22.990.000 VND", body)

    def test_post_without_csrf_is_rejected(self):
        response = self.call("POST", "/cart/add", {"product_id": "1"})
        self.assertEqual(response.status, 400)

    def test_admin_login_and_dashboard(self):
        self.login_admin()
        response = self.call("GET", "/admin")
        self.assertEqual(response.status, 200)
        self.assertIn("Tổng quan quản trị", response.body.decode("utf-8"))

    def test_customer_cannot_open_admin(self):
        token = self.csrf("/register")
        self.call("POST", "/register", {
            "csrf": token, "email": "khach2@example.com", "password": "khach123",
        })
        response = self.call("GET", "/admin")
        self.assertEqual(response.status, 403)

    def test_cart_checkout_creates_order(self):
        self.login_admin()
        token = self.csrf("/")
        self.call("POST", "/cart/add",
                  {"csrf": token, "product_id": "1", "quantity": "2"})
        cart = self.call("GET", "/cart").body.decode("utf-8")
        self.assertIn("45.980.000 VND", cart)
        token = self.csrf("/cart")
        before = len(self.service.list_orders())
        response = self.call("POST", "/checkout", {"csrf": token})
        self.assertEqual(response.status, 303)
        self.assertTrue(dict(response.headers)["Location"].startswith("/order?id="))
        self.assertEqual(len(self.service.list_orders()), before + 1)
        product = self.service.get_product(1)
        self.assertEqual(product.quantity, 7)  # 10 - 1 (đơn mẫu) - 2

    def test_wrong_password_stays_on_login(self):
        token = self.csrf("/login")
        response = self.call("POST", "/login", {
            "csrf": token, "email": "admin@eshop.local", "password": "sai",
        })
        self.assertEqual(dict(response.headers).get("Location"), "/login")


if __name__ == "__main__":
    unittest.main()
