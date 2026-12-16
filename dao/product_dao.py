"""DAO cho bảng products."""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from .base import BaseDAO
from .models import Product


class ProductDAO(BaseDAO):
    TABLE = "products"
    # created_at do DB tự sinh (DEFAULT CURRENT_TIMESTAMP) nên không insert.
    COLUMNS = ("name", "description", "price", "quantity", "view", "category_id")

    @staticmethod
    def _from_row(row: dict) -> Product:
        return Product(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            price=Decimal(str(row["price"])),
            quantity=row["quantity"],
            view=row["view"],
            category_id=row["category_id"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _values(product: Product) -> tuple:
        return (
            product.name,
            product.description,
            product.price,
            product.quantity,
            product.view,
            product.category_id,
        )

    def insert(self, product: Product) -> Product:
        if product.id is not None:
            raise ValueError("Product đã có id, hãy dùng update().")
        new_id = self._insert(self.TABLE, self.COLUMNS, self._values(product))
        return self._refresh(product, self.find_by_id(new_id))

    def find_by_id(self, product_id: int) -> Optional[Product]:
        return self._find_by_id(self.TABLE, product_id, self._from_row)

    def find_all(
        self, *, limit: Optional[int] = None, offset: int = 0
    ) -> list[Product]:
        return self._find_all(self.TABLE, self._from_row, limit=limit, offset=offset)

    def update(self, product: Product) -> bool:
        return self._update_by_id(
            self.TABLE,
            self.COLUMNS,
            self._values(product),
            self._require_id(product, "update"),
        )

    def delete(self, product_id: int) -> bool:
        return self._delete_by_id(self.TABLE, product_id)

    # ----- truy vấn riêng -----

    def find_by_category(self, category_id: int) -> list[Product]:
        return self._find_where(
            self.TABLE, "`category_id` = {ph}", (category_id,), self._from_row
        )

    def search_by_name(self, keyword: str) -> list[Product]:
        return self._find_where(
            self.TABLE, "`name` LIKE {ph}", (f"%{keyword}%",), self._from_row
        )

    def find_most_viewed(self, limit: int = 10) -> list[Product]:
        return self._find_all(
            self.TABLE, self._from_row, order_by="view", descending=True, limit=limit
        )

    def increment_view(self, product_id: int) -> bool:
        """Tăng lượt xem lên 1 ngay trong SQL, tránh đọc-rồi-ghi bị đua dữ liệu."""
        sql = (
            f"UPDATE `products` SET `view` = `view` + 1 "
            f"WHERE `id` = {self.placeholder}"
        )
        rowcount, _ = self._write(sql, (product_id,))
        return rowcount > 0
