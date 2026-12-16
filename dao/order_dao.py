"""DAO cho bảng orders."""

from __future__ import annotations

from typing import Optional

from .base import BaseDAO
from .models import Order


class OrderDAO(BaseDAO):
    TABLE = "orders"
    # created_at do DB tự sinh nên không insert.
    COLUMNS = ("code", "status", "user_id")

    @staticmethod
    def _from_row(row: dict) -> Order:
        return Order(
            id=row["id"],
            code=row["code"],
            status=row["status"],
            user_id=row["user_id"],
            created_at=row["created_at"],
        )

    def insert(self, order: Order) -> Order:
        if order.id is not None:
            raise ValueError("Order đã có id, hãy dùng update().")
        new_id = self._insert(
            self.TABLE, self.COLUMNS, (order.code, order.status, order.user_id)
        )
        return self._refresh(order, self.find_by_id(new_id))

    def find_by_id(self, order_id: int) -> Optional[Order]:
        return self._find_by_id(self.TABLE, order_id, self._from_row)

    def find_all(self, *, limit: Optional[int] = None, offset: int = 0) -> list[Order]:
        return self._find_all(
            self.TABLE,
            self._from_row,
            order_by="created_at",
            descending=True,
            limit=limit,
            offset=offset,
        )

    def update(self, order: Order) -> bool:
        return self._update_by_id(
            self.TABLE,
            self.COLUMNS,
            (order.code, order.status, order.user_id),
            self._require_id(order, "update"),
        )

    def delete(self, order_id: int) -> bool:
        """Xóa order sẽ xóa luôn order_items của nó (ON DELETE CASCADE)."""
        return self._delete_by_id(self.TABLE, order_id)

    # ----- truy vấn riêng -----

    def find_by_code(self, code: str) -> Optional[Order]:
        return self._find_one_where(
            self.TABLE, "`code` = {ph}", (code,), self._from_row
        )

    def find_by_user(self, user_id: int) -> list[Order]:
        return self._find_where(
            self.TABLE,
            "`user_id` = {ph}",
            (user_id,),
            self._from_row,
            order_by="created_at",
            descending=True,
        )

    def find_by_status(self, status: str) -> list[Order]:
        return self._find_where(
            self.TABLE,
            "`status` = {ph}",
            (status,),
            self._from_row,
            order_by="created_at",
            descending=True,
        )

    def update_status(self, order_id: int, status: str) -> bool:
        sql = (
            f"UPDATE `orders` SET `status` = {self.placeholder} "
            f"WHERE `id` = {self.placeholder}"
        )
        rowcount, _ = self._write(sql, (status, order_id))
        return rowcount > 0
