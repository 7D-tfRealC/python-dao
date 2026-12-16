"""Test phần trình bày và ghi file kết quả của main.py (không cần MySQL)."""

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import main as demo_main
from dao import Product


class OutputTestCase(unittest.TestCase):
    def test_money_formatting(self):
        self.assertEqual(demo_main.money(Decimal("22990000")), "22.990.000 VND")
        self.assertEqual(demo_main.money(0), "0 VND")

    def test_product_formatting_is_readable(self):
        text = demo_main.fmt_product(
            Product(id=2, name="iPhone 15", price=Decimal("22990000"),
                    quantity=10, category_id=2)
        )
        self.assertIn("iPhone 15", text)
        self.assertIn("22.990.000 VND", text)
        self.assertNotIn("Decimal(", text)

    def test_write_to_file_utf8_sig(self):
        out = demo_main.Output()
        out.section("KẾT QUẢ")
        out.emit("Tổng tiền đơn hàng: 45.980.000 VND")
        with tempfile.TemporaryDirectory() as tmp:
            path = out.write_to(Path(tmp) / "ket_qua_demo.txt")
            raw = path.read_bytes()
            # BOM giúp Notepad trên Windows hiển thị đúng tiếng Việt.
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            text = raw.decode("utf-8-sig")
            self.assertIn("KẾT QUẢ", text)
            self.assertIn("45.980.000 VND", text)


if __name__ == "__main__":
    unittest.main()
