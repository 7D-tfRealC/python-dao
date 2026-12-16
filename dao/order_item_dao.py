"""DAO cho bảng order_items."""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from .base import BaseDAO
from .models import OrderItem


class OrderItemDAO(BaseDAO):
    TABLE = "order_items"
    COLUMNS = ("quantity", "price", "order_id", "product_id")

    @staticmethod
    def _from_row(row: dict) -> OrderItem:
        return OrderItem(
            id=row["id"],
            quantity=row["quantity"],
            price=Decimal(str(row["price"])),
            order_id=row["order_id"],
            product_id=row["product_id"],
        )

    @staticmethod
    def _values(item: OrderItem) -> tuple:
        return (item.quantity, item.price, item.order_id, item.product_id)

    def insert(self, item: OrderItem) -> OrderItem:
        if item.id is not None:
            raise ValueError("OrderItem đã có id, hãy dùng update().")
        new_id = self._insert(self.TABLE, self.COLUMNS, self._values(item))
        return self._refresh(item, self.find_by_id(new_id))

    def find_by_id(self, item_id: int) -> Optional[OrderItem]:
        return self._find_by_id(self.TABLE, item_id, self._from_row)

    def find_all(
        self, *, limit: Optional[int] = None, offset: int = 0
    ) -> list[OrderItem]:
        return self._find_all(self.TABLE, self._from_row, limit=limit, offset=offset)

    def update(self, item: OrderItem) -> bool:
        return self._update_by_id(
            self.TABLE,
            self.COLUMNS,
            self._values(item),
            self._require_id(item, "update"),
        )

    def delete(self, item_id: int) -> bool:
        return self._delete_by_id(self.TABLE, item_id)

    # ----- truy vấn riêng -----

    def find_by_order(self, order_id: int) -> list[OrderItem]:
        return self._find_where(
            self.TABLE, "`order_id` = {ph}", (order_id,), self._from_row
        )

    def find_by_product(self, product_id: int) -> list[OrderItem]:
        return self._find_where(
            self.TABLE, "`product_id` = {ph}", (product_id,), self._from_row
        )

    def total_amount_by_order(self, order_id: int) -> Decimal:
        """Tổng tiền của một đơn: SUM(quantity * price). Đơn trống trả về 0."""
        sql = (
            "SELECT COALESCE(SUM(`quantity` * `price`), 0) AS total "
            f"FROM `order_items` WHERE `order_id` = {self.placeholder}"
        )
        row = self._fetch_one(sql, (order_id,))
        return Decimal(str(row["total"])) if row else Decimal("0")
