"""DAO cho bảng users."""

from __future__ import annotations

from typing import Optional

from .base import BaseDAO
from .models import User


class UserDAO(BaseDAO):
    TABLE = "users"
    COLUMNS = ("email", "password", "role")

    @staticmethod
    def _from_row(row: dict) -> User:
        return User(
            id=row["id"],
            email=row["email"],
            password=row["password"],
            role=row["role"] or "user",
        )

    def insert(self, user: User) -> User:
        if user.id is not None:
            raise ValueError("User đã có id, hãy dùng update().")
        new_id = self._insert(
            self.TABLE, self.COLUMNS, (user.email, user.password, user.role)
        )
        return self._refresh(user, self.find_by_id(new_id))

    def find_by_id(self, user_id: int) -> Optional[User]:
        return self._find_by_id(self.TABLE, user_id, self._from_row)

    def find_all(self, *, limit: Optional[int] = None, offset: int = 0) -> list[User]:
        return self._find_all(self.TABLE, self._from_row, limit=limit, offset=offset)

    def update(self, user: User) -> bool:
        return self._update_by_id(
            self.TABLE,
            self.COLUMNS,
            (user.email, user.password, user.role),
            self._require_id(user, "update"),
        )

    def delete(self, user_id: int) -> bool:
        return self._delete_by_id(self.TABLE, user_id)

    # ----- truy vấn riêng -----

    def find_by_email(self, email: str) -> Optional[User]:
        """Lưu ý: schema hiện tại chưa có UNIQUE trên email,
        nên hàm này trả về user đầu tiên khớp."""
        return self._find_one_where(
            self.TABLE, "`email` = {ph}", (email,), self._from_row
        )

    def find_by_role(self, role: str) -> list[User]:
        return self._find_where(
            self.TABLE, "`role` = {ph}", (role,), self._from_row
        )
