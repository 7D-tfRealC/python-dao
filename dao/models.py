"""Model tương ứng với các bảng trong cơ sở dữ liệu e_shop.

Chỉ dùng dataclass của thư viện chuẩn Python, không dùng ORM.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional, Union

Money = Union[Decimal, int, float, str]


def _to_decimal(value: Money) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


@dataclass
class User:
    email: str
    password: str
    role: str = "user"
    id: Optional[int] = None


@dataclass
class Category:
    name: str
    thumbnail: Optional[str] = None
    id: Optional[int] = None


@dataclass
class Order:
    code: str
    user_id: int
    status: Optional[str] = None
    created_at: Optional[datetime] = None
    id: Optional[int] = None


@dataclass
class Product:
    name: str
    category_id: int
    description: Optional[str] = None
    price: Money = Decimal("0")
    quantity: int = 0
    view: int = 0
    created_at: Optional[datetime] = None
    id: Optional[int] = None

    def __post_init__(self) -> None:
        self.price = _to_decimal(self.price)


@dataclass
class OrderItem:
    order_id: int
    product_id: int
    quantity: int = 1
    price: Money = Decimal("0")
    id: Optional[int] = None

    def __post_init__(self) -> None:
        self.price = _to_decimal(self.price)

    @property
    def subtotal(self) -> Decimal:
        return Decimal(self.quantity) * self.price  # type: ignore[operator]
