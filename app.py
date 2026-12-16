"""Ứng dụng Desktop quản lý bán hàng e_shop.

Chạy:  py app.py
Yêu cầu: MySQL/MariaDB trong XAMPP đang chạy, đã import schema.sql
và migration.sql, đã cài mysql-connector-python (requirements.txt).

Giao diện Tkinter có sẵn trong Python, dữ liệu truy cập qua tầng
nghiệp vụ services/ và các DAO viết tay trong dao/ (không ORM).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from dao import Category, Product, User
from services import (
    DEFAULT_ADMIN_EMAIL,
    DEFAULT_ADMIN_PASSWORD,
    STATUS_LABELS,
    ShopError,
    ShopService,
    money,
)

APP_TITLE = "e_shop - Quản lý bán hàng"
PRIMARY = "#2563eb"
BACKGROUND = "#f3f6fb"


def open_path(path: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def parse_price(text: str) -> Decimal:
    cleaned = (text or "").strip().replace(".", "").replace(",", "").replace(" ", "")
    if not cleaned:
        raise ShopError("Hãy nhập giá sản phẩm.")
    try:
        return Decimal(cleaned)
    except Exception:
        raise ShopError("Giá sản phẩm không hợp lệ.") from None


class ShopApp(tk.Tk):
    def __init__(self, service: Optional[ShopService] = None) -> None:
        super().__init__()
        self.service = service or ShopService()
        self.current_user: Optional[User] = None
        self.cart: dict[int, int] = {}
        self.categories_cache: list[Category] = []
        self.products_cache: list[Product] = []
        self.users_cache: list[User] = []
        self._category_labels: dict[str, Optional[int]] = {}
        self._customer_labels: dict[str, int] = {}
        self._startup_error: Optional[str] = None
        self._admin_created = False

        self.title(APP_TITLE)
        self.geometry("1180x740")
        self.minsize(980, 620)
        self.configure(background=BACKGROUND)
        self._setup_style()

        self.container = ttk.Frame(self, padding=16)
        self.container.pack(fill="both", expand=True)

        try:
            _, self._admin_created = self.service.ensure_default_admin()
        except Exception as exc:  # chưa chạy XAMPP / chưa migration...
            self._startup_error = str(exc)
        self.show_login()

    # ---------- tiện ích chung ----------

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BACKGROUND)
        style.configure("Card.TFrame", background="white", relief="solid", borderwidth=1)
        style.configure("TLabel", background=BACKGROUND, font=("Segoe UI", 10))
        style.configure("Card.TLabel", background="white", font=("Segoe UI", 10))
        style.configure(
            "Title.TLabel", background=BACKGROUND,
            font=("Segoe UI", 20, "bold"), foreground="#1e3a5f",
        )
        style.configure(
            "CardTitle.TLabel", background="white",
            font=("Segoe UI", 20, "bold"), foreground="#1e3a5f",
        )
        style.configure(
            "Heading.TLabel", background=BACKGROUND,
            font=("Segoe UI", 13, "bold"), foreground="#1e3a5f",
        )
        style.configure(
            "Stat.TLabel", background="white",
            font=("Segoe UI", 16, "bold"), foreground=PRIMARY,
        )
        style.configure("TButton", font=("Segoe UI", 10), padding=(10, 5))
        style.configure(
            "Primary.TButton", font=("Segoe UI", 10, "bold"),
            background=PRIMARY, foreground="white", padding=(12, 6),
        )
        style.map("Primary.TButton", background=[("active", "#1d4ed8")])
        style.configure("Treeview", font=("Segoe UI", 10), rowheight=26)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))

    @property
    def is_admin(self) -> bool:
        return bool(self.current_user and self.current_user.role == "admin")

    def _clear_container(self) -> None:
        for child in self.container.winfo_children():
            child.destroy()

    def _show_error(self, exc: Exception) -> None:
        if isinstance(exc, ShopError):
            messagebox.showwarning(APP_TITLE, str(exc), parent=self)
        else:
            messagebox.showerror(
                APP_TITLE,
                "Đã xảy ra lỗi:\n\n"
                f"{exc}\n\n"
                "Hãy kiểm tra: MySQL trong XAMPP đã Start chưa, "
                "đã import schema.sql và migration.sql chưa.",
                parent=self,
            )

    def _run(self, action, success_message: str = "") -> bool:
        """Chạy một thao tác nghiệp vụ, hiện lỗi thân thiện nếu có."""
        try:
            action()
        except Exception as exc:
            self._show_error(exc)
            return False
        if success_message:
            messagebox.showinfo(APP_TITLE, success_message, parent=self)
        return True

    @staticmethod
    def _make_tree(parent, columns: list[tuple[str, str, int]]) -> ttk.Treeview:
        tree = ttk.Treeview(
            parent, columns=[c[0] for c in columns], show="headings", height=14
        )
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, anchor="w")
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        return tree

    @staticmethod
    def _selected_id(tree: ttk.Treeview) -> Optional[int]:
        selection = tree.selection()
        if not selection:
            return None
        try:
            return int(selection[0])
        except (TypeError, ValueError):
            return None

    def _require_selected(self, tree: ttk.Treeview, label: str) -> Optional[int]:
        selected = self._selected_id(tree)
        if selected is None:
            messagebox.showinfo(
                APP_TITLE, f"Hãy chọn một {label} trong danh sách trước.",
                parent=self,
            )
        return selected

    def export_text(self, default_name: str, content: str) -> None:
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Lưu file",
            initialfile=default_name,
            defaultextension=Path(default_name).suffix or ".txt",
            filetypes=[("File text", "*.txt"), ("File CSV", "*.csv"),
                       ("Tất cả", "*.*")],
        )
        if not path:
            return
        output = Path(path)
        # utf-8-sig để Notepad/Excel trên Windows đọc đúng tiếng Việt.
        output.write_text(content, encoding="utf-8-sig")
        if messagebox.askyesno(
            APP_TITLE,
            f"Đã lưu file:\n{output}\n\nBạn có muốn mở file ngay không?",
            parent=self,
        ):
            open_path(output)

    # ---------- đăng nhập / đăng ký ----------

    def show_login(self) -> None:
        self._clear_container()
        card = ttk.Frame(self.container, style="Card.TFrame", padding=28)
        card.place(relx=0.5, rely=0.5, anchor="center", width=430)

        ttk.Label(card, text="e_shop", style="CardTitle.TLabel").pack()
        ttk.Label(
            card, text="Ứng dụng quản lý bán hàng", style="Card.TLabel"
        ).pack(pady=(0, 18))

        ttk.Label(card, text="Email", style="Card.TLabel").pack(anchor="w")
        self.login_email = ttk.Entry(card, font=("Segoe UI", 11))
        self.login_email.pack(fill="x", pady=(2, 10))
        self.login_email.insert(0, DEFAULT_ADMIN_EMAIL)

        ttk.Label(card, text="Mật khẩu", style="Card.TLabel").pack(anchor="w")
        self.login_password = ttk.Entry(card, show="*", font=("Segoe UI", 11))
        self.login_password.pack(fill="x", pady=(2, 16))
        self.login_password.bind("<Return>", lambda _e: self._login())

        ttk.Button(
            card, text="Đăng nhập", style="Primary.TButton", command=self._login
        ).pack(fill="x", pady=(0, 8))
        ttk.Button(
            card, text="Đăng ký tài khoản khách hàng", command=self._register_account
        ).pack(fill="x")

        if self._startup_error:
            ttk.Label(
                card,
                text=(
                    "Chưa kết nối được database. Hãy Start MySQL trong XAMPP, "
                    "import schema.sql và migration.sql, rồi mở lại ứng dụng.\n"
                    f"Chi tiết: {self._startup_error}"
                ),
                style="Card.TLabel", foreground="#b91c1c", wraplength=370,
            ).pack(pady=(16, 0))
        elif self._admin_created:
            ttk.Label(
                card,
                text=(
                    "Đã tạo tài khoản quản trị mặc định:\n"
                    f"{DEFAULT_ADMIN_EMAIL} / {DEFAULT_ADMIN_PASSWORD}\n"
                    "Hãy đổi mật khẩu sau khi đăng nhập."
                ),
                style="Card.TLabel", foreground="#166534", wraplength=370,
            ).pack(pady=(16, 0))
        else:
            ttk.Label(
                card,
                text=f"Tài khoản quản trị mặc định: {DEFAULT_ADMIN_EMAIL}",
                style="Card.TLabel", foreground="#475569", wraplength=370,
            ).pack(pady=(16, 0))
        self.login_password.focus_set()

    def _login(self) -> None:
        email = self.login_email.get()
        password = self.login_password.get()

        def action():
            user = self.service.authenticate(email, password)
            if user is None:
                raise ShopError("Email hoặc mật khẩu không đúng.")
            self.current_user = user
            self.show_main()

        self._run(action)

    def _register_account(self) -> None:
        email = self.login_email.get()
        password = self.login_password.get()

        def action():
            self.current_user = self.service.register(email, password, "user")
            self.show_main()

        self._run(action, "Đăng ký thành công, chào mừng bạn đến với e_shop!")

    def _logout(self) -> None:
        self.current_user = None
        self.cart.clear()
        self.show_login()

    def _change_password(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Đổi mật khẩu")
        dialog.geometry("360x230")
        dialog.transient(self)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Mật khẩu hiện tại").pack(anchor="w")
        old_entry = ttk.Entry(frame, show="*")
        old_entry.pack(fill="x", pady=(2, 10))
        ttk.Label(frame, text="Mật khẩu mới (ít nhất 6 ký tự)").pack(anchor="w")
        new_entry = ttk.Entry(frame, show="*")
        new_entry.pack(fill="x", pady=(2, 16))

        def submit():
            def action():
                self.service.change_password(
                    self.current_user.id, old_entry.get(), new_entry.get()
                )
                dialog.destroy()
            self._run(action, "Đã đổi mật khẩu thành công.")

        ttk.Button(
            frame, text="Đổi mật khẩu", style="Primary.TButton", command=submit
        ).pack(fill="x")
        old_entry.focus_set()

    # ---------- màn hình chính ----------

    def show_main(self) -> None:
        self._clear_container()
        header = ttk.Frame(self.container)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="e_shop", style="Title.TLabel").pack(side="left")
        role_label = "Quản trị viên" if self.is_admin else "Khách hàng"
        ttk.Label(
            header,
            text=f"{self.current_user.email} ({role_label})",
        ).pack(side="right", padx=(12, 0))
        ttk.Button(header, text="Đăng xuất", command=self._logout).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(
            header, text="Đổi mật khẩu", command=self._change_password
        ).pack(side="right")

        self.notebook = ttk.Notebook(self.container)
        self.notebook.pack(fill="both", expand=True)
        self._build_dashboard_tab()
        self._build_products_tab()
        self._build_categories_tab()
        self._build_create_order_tab()
        self._build_orders_tab()
        if self.is_admin:
            self._build_users_tab()
        self._build_reports_tab()
        self.refresh_all()

    def refresh_all(self) -> None:
        try:
            self.categories_cache = self.service.list_categories()
            self.products_cache = self.service.list_products()
            self.users_cache = self.service.list_users()
        except Exception as exc:
            self._show_error(exc)
            return
        self._refresh_dashboard()
        self._refresh_category_choices()
        self._refresh_products()
        self._refresh_categories()
        self._refresh_cart_products()
        self._refresh_orders()
        if self.is_admin and hasattr(self, "users_tree"):
            self._refresh_users()
        self._refresh_report_preview()

    # ---------- tổng quan ----------

    def _build_dashboard_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(tab, text="Tổng quan")
        self.stat_vars: dict[str, tk.StringVar] = {}
        cards = [
            ("products", "Sản phẩm"), ("categories", "Danh mục"),
            ("users", "Người dùng"), ("orders", "Đơn hàng"),
            ("pending", "Đơn chờ xử lý"), ("revenue", "Doanh thu đã thu"),
        ]
        cards_frame = ttk.Frame(tab)
        cards_frame.pack(fill="x")
        for index, (key, title) in enumerate(cards):
            card = ttk.Frame(cards_frame, style="Card.TFrame", padding=12)
            card.grid(row=0, column=index, sticky="nsew", padx=4)
            cards_frame.columnconfigure(index, weight=1)
            ttk.Label(card, text=title, style="Card.TLabel").pack()
            var = tk.StringVar(value="-")
            self.stat_vars[key] = var
            ttk.Label(card, textvariable=var, style="Stat.TLabel").pack()

        lists = ttk.Frame(tab)
        lists.pack(fill="both", expand=True, pady=(16, 0))
        for column, (title, attr) in enumerate(
            [
                ("Sản phẩm sắp hết hàng", "low_stock_text"),
                ("Sản phẩm xem nhiều nhất", "top_viewed_text"),
                ("Đơn hàng gần đây", "recent_orders_text"),
            ]
        ):
            box = ttk.Frame(lists, style="Card.TFrame", padding=12)
            box.grid(row=0, column=column, sticky="nsew", padx=4)
            lists.columnconfigure(column, weight=1)
            ttk.Label(box, text=title, style="Card.TLabel").pack(anchor="w")
            text = tk.Text(box, height=10, width=34, font=("Segoe UI", 10),
                           relief="flat", background="white")
            text.pack(fill="both", expand=True, pady=(8, 0))
            text.configure(state="disabled")
            setattr(self, attr, text)

        actions = ttk.Frame(tab)
        actions.pack(fill="x", pady=(14, 0))
        ttk.Button(actions, text="Làm mới", command=self.refresh_all).pack(side="left")
        if self.is_admin:
            ttk.Button(
                actions, text="Tạo dữ liệu mẫu", command=self._seed_demo
            ).pack(side="left", padx=(8, 0))
        ttk.Button(
            actions, text="Xuất báo cáo .txt",
            command=lambda: self.export_text(
                "bao_cao_e_shop.txt", self.service.report_text()
            ),
        ).pack(side="left", padx=(8, 0))

    @staticmethod
    def _set_text(widget: tk.Text, content: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")

    def _refresh_dashboard(self) -> None:
        if not hasattr(self, "stat_vars"):
            return
        try:
            stats = self.service.dashboard()
        except Exception as exc:
            self._show_error(exc)
            return
        self.stat_vars["products"].set(str(stats.total_products))
        self.stat_vars["categories"].set(str(stats.total_categories))
        self.stat_vars["users"].set(str(stats.total_users))
        self.stat_vars["orders"].set(str(stats.total_orders))
        self.stat_vars["pending"].set(str(stats.pending_orders))
        self.stat_vars["revenue"].set(
            money(stats.revenue_paid) if self.is_admin else "-"
        )
        self._set_text(
            self.low_stock_text,
            "\n".join(
                f"- {p.name}: còn {p.quantity}" for p in stats.low_stock_products
            ) or "Không có sản phẩm nào sắp hết hàng.",
        )
        self._set_text(
            self.top_viewed_text,
            "\n".join(
                f"- {p.name}: {p.view} lượt xem"
                for p in stats.top_viewed_products
            ) or "Chưa có dữ liệu.",
        )
        self._set_text(
            self.recent_orders_text,
            "\n".join(
                f"- {o.code}: {STATUS_LABELS.get(o.status or 'pending', o.status)}"
                for o in stats.recent_orders
            ) or "Chưa có đơn hàng nào.",
        )

    def _seed_demo(self) -> None:
        def action():
            created = self.service.seed_demo_data()
            if not created:
                raise ShopError(
                    "Đã có sản phẩm trong hệ thống nên không tạo dữ liệu mẫu nữa."
                )
            self.refresh_all()

        self._run(action, "Đã tạo dữ liệu mẫu gồm danh mục, sản phẩm và một đơn đã thanh toán.")

    # ---------- sản phẩm ----------

    def _build_products_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(tab, text="Sản phẩm")

        toolbar = ttk.Frame(tab)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(toolbar, text="Tìm kiếm:").pack(side="left")
        self.product_search = ttk.Entry(toolbar, width=28)
        self.product_search.pack(side="left", padx=(6, 12))
        self.product_search.bind("<Return>", lambda _e: self._refresh_products())
        ttk.Label(toolbar, text="Danh mục:").pack(side="left")
        self.product_category_filter = ttk.Combobox(
            toolbar, state="readonly", width=24
        )
        self.product_category_filter.pack(side="left", padx=(6, 12))
        self.product_category_filter.bind(
            "<<ComboboxSelected>>", lambda _e: self._refresh_products()
        )
        ttk.Button(toolbar, text="Tìm", command=self._refresh_products).pack(side="left")

        body = ttk.Frame(tab)
        body.pack(fill="both", expand=True)
        list_frame = ttk.Frame(body)
        list_frame.pack(side="left", fill="both", expand=True)
        self.products_tree = self._make_tree(
            list_frame,
            [("id", "ID", 50), ("name", "Tên sản phẩm", 220),
             ("category", "Danh mục", 130), ("price", "Giá", 120),
             ("quantity", "Tồn kho", 80), ("view", "Lượt xem", 80)],
        )
        self.products_tree.bind("<<TreeviewSelect>>", self._on_product_selected)
        self.products_tree.bind("<Double-1>", lambda _e: self._view_product())

        form = ttk.Frame(body, style="Card.TFrame", padding=14)
        form.pack(side="right", fill="y", padx=(14, 0))
        ttk.Label(form, text="Thông tin sản phẩm", style="Card.TLabel").pack(anchor="w")
        self.product_id_var = tk.StringVar(value="")
        fields = [
            ("Tên sản phẩm", "product_name"),
            ("Giá (VND)", "product_price"),
            ("Số lượng tồn kho", "product_quantity"),
            ("Mô tả", "product_description"),
        ]
        for label, attr in fields:
            ttk.Label(form, text=label, style="Card.TLabel").pack(anchor="w", pady=(10, 2))
            entry = ttk.Entry(form, width=32)
            entry.pack(fill="x")
            setattr(self, attr, entry)
        ttk.Label(form, text="Danh mục", style="Card.TLabel").pack(anchor="w", pady=(10, 2))
        self.product_category = ttk.Combobox(form, state="readonly", width=30)
        self.product_category.pack(fill="x")

        self.product_buttons: list[ttk.Button] = []
        for text, command in [
            ("Thêm sản phẩm", self._create_product),
            ("Cập nhật", self._update_product),
            ("Xóa", self._delete_product),
            ("Xem chi tiết (+1 lượt xem)", self._view_product),
            ("Làm trống biểu mẫu", self._clear_product_form),
        ]:
            button = ttk.Button(form, text=text, command=command)
            button.pack(fill="x", pady=(10, 0))
            self.product_buttons.append(button)
        if not self.is_admin:
            for button in self.product_buttons[:3]:
                button.configure(state="disabled")
            ttk.Label(
                form,
                text="Tài khoản khách hàng chỉ được xem sản phẩm.",
                style="Card.TLabel", foreground="#475569", wraplength=240,
            ).pack(pady=(12, 0))

    def _refresh_category_choices(self) -> None:
        labels = ["Tất cả danh mục"] + [c.name for c in self.categories_cache]
        self._category_labels = {"Tất cả danh mục": None}
        self._category_labels.update({c.name: c.id for c in self.categories_cache})
        if hasattr(self, "product_category_filter"):
            current = self.product_category_filter.get()
            self.product_category_filter["values"] = labels
            self.product_category_filter.set(
                current if current in labels else "Tất cả danh mục"
            )
        names = [c.name for c in self.categories_cache]
        if hasattr(self, "product_category"):
            current = self.product_category.get()
            self.product_category["values"] = names
            if names:
                self.product_category.set(current if current in names else names[0])

    def _category_name(self, category_id: int) -> str:
        for category in self.categories_cache:
            if category.id == category_id:
                return category.name
        return f"#{category_id}"

    def _refresh_products(self) -> None:
        if not hasattr(self, "products_tree"):
            return
        category_id = self._category_labels.get(
            self.product_category_filter.get(), None
        )
        try:
            products = self.service.list_products(
                keyword=self.product_search.get(), category_id=category_id
            )
        except Exception as exc:
            self._show_error(exc)
            return
        self.products_cache = products
        self.products_tree.delete(*self.products_tree.get_children())
        for p in products:
            self.products_tree.insert(
                "", "end", iid=str(p.id),
                values=(p.id, p.name, self._category_name(p.category_id),
                        money(p.price), p.quantity, p.view),
            )

    def _on_product_selected(self, _event=None) -> None:
        product_id = self._selected_id(self.products_tree)
        if product_id is None:
            return
        product = next((p for p in self.products_cache if p.id == product_id), None)
        if product is None:
            return
        self.product_id_var.set(str(product.id))
        for entry, value in [
            (self.product_name, product.name),
            (self.product_price, str(int(Decimal(str(product.price))))),
            (self.product_quantity, str(product.quantity)),
            (self.product_description, product.description or ""),
        ]:
            entry.delete(0, "end")
            entry.insert(0, value)
        self.product_category.set(self._category_name(product.category_id))

    def _product_form_values(self):
        category_id = self._category_labels.get(self.product_category.get())
        if category_id is None:
            raise ShopError("Hãy chọn danh mục cho sản phẩm.")
        try:
            quantity = int(self.product_quantity.get().strip())
        except ValueError:
            raise ShopError("Số lượng tồn kho phải là số nguyên.") from None
        return (
            self.product_name.get(), category_id,
            parse_price(self.product_price.get()), quantity,
            self.product_description.get(),
        )

    def _create_product(self) -> None:
        def action():
            self.service.create_product(*self._product_form_values())
            self._clear_product_form()
            self.refresh_all()
        self._run(action, "Đã thêm sản phẩm.")

    def _update_product(self) -> None:
        product_id = self._require_selected(self.products_tree, "sản phẩm")
        if product_id is None:
            return
        def action():
            self.service.update_product(product_id, *self._product_form_values())
            self.refresh_all()
        self._run(action, "Đã cập nhật sản phẩm.")

    def _delete_product(self) -> None:
        product_id = self._require_selected(self.products_tree, "sản phẩm")
        if product_id is None:
            return
        if not messagebox.askyesno(
            APP_TITLE, "Bạn chắc chắn muốn xóa sản phẩm này?", parent=self
        ):
            return
        def action():
            self.service.delete_product(product_id)
            self.cart.pop(product_id, None)
            self._clear_product_form()
            self.refresh_all()
        self._run(action, "Đã xóa sản phẩm.")

    def _view_product(self) -> None:
        product_id = self._require_selected(self.products_tree, "sản phẩm")
        if product_id is None:
            return
        def action():
            product = self.service.get_product(product_id, count_view=True)
            self.refresh_all()
            messagebox.showinfo(
                "Chi tiết sản phẩm",
                f"{product.name}\n\n"
                f"Giá: {money(product.price)}\n"
                f"Tồn kho: {product.quantity}\n"
                f"Lượt xem: {product.view}\n"
                f"Danh mục: {self._category_name(product.category_id)}\n"
                f"Mô tả: {product.description or 'Không có'}\n"
                f"Ngày tạo: {product.created_at}",
                parent=self,
            )
        self._run(action)

    def _clear_product_form(self) -> None:
        self.product_id_var.set("")
        for entry in (self.product_name, self.product_price,
                      self.product_quantity, self.product_description):
            entry.delete(0, "end")

    # ---------- danh mục ----------

    def _build_categories_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(tab, text="Danh mục")
        toolbar = ttk.Frame(tab)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(toolbar, text="Tìm kiếm:").pack(side="left")
        self.category_search = ttk.Entry(toolbar, width=30)
        self.category_search.pack(side="left", padx=(6, 8))
        self.category_search.bind("<Return>", lambda _e: self._refresh_categories())
        ttk.Button(toolbar, text="Tìm", command=self._refresh_categories).pack(side="left")

        body = ttk.Frame(tab)
        body.pack(fill="both", expand=True)
        list_frame = ttk.Frame(body)
        list_frame.pack(side="left", fill="both", expand=True)
        self.categories_tree = self._make_tree(
            list_frame,
            [("id", "ID", 60), ("name", "Tên danh mục", 260),
             ("thumbnail", "Ảnh đại diện (URL)", 320)],
        )
        self.categories_tree.bind("<<TreeviewSelect>>", self._on_category_selected)

        form = ttk.Frame(body, style="Card.TFrame", padding=14)
        form.pack(side="right", fill="y", padx=(14, 0))
        ttk.Label(form, text="Thông tin danh mục", style="Card.TLabel").pack(anchor="w")
        ttk.Label(form, text="Tên danh mục", style="Card.TLabel").pack(anchor="w", pady=(10, 2))
        self.category_name = ttk.Entry(form, width=32)
        self.category_name.pack(fill="x")
        ttk.Label(form, text="Ảnh đại diện (URL, không bắt buộc)",
                  style="Card.TLabel").pack(anchor="w", pady=(10, 2))
        self.category_thumbnail = ttk.Entry(form, width=32)
        self.category_thumbnail.pack(fill="x")
        self.category_buttons = []
        for text, command in [
            ("Thêm danh mục", self._create_category),
            ("Cập nhật", self._update_category),
            ("Xóa", self._delete_category),
            ("Làm trống biểu mẫu", self._clear_category_form),
        ]:
            button = ttk.Button(form, text=text, command=command)
            button.pack(fill="x", pady=(10, 0))
            self.category_buttons.append(button)
        if not self.is_admin:
            for button in self.category_buttons[:3]:
                button.configure(state="disabled")

    def _refresh_categories(self) -> None:
        if not hasattr(self, "categories_tree"):
            return
        try:
            categories = self.service.list_categories(self.category_search.get())
        except Exception as exc:
            self._show_error(exc)
            return
        self.categories_tree.delete(*self.categories_tree.get_children())
        for c in categories:
            self.categories_tree.insert(
                "", "end", iid=str(c.id),
                values=(c.id, c.name, c.thumbnail or ""),
            )

    def _on_category_selected(self, _event=None) -> None:
        category_id = self._selected_id(self.categories_tree)
        category = next(
            (c for c in self.categories_cache if c.id == category_id), None
        )
        if category is None:
            return
        self.category_name.delete(0, "end")
        self.category_name.insert(0, category.name)
        self.category_thumbnail.delete(0, "end")
        self.category_thumbnail.insert(0, category.thumbnail or "")

    def _create_category(self) -> None:
        def action():
            self.service.create_category(
                self.category_name.get(), self.category_thumbnail.get()
            )
            self._clear_category_form()
            self.refresh_all()
        self._run(action, "Đã thêm danh mục.")

    def _update_category(self) -> None:
        category_id = self._require_selected(self.categories_tree, "danh mục")
        if category_id is None:
            return
        def action():
            self.service.update_category(
                category_id, self.category_name.get(),
                self.category_thumbnail.get(),
            )
            self.refresh_all()
        self._run(action, "Đã cập nhật danh mục.")

    def _delete_category(self) -> None:
        category_id = self._require_selected(self.categories_tree, "danh mục")
        if category_id is None:
            return
        if not messagebox.askyesno(
            APP_TITLE,
            "Xóa danh mục sẽ xóa luôn các sản phẩm thuộc danh mục này.\n"
            "Bạn chắc chắn muốn xóa?",
            parent=self,
        ):
            return
        def action():
            self.service.delete_category(category_id)
            self._clear_category_form()
            self.refresh_all()
        self._run(action, "Đã xóa danh mục.")

    def _clear_category_form(self) -> None:
        self.category_name.delete(0, "end")
        self.category_thumbnail.delete(0, "end")

    # ---------- tạo đơn hàng ----------

    def _build_create_order_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(tab, text="Tạo đơn hàng")

        top = ttk.Frame(tab)
        top.pack(fill="x", pady=(0, 10))
        ttk.Label(top, text="Khách hàng:").pack(side="left")
        self.customer_combo = ttk.Combobox(top, state="readonly", width=34)
        self.customer_combo.pack(side="left", padx=(6, 16))
        ttk.Label(top, text="Tìm sản phẩm:").pack(side="left")
        self.cart_search = ttk.Entry(top, width=26)
        self.cart_search.pack(side="left", padx=(6, 8))
        self.cart_search.bind("<Return>", lambda _e: self._refresh_cart_products())
        ttk.Button(top, text="Tìm", command=self._refresh_cart_products).pack(side="left")

        body = ttk.Frame(tab)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        ttk.Label(left, text="Sản phẩm còn hàng", style="Heading.TLabel").pack(anchor="w")
        product_frame = ttk.Frame(left)
        product_frame.pack(fill="both", expand=True, pady=(6, 8))
        self.cart_products_tree = self._make_tree(
            product_frame,
            [("id", "ID", 50), ("name", "Tên sản phẩm", 220),
             ("price", "Giá", 120), ("quantity", "Tồn kho", 80)],
        )
        add_row = ttk.Frame(left)
        add_row.pack(fill="x")
        ttk.Label(add_row, text="Số lượng:").pack(side="left")
        self.cart_quantity = ttk.Spinbox(add_row, from_=1, to=9999, width=8)
        self.cart_quantity.set("1")
        self.cart_quantity.pack(side="left", padx=(6, 10))
        ttk.Button(
            add_row, text="Thêm vào giỏ", style="Primary.TButton",
            command=self._add_to_cart,
        ).pack(side="left")

        right = ttk.Frame(body, style="Card.TFrame", padding=14)
        right.pack(side="right", fill="both", padx=(14, 0))
        ttk.Label(right, text="Giỏ hàng", style="Card.TLabel").pack(anchor="w")
        cart_frame = ttk.Frame(right)
        cart_frame.pack(fill="both", expand=True, pady=(8, 8))
        self.cart_tree = self._make_tree(
            cart_frame,
            [("name", "Sản phẩm", 190), ("quantity", "SL", 50),
             ("amount", "Thành tiền", 130)],
        )
        self.cart_total_var = tk.StringVar(value="Tổng tiền: 0 VND")
        ttk.Label(right, textvariable=self.cart_total_var,
                  style="Stat.TLabel").pack(anchor="w", pady=(4, 10))
        ttk.Button(right, text="Xóa khỏi giỏ", command=self._remove_from_cart).pack(
            fill="x", pady=(0, 8)
        )
        ttk.Button(right, text="Xóa toàn bộ giỏ", command=self._clear_cart).pack(
            fill="x", pady=(0, 8)
        )
        ttk.Button(
            right, text="Đặt hàng", style="Primary.TButton",
            command=self._checkout,
        ).pack(fill="x")

    def _refresh_cart_products(self) -> None:
        if not hasattr(self, "cart_products_tree"):
            return
        # Danh sách khách hàng
        self._customer_labels = {u.email: u.id for u in self.users_cache}
        emails = list(self._customer_labels)
        self.customer_combo["values"] = emails
        if self.is_admin:
            if self.customer_combo.get() not in emails and emails:
                self.customer_combo.set(emails[0])
            self.customer_combo.configure(state="readonly")
        else:
            self.customer_combo.set(self.current_user.email)
            self.customer_combo.configure(state="disabled")
        # Danh sách sản phẩm
        try:
            products = self.service.list_products(keyword=self.cart_search.get())
        except Exception as exc:
            self._show_error(exc)
            return
        self.cart_products_tree.delete(*self.cart_products_tree.get_children())
        for p in products:
            self.cart_products_tree.insert(
                "", "end", iid=str(p.id),
                values=(p.id, p.name, money(p.price), p.quantity),
            )
        self._refresh_cart()

    def _refresh_cart(self) -> None:
        if not hasattr(self, "cart_tree"):
            return
        product_by_id = {p.id: p for p in self.products_cache}
        self.cart_tree.delete(*self.cart_tree.get_children())
        total = Decimal("0")
        for product_id, quantity in self.cart.items():
            product = product_by_id.get(product_id)
            if product is None:
                continue
            amount = Decimal(quantity) * Decimal(str(product.price))
            total += amount
            self.cart_tree.insert(
                "", "end", iid=str(product_id),
                values=(product.name, quantity, money(amount)),
            )
        self.cart_total_var.set(f"Tổng tiền: {money(total)}")

    def _add_to_cart(self) -> None:
        product_id = self._require_selected(self.cart_products_tree, "sản phẩm")
        if product_id is None:
            return
        try:
            quantity = int(self.cart_quantity.get())
            if quantity <= 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                APP_TITLE, "Số lượng phải là số nguyên lớn hơn 0.", parent=self
            )
            return
        product = next((p for p in self.products_cache if p.id == product_id), None)
        in_cart = self.cart.get(product_id, 0) + quantity
        if product is not None and in_cart > product.quantity:
            messagebox.showwarning(
                APP_TITLE,
                f"Sản phẩm '{product.name}' chỉ còn {product.quantity} trong kho.",
                parent=self,
            )
            return
        self.cart[product_id] = in_cart
        self._refresh_cart()

    def _remove_from_cart(self) -> None:
        product_id = self._selected_id(self.cart_tree)
        if product_id is not None:
            self.cart.pop(product_id, None)
            self._refresh_cart()

    def _clear_cart(self) -> None:
        self.cart.clear()
        self._refresh_cart()

    def _checkout(self) -> None:
        if not self.cart:
            messagebox.showinfo(
                APP_TITLE, "Giỏ hàng đang trống, hãy thêm sản phẩm trước.",
                parent=self,
            )
            return
        customer_id = self._customer_labels.get(self.customer_combo.get())
        if customer_id is None:
            messagebox.showwarning(
                APP_TITLE, "Hãy chọn khách hàng cho đơn hàng.", parent=self
            )
            return
        items = list(self.cart.items())

        def action():
            detail = self.service.create_order(customer_id, items)
            self.cart.clear()
            self.refresh_all()
            messagebox.showinfo(
                APP_TITLE,
                f"Đã tạo đơn hàng {detail.order.code}\n"
                f"Tổng tiền: {money(detail.total)}",
                parent=self,
            )
            self._show_order_detail(detail.order.id)

        self._run(action)

    # ---------- đơn hàng ----------

    def _build_orders_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(tab, text="Đơn hàng")
        toolbar = ttk.Frame(tab)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(toolbar, text="Trạng thái:").pack(side="left")
        self.order_status_filter = ttk.Combobox(
            toolbar, state="readonly", width=20,
            values=["Tất cả", *STATUS_LABELS.values()],
        )
        self.order_status_filter.set("Tất cả")
        self.order_status_filter.pack(side="left", padx=(6, 12))
        self.order_status_filter.bind(
            "<<ComboboxSelected>>", lambda _e: self._refresh_orders()
        )
        ttk.Label(toolbar, text="Tìm mã đơn:").pack(side="left")
        self.order_search = ttk.Entry(toolbar, width=26)
        self.order_search.pack(side="left", padx=(6, 8))
        self.order_search.bind("<Return>", lambda _e: self._refresh_orders())
        ttk.Button(toolbar, text="Tìm", command=self._refresh_orders).pack(side="left")

        list_frame = ttk.Frame(tab)
        list_frame.pack(fill="both", expand=True)
        self.orders_tree = self._make_tree(
            list_frame,
            [("id", "ID", 50), ("code", "Mã đơn", 210),
             ("customer", "Khách hàng", 240), ("status", "Trạng thái", 140),
             ("total", "Tổng tiền", 130), ("created", "Ngày tạo", 170)],
        )
        self.orders_tree.bind("<Double-1>", lambda _e: self._open_selected_order())

        actions = ttk.Frame(tab)
        actions.pack(fill="x", pady=(12, 0))
        ttk.Button(actions, text="Xem chi tiết", command=self._open_selected_order).pack(side="left")
        ttk.Button(
            actions, text="Đánh dấu đã thanh toán",
            command=lambda: self._change_order_status("paid"),
        ).pack(side="left", padx=(8, 0))
        ttk.Button(
            actions, text="Hủy đơn (hoàn tồn kho)",
            command=lambda: self._change_order_status("cancelled"),
        ).pack(side="left", padx=(8, 0))
        ttk.Button(
            actions, text="Xuất hóa đơn .txt", command=self._export_invoice
        ).pack(side="left", padx=(8, 0))
        if self.is_admin:
            ttk.Button(
                actions, text="Xóa đơn", command=self._delete_order
            ).pack(side="left", padx=(8, 0))

    def _refresh_orders(self) -> None:
        if not hasattr(self, "orders_tree"):
            return
        label_to_status = {v: k for k, v in STATUS_LABELS.items()}
        status = label_to_status.get(self.order_status_filter.get())
        user_id = None if self.is_admin else self.current_user.id
        try:
            details = self.service.list_orders(
                user_id=user_id, status=status, keyword=self.order_search.get()
            )
        except Exception as exc:
            self._show_error(exc)
            return
        self.orders_tree.delete(*self.orders_tree.get_children())
        for detail in details:
            order = detail.order
            self.orders_tree.insert(
                "", "end", iid=str(order.id),
                values=(
                    order.id, order.code, detail.customer_email,
                    STATUS_LABELS.get(order.status or "pending", order.status),
                    money(detail.total), order.created_at or "",
                ),
            )

    def _open_selected_order(self) -> None:
        order_id = self._require_selected(self.orders_tree, "đơn hàng")
        if order_id is not None:
            self._show_order_detail(order_id)

    def _show_order_detail(self, order_id: int) -> None:
        try:
            invoice = self.service.invoice_text(order_id)
        except Exception as exc:
            self._show_error(exc)
            return
        dialog = tk.Toplevel(self)
        dialog.title("Chi tiết đơn hàng")
        dialog.geometry("560x520")
        dialog.transient(self)
        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, font=("Consolas", 11), wrap="word")
        text.pack(fill="both", expand=True)
        text.insert("1.0", invoice)
        text.configure(state="disabled")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(
            buttons, text="Lưu hóa đơn .txt",
            command=lambda: self.export_text(f"hoa_don_{order_id}.txt", invoice),
        ).pack(side="left")
        ttk.Button(buttons, text="Đóng", command=dialog.destroy).pack(
            side="right"
        )

    def _change_order_status(self, new_status: str) -> None:
        order_id = self._require_selected(self.orders_tree, "đơn hàng")
        if order_id is None:
            return
        if new_status == "cancelled" and not messagebox.askyesno(
            APP_TITLE,
            "Hủy đơn sẽ hoàn lại tồn kho cho các sản phẩm trong đơn.\n"
            "Bạn chắc chắn muốn hủy?",
            parent=self,
        ):
            return
        def action():
            self.service.update_order_status(order_id, new_status)
            self.refresh_all()
        self._run(
            action,
            f"Đã chuyển đơn sang trạng thái '{STATUS_LABELS[new_status]}'.",
        )

    def _delete_order(self) -> None:
        order_id = self._require_selected(self.orders_tree, "đơn hàng")
        if order_id is None:
            return
        if not messagebox.askyesno(
            APP_TITLE,
            "Xóa hẳn đơn hàng này? Đơn chưa hủy sẽ được hoàn tồn kho trước.",
            parent=self,
        ):
            return
        def action():
            self.service.delete_order(order_id)
            self.refresh_all()
        self._run(action, "Đã xóa đơn hàng.")

    def _export_invoice(self) -> None:
        order_id = self._require_selected(self.orders_tree, "đơn hàng")
        if order_id is None:
            return
        try:
            invoice = self.service.invoice_text(order_id)
        except Exception as exc:
            self._show_error(exc)
            return
        self.export_text(f"hoa_don_{order_id}.txt", invoice)

    # ---------- người dùng (admin) ----------

    def _build_users_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(tab, text="Người dùng")
        toolbar = ttk.Frame(tab)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(toolbar, text="Tìm theo email:").pack(side="left")
        self.user_search = ttk.Entry(toolbar, width=32)
        self.user_search.pack(side="left", padx=(6, 8))
        self.user_search.bind("<Return>", lambda _e: self._refresh_users())
        ttk.Button(toolbar, text="Tìm", command=self._refresh_users).pack(side="left")

        body = ttk.Frame(tab)
        body.pack(fill="both", expand=True)
        list_frame = ttk.Frame(body)
        list_frame.pack(side="left", fill="both", expand=True)
        self.users_tree = self._make_tree(
            list_frame,
            [("id", "ID", 60), ("email", "Email", 320), ("role", "Vai trò", 140)],
        )
        self.users_tree.bind("<<TreeviewSelect>>", self._on_user_selected)

        form = ttk.Frame(body, style="Card.TFrame", padding=14)
        form.pack(side="right", fill="y", padx=(14, 0))
        ttk.Label(form, text="Thông tin người dùng", style="Card.TLabel").pack(anchor="w")
        ttk.Label(form, text="Email", style="Card.TLabel").pack(anchor="w", pady=(10, 2))
        self.user_email = ttk.Entry(form, width=34)
        self.user_email.pack(fill="x")
        ttk.Label(
            form, text="Mật khẩu (để trống nếu không đổi khi cập nhật)",
            style="Card.TLabel",
        ).pack(anchor="w", pady=(10, 2))
        self.user_password = ttk.Entry(form, width=34, show="*")
        self.user_password.pack(fill="x")
        ttk.Label(form, text="Vai trò", style="Card.TLabel").pack(anchor="w", pady=(10, 2))
        self.user_role = ttk.Combobox(
            form, state="readonly", width=32, values=["user", "admin"]
        )
        self.user_role.set("user")
        self.user_role.pack(fill="x")
        for text, command in [
            ("Thêm người dùng", self._create_user),
            ("Cập nhật", self._update_user),
            ("Xóa", self._delete_user),
            ("Làm trống biểu mẫu", self._clear_user_form),
        ]:
            ttk.Button(form, text=text, command=command).pack(fill="x", pady=(10, 0))

    def _refresh_users(self) -> None:
        if not hasattr(self, "users_tree"):
            return
        try:
            users = self.service.list_users(self.user_search.get())
        except Exception as exc:
            self._show_error(exc)
            return
        self.users_tree.delete(*self.users_tree.get_children())
        for user in users:
            self.users_tree.insert(
                "", "end", iid=str(user.id),
                values=(user.id, user.email, user.role),
            )

    def _on_user_selected(self, _event=None) -> None:
        user_id = self._selected_id(self.users_tree)
        user = next((u for u in self.users_cache if u.id == user_id), None)
        if user is None:
            return
        self.user_email.delete(0, "end")
        self.user_email.insert(0, user.email)
        self.user_password.delete(0, "end")
        self.user_role.set(user.role)

    def _create_user(self) -> None:
        def action():
            self.service.register(
                self.user_email.get(), self.user_password.get(),
                self.user_role.get(),
            )
            self._clear_user_form()
            self.refresh_all()
        self._run(action, "Đã thêm người dùng.")

    def _update_user(self) -> None:
        user_id = self._require_selected(self.users_tree, "người dùng")
        if user_id is None:
            return
        def action():
            self.service.update_user(
                user_id, self.user_email.get(), self.user_role.get(),
                self.user_password.get(),
            )
            self.refresh_all()
        self._run(action, "Đã cập nhật người dùng.")

    def _delete_user(self) -> None:
        user_id = self._require_selected(self.users_tree, "người dùng")
        if user_id is None:
            return
        if user_id == self.current_user.id:
            messagebox.showwarning(
                APP_TITLE, "Bạn không thể xóa chính tài khoản đang đăng nhập.",
                parent=self,
            )
            return
        if not messagebox.askyesno(
            APP_TITLE,
            "Xóa người dùng sẽ xóa luôn các đơn hàng của họ.\n"
            "Bạn chắc chắn muốn xóa?",
            parent=self,
        ):
            return
        def action():
            self.service.delete_user(user_id)
            self._clear_user_form()
            self.refresh_all()
        self._run(action, "Đã xóa người dùng.")

    def _clear_user_form(self) -> None:
        self.user_email.delete(0, "end")
        self.user_password.delete(0, "end")
        self.user_role.set("user")

    # ---------- báo cáo ----------

    def _build_reports_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(tab, text="Báo cáo")
        ttk.Label(tab, text="Báo cáo tổng quan", style="Heading.TLabel").pack(anchor="w")
        self.report_text = tk.Text(
            tab, font=("Consolas", 11), wrap="word", height=24
        )
        self.report_text.pack(fill="both", expand=True, pady=(10, 12))
        actions = ttk.Frame(tab)
        actions.pack(fill="x")
        ttk.Button(actions, text="Làm mới báo cáo",
                   command=self._refresh_report_preview).pack(side="left")
        ttk.Button(
            actions, text="Xuất báo cáo .txt",
            command=lambda: self.export_text(
                "bao_cao_e_shop.txt", self.service.report_text()
            ),
        ).pack(side="left", padx=(8, 0))
        ttk.Button(
            actions, text="Xuất sản phẩm .csv",
            command=lambda: self.export_text(
                "san_pham.csv", self.service.products_csv()
            ),
        ).pack(side="left", padx=(8, 0))
        ttk.Button(
            actions, text="Xuất đơn hàng .csv",
            command=lambda: self.export_text(
                "don_hang.csv", self.service.orders_csv()
            ),
        ).pack(side="left", padx=(8, 0))

    def _refresh_report_preview(self) -> None:
        if not hasattr(self, "report_text"):
            return
        try:
            content = self.service.report_text()
        except Exception:
            content = "Chưa tải được báo cáo. Hãy kiểm tra kết nối database."
        self._set_text(self.report_text, content)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ứng dụng Desktop e_shop")
    parser.add_argument(
        "--seed-demo", action="store_true",
        help="Tạo dữ liệu mẫu (nếu chưa có sản phẩm) trước khi mở ứng dụng",
    )
    args = parser.parse_args(argv)
    service = ShopService()
    if args.seed_demo:
        service.ensure_default_admin()
        service.seed_demo_data()
    app = ShopApp(service)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
