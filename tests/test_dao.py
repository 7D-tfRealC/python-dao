"""Test DAO bằng sqlite3 trong bộ nhớ (không cần MySQL).

DAO nhận placeholder="?" cho sqlite3 thay vì "%s" của MySQL,
toàn bộ câu SQL còn lại giữ nguyên. Chạy:

    python -m unittest discover -s tests -v
"""

import sqlite3
import unittest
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
)

# MySQL driver nhận Decimal trực tiếp, sqlite3 thì cần adapter này.
sqlite3.register_adapter(Decimal, str)

SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(50) NOT NULL,
    password VARCHAR(45) NOT NULL,
    role VARCHAR(45) DEFAULT 'user'
);
CREATE TABLE categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(128) NOT NULL,
    thumbnail VARCHAR(1024)
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code VARCHAR(1028) NOT NULL,
    status VARCHAR(1028),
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


class DaoTestCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

        self.users = UserDAO(self.conn, placeholder="?")
        self.categories = CategoryDAO(self.conn, placeholder="?")
        self.products = ProductDAO(self.conn, placeholder="?")
        self.orders = OrderDAO(self.conn, placeholder="?")
        self.items = OrderItemDAO(self.conn, placeholder="?")

        self.category = self.categories.insert(Category(name="Điện thoại"))
        self.product = self.products.insert(
            Product(
                name="iPhone 15",
                price=Decimal("22990000"),
                quantity=10,
                category_id=self.category.id,
            )
        )
        self.user = self.users.insert(
            User(email="a@example.com", password="hashed")
        )
        self.order = self.orders.insert(
            Order(code="ORD-1", status="pending", user_id=self.user.id)
        )
        self.item = self.items.insert(
            OrderItem(
                order_id=self.order.id,
                product_id=self.product.id,
                quantity=2,
                price=self.product.price,
            )
        )

    def tearDown(self):
        self.conn.close()

    def test_insert_assigns_id_and_defaults(self):
        self.assertIsNotNone(self.user.id)
        self.assertEqual(self.user.role, "user")
        self.assertIsNotNone(self.product.created_at)
        self.assertEqual(self.product.price, Decimal("22990000"))

    def test_find_by_id_and_missing(self):
        self.assertEqual(self.users.find_by_id(self.user.id).email, "a@example.com")
        self.assertIsNone(self.users.find_by_id(999999))

    def test_domain_queries(self):
        self.assertEqual(self.users.find_by_email("a@example.com").id, self.user.id)
        self.assertEqual(len(self.users.find_by_role("user")), 1)
        self.assertEqual(self.categories.find_by_name("Điện thoại").id, self.category.id)
        self.assertEqual(len(self.categories.search_by_name("Điện")), 1)
        self.assertEqual(len(self.products.find_by_category(self.category.id)), 1)
        self.assertEqual(len(self.products.search_by_name("iPhone")), 1)
        self.assertEqual(self.orders.find_by_code("ORD-1").id, self.order.id)
        self.assertEqual(len(self.orders.find_by_user(self.user.id)), 1)
        self.assertEqual(len(self.orders.find_by_status("pending")), 1)
        self.assertEqual(len(self.items.find_by_order(self.order.id)), 1)
        self.assertEqual(len(self.items.find_by_product(self.product.id)), 1)

    def test_update_and_increment_view(self):
        self.product.price = Decimal("19990000")
        self.assertTrue(self.products.update(self.product))
        self.assertEqual(
            self.products.find_by_id(self.product.id).price, Decimal("19990000")
        )

        self.assertTrue(self.products.increment_view(self.product.id))
        self.assertTrue(self.products.increment_view(self.product.id))
        self.assertEqual(self.products.find_by_id(self.product.id).view, 2)
        self.assertEqual(self.products.find_most_viewed(1)[0].id, self.product.id)

        self.assertTrue(self.orders.update_status(self.order.id, "paid"))
        self.assertEqual(self.orders.find_by_id(self.order.id).status, "paid")

    def test_total_amount(self):
        self.assertEqual(
            self.items.total_amount_by_order(self.order.id), Decimal("45980000")
        )
        self.assertEqual(self.items.total_amount_by_order(999999), Decimal("0"))

    def test_pagination(self):
        for i in range(3):
            self.categories.insert(Category(name=f"Danh mục {i}"))
        page = self.categories.find_all(limit=2, offset=2)
        self.assertEqual(len(page), 2)
        with self.assertRaises(ValueError):
            self.categories.find_all(limit=-1)

    def test_delete_and_cascade(self):
        self.assertTrue(self.orders.delete(self.order.id))
        self.assertIsNone(self.items.find_by_id(self.item.id))  # CASCADE
        self.assertFalse(self.orders.delete(self.order.id))

        self.assertTrue(self.categories.delete(self.category.id))
        self.assertIsNone(self.products.find_by_id(self.product.id))  # CASCADE

    def test_insert_with_id_rejected(self):
        with self.assertRaises(ValueError):
            self.users.insert(User(id=1, email="b@example.com", password="x"))


if __name__ == "__main__":
    unittest.main()
