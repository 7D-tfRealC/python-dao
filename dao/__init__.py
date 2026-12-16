"""DAO thuần Python cho e_shop: SQL viết tay, không ORM."""

from .category_dao import CategoryDAO
from .config import DatabaseConfig
from .database import get_connection, transaction
from .models import Category, Order, OrderItem, Product, User
from .order_dao import OrderDAO
from .order_item_dao import OrderItemDAO
from .product_dao import ProductDAO
from .user_dao import UserDAO

__all__ = [
    "Category",
    "CategoryDAO",
    "DatabaseConfig",
    "Order",
    "OrderDAO",
    "OrderItem",
    "OrderItemDAO",
    "Product",
    "ProductDAO",
    "User",
    "UserDAO",
    "get_connection",
    "transaction",
]
