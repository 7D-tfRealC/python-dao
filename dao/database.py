"""Tạo kết nối và quản lý transaction.

mysql-connector-python chỉ là driver để Python nói chuyện với MySQL,
không phải ORM. Toàn bộ câu SQL trong project đều được viết tay trong
các lớp DAO.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator, Optional

from .config import DatabaseConfig


def get_connection(config: Optional[DatabaseConfig] = None):
    """Tạo một kết nối MySQL mới. Người gọi chịu trách nhiệm đóng nó."""
    try:
        import mysql.connector
    except ImportError as exc:  # pragma: no cover - phụ thuộc môi trường
        raise RuntimeError(
            "Chưa cài mysql-connector-python. Hãy chạy: "
            "pip install -r requirements.txt"
        ) from exc

    cfg = config or DatabaseConfig.from_env()
    return mysql.connector.connect(
        host=cfg.host,
        port=cfg.port,
        user=cfg.user,
        password=cfg.password,
        database=cfg.database,
        autocommit=False,
    )


@contextmanager
def transaction(config: Optional[DatabaseConfig] = None) -> Iterator:
    """Chạy nhiều thao tác DAO trong một transaction.

    Ví dụ:
        with transaction() as conn:
            users = UserDAO(conn, commit_on_write=False)
            orders = OrderDAO(conn, commit_on_write=False)
            ...
    Thành công thì COMMIT, có lỗi thì ROLLBACK toàn bộ.
    """
    conn = get_connection(config)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
