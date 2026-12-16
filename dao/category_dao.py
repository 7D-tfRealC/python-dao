"""DAO cho bảng categories."""

from __future__ import annotations

from typing import Optional

from .base import BaseDAO
from .models import Category


class CategoryDAO(BaseDAO):
    TABLE = "categories"
    COLUMNS = ("name", "thumbnail")

    @staticmethod
    def _from_row(row: dict) -> Category:
        return Category(id=row["id"], name=row["name"], thumbnail=row["thumbnail"])

    def insert(self, category: Category) -> Category:
        if category.id is not None:
            raise ValueError("Category đã có id, hãy dùng update().")
        new_id = self._insert(
            self.TABLE, self.COLUMNS, (category.name, category.thumbnail)
        )
        return self._refresh(category, self.find_by_id(new_id))

    def find_by_id(self, category_id: int) -> Optional[Category]:
        return self._find_by_id(self.TABLE, category_id, self._from_row)

    def find_all(
        self, *, limit: Optional[int] = None, offset: int = 0
    ) -> list[Category]:
        return self._find_all(self.TABLE, self._from_row, limit=limit, offset=offset)

    def update(self, category: Category) -> bool:
        return self._update_by_id(
            self.TABLE,
            self.COLUMNS,
            (category.name, category.thumbnail),
            self._require_id(category, "update"),
        )

    def delete(self, category_id: int) -> bool:
        """Xóa category sẽ xóa luôn products thuộc về nó (ON DELETE CASCADE)."""
        return self._delete_by_id(self.TABLE, category_id)

    # ----- truy vấn riêng -----

    def find_by_name(self, name: str) -> Optional[Category]:
        return self._find_one_where(
            self.TABLE, "`name` = {ph}", (name,), self._from_row
        )

    def search_by_name(self, keyword: str) -> list[Category]:
        return self._find_where(
            self.TABLE, "`name` LIKE {ph}", (f"%{keyword}%",), self._from_row
        )
