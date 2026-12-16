"""Lớp DAO cơ sở: các thao tác SQL dùng chung, viết tay hoàn toàn.

Mỗi DAO cụ thể (UserDAO, ProductDAO, ...) kế thừa lớp này và tự viết
câu lệnh, ánh xạ dòng dữ liệu (row) thành model của mình.

Mọi giá trị đều truyền qua tham số (%s với MySQL) thay vì nối chuỗi,
để tránh SQL injection. Tên bảng/cột là hằng số nội bộ và được kiểm
tra bằng biểu thức chính quy trước khi đưa vào câu SQL.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Optional, Sequence, TypeVar

T = TypeVar("T")
_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")


class BaseDAO:
    def __init__(
        self,
        connection,
        *,
        placeholder: str = "%s",
        commit_on_write: bool = True,
    ) -> None:
        """
        connection: kết nối DB-API 2.0 (mysql-connector, sqlite3, ...).
        placeholder: "%s" cho MySQL, "?" cho sqlite3 (dùng khi test).
        commit_on_write: True thì mỗi insert/update/delete tự COMMIT.
            Đặt False khi DAO nằm trong một transaction() bên ngoài.
        """
        self.connection = connection
        self.placeholder = placeholder
        self.commit_on_write = commit_on_write

    # ---------- tiện ích nội bộ ----------

    @staticmethod
    def _check_identifier(name: str) -> str:
        if not _IDENTIFIER.match(name):
            raise ValueError(f"Tên bảng/cột không hợp lệ: {name!r}")
        return f"`{name}`"

    def _placeholders(self, count: int) -> str:
        return ", ".join([self.placeholder] * count)

    def _cursor(self):
        # MySQL: dictionary=True để row là dict.
        # sqlite3: không nhận tham số này, dùng row_factory ở phía test.
        try:
            return self.connection.cursor(dictionary=True)
        except TypeError:
            return self.connection.cursor()

    @staticmethod
    def _row_to_dict(row: Any) -> dict:
        if isinstance(row, dict):
            return row
        return dict(row)  # sqlite3.Row

    def _fetch_one(self, sql: str, params: Sequence[Any] = ()) -> Optional[dict]:
        cursor = self._cursor()
        try:
            cursor.execute(sql, tuple(params))
            row = cursor.fetchone()
            return self._row_to_dict(row) if row is not None else None
        finally:
            cursor.close()

    def _fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        cursor = self._cursor()
        try:
            cursor.execute(sql, tuple(params))
            return [self._row_to_dict(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def _write(self, sql: str, params: Sequence[Any] = ()) -> tuple[int, Optional[int]]:
        """Thực thi INSERT/UPDATE/DELETE, trả về (rowcount, lastrowid)."""
        cursor = self._cursor()
        try:
            cursor.execute(sql, tuple(params))
            result = (cursor.rowcount, cursor.lastrowid)
        except Exception:
            if self.commit_on_write:
                self.connection.rollback()
            raise
        else:
            if self.commit_on_write:
                self.connection.commit()
            return result
        finally:
            cursor.close()

    # ---------- CRUD dùng chung ----------

    def _insert(self, table: str, columns: Sequence[str], values: Sequence[Any]) -> int:
        cols = ", ".join(self._check_identifier(c) for c in columns)
        sql = (
            f"INSERT INTO {self._check_identifier(table)} ({cols}) "
            f"VALUES ({self._placeholders(len(values))})"
        )
        _, new_id = self._write(sql, values)
        if new_id is None:
            raise RuntimeError("Không lấy được id vừa tạo (lastrowid).")
        return int(new_id)

    def _update_by_id(
        self, table: str, columns: Sequence[str], values: Sequence[Any], row_id: int
    ) -> bool:
        assignments = ", ".join(
            f"{self._check_identifier(c)} = {self.placeholder}" for c in columns
        )
        sql = (
            f"UPDATE {self._check_identifier(table)} SET {assignments} "
            f"WHERE `id` = {self.placeholder}"
        )
        rowcount, _ = self._write(sql, [*values, row_id])
        return rowcount > 0

    def _delete_by_id(self, table: str, row_id: int) -> bool:
        sql = f"DELETE FROM {self._check_identifier(table)} WHERE `id` = {self.placeholder}"
        rowcount, _ = self._write(sql, (row_id,))
        return rowcount > 0

    def _find_by_id(
        self, table: str, row_id: int, mapper: Callable[[dict], T]
    ) -> Optional[T]:
        sql = (
            f"SELECT * FROM {self._check_identifier(table)} "
            f"WHERE `id` = {self.placeholder}"
        )
        row = self._fetch_one(sql, (row_id,))
        return mapper(row) if row is not None else None

    def _find_all(
        self,
        table: str,
        mapper: Callable[[dict], T],
        *,
        order_by: str = "id",
        descending: bool = False,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[T]:
        direction = "DESC" if descending else "ASC"
        sql = (
            f"SELECT * FROM {self._check_identifier(table)} "
            f"ORDER BY {self._check_identifier(order_by)} {direction}"
        )
        params: list[Any] = []
        if limit is not None:
            self._check_non_negative("limit", limit)
            self._check_non_negative("offset", offset)
            sql += f" LIMIT {self.placeholder} OFFSET {self.placeholder}"
            params.extend([limit, offset])
        return [mapper(row) for row in self._fetch_all(sql, params)]

    def _find_where(
        self,
        table: str,
        where: str,
        params: Sequence[Any],
        mapper: Callable[[dict], T],
        *,
        order_by: str = "id",
        descending: bool = False,
    ) -> list[T]:
        """where là đoạn SQL nội bộ, dùng {ph} thay cho placeholder.

        Ví dụ: _find_where("products", "category_id = {ph}", (1,), mapper)
        """
        direction = "DESC" if descending else "ASC"
        sql = (
            f"SELECT * FROM {self._check_identifier(table)} "
            f"WHERE {where.format(ph=self.placeholder)} "
            f"ORDER BY {self._check_identifier(order_by)} {direction}"
        )
        return [mapper(row) for row in self._fetch_all(sql, params)]

    def _find_one_where(
        self,
        table: str,
        where: str,
        params: Sequence[Any],
        mapper: Callable[[dict], T],
    ) -> Optional[T]:
        sql = (
            f"SELECT * FROM {self._check_identifier(table)} "
            f"WHERE {where.format(ph=self.placeholder)} ORDER BY `id` ASC"
        )
        row = self._fetch_one(sql, params)
        return mapper(row) if row is not None else None

    @staticmethod
    def _check_non_negative(name: str, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} phải là số nguyên >= 0, nhận được {value!r}")

    @staticmethod
    def _require_id(model: Any, action: str) -> int:
        if getattr(model, "id", None) is None:
            raise ValueError(f"Không thể {action} khi model chưa có id.")
        return int(model.id)

    def _refresh(self, model: T, fetched: Optional[T]) -> T:
        """Đổ dữ liệu vừa đọc lại từ DB (id, created_at, mặc định) vào model."""
        if fetched is not None:
            model.__dict__.update(fetched.__dict__)  # type: ignore[attr-defined]
        return model
