"""Ứng dụng Web e_shop — Python thuần, không framework, không ORM.

Chạy:  py web_app.py            (mở http://127.0.0.1:8000)
       py web_app.py --seed-demo --port 8000

Chỉ dùng thư viện chuẩn (http.server) cho tầng Web và dùng lại toàn bộ
tầng nghiệp vụ services.ShopService + DAO viết tay của ứng dụng Desktop,
nên Web và Desktop dùng chung một database e_shop trong XAMPP.
"""

from __future__ import annotations

import argparse
import html
import secrets
import threading
import webbrowser
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Optional
from urllib.parse import parse_qs, quote, urlparse

from services import STATUS_LABELS, ShopError, ShopService, money

SESSION_COOKIE = "eshop_session"


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


@dataclass
class Response:
    status: int = 200
    body: bytes = b""
    content_type: str = "text/html; charset=utf-8"
    headers: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class Session:
    user_id: Optional[int] = None
    email: str = ""
    role: str = ""
    csrf: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    cart: dict[int, int] = field(default_factory=dict)
    flash: str = ""
    flash_kind: str = "ok"

    @property
    def logged_in(self) -> bool:
        return self.user_id is not None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def cart_count(self) -> int:
        return sum(self.cart.values())


CSS = """
*{box-sizing:border-box}body{margin:0;font-family:'Segoe UI',system-ui,sans-serif;
background:#f4f6fb;color:#17233b}a{color:#2563eb;text-decoration:none}
header{position:sticky;top:0;z-index:10;background:linear-gradient(90deg,#0f2a5c,#2563eb);
color:#fff;box-shadow:0 4px 18px rgba(15,42,92,.25)}
.nav{max-width:1180px;margin:auto;display:flex;align-items:center;gap:18px;
padding:14px 20px;flex-wrap:wrap}.logo{font-size:24px;font-weight:800;color:#fff}
.logo span{color:#7dd3fc}.nav a{color:#dbeafe;font-weight:600}.nav a:hover{color:#fff}
.nav .spacer{flex:1}.cart-link{background:#f59e0b;color:#1f2937!important;
padding:8px 14px;border-radius:999px}.user-chip{background:rgba(255,255,255,.16);
padding:7px 12px;border-radius:999px;font-size:14px}
main{max-width:1180px;margin:auto;padding:26px 20px 60px}
.hero{background:linear-gradient(120deg,#0f2a5c,#2563eb 55%,#0ea5e9);color:#fff;
border-radius:24px;padding:42px 40px;margin-bottom:26px;
box-shadow:0 18px 40px rgba(37,99,235,.28)}
.hero h1{margin:0 0 10px;font-size:40px}.hero p{margin:0 0 22px;color:#dbeafe;font-size:17px}
.search{display:flex;gap:10px;flex-wrap:wrap}.search input,.search select{
padding:12px 16px;border:0;border-radius:12px;font-size:15px;min-width:220px}
.btn{display:inline-block;background:#2563eb;color:#fff;border:0;cursor:pointer;
padding:11px 20px;border-radius:12px;font-weight:700;font-size:15px}
.btn:hover{background:#1d4ed8}.btn.amber{background:#f59e0b;color:#1f2937}
.btn.amber:hover{background:#d97706}.btn.ghost{background:#e8eefc;color:#1e40af}
.btn.danger{background:#dc2626}.btn.small{padding:7px 13px;font-size:14px;border-radius:9px}
.chips{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 20px}
.chip{background:#fff;border:1px solid #d7e0f2;padding:8px 16px;border-radius:999px;
font-weight:600;color:#334155}.chip.active{background:#2563eb;color:#fff;border-color:#2563eb}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:20px}
.card{background:#fff;border-radius:18px;padding:22px;box-shadow:0 8px 24px rgba(15,42,92,.08);
display:flex;flex-direction:column;gap:8px}
.thumb{height:120px;border-radius:14px;display:flex;align-items:center;justify-content:center;
font-size:52px;background:linear-gradient(135deg,#dbeafe,#e0f2fe)}
.card h3{margin:4px 0 0;font-size:19px}.muted{color:#64748b}.price{font-size:21px;
font-weight:800;color:#dc2626}.badge{display:inline-block;padding:3px 10px;border-radius:999px;
font-size:12px;font-weight:700;background:#dcfce7;color:#166534}
.badge.low{background:#fef3c7;color:#92400e}.badge.out{background:#fee2e2;color:#991b1b}
.badge.pending{background:#fef3c7;color:#92400e}.badge.paid{background:#dcfce7;color:#166534}
.badge.cancelled{background:#fee2e2;color:#991b1b}
.panel{background:#fff;border-radius:18px;padding:26px;box-shadow:0 8px 24px rgba(15,42,92,.08)}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:11px 10px;
border-bottom:1px solid #e8edf6}th{color:#64748b;font-size:13px;text-transform:uppercase}
.flash{padding:14px 18px;border-radius:14px;margin-bottom:20px;font-weight:600}
.flash.ok{background:#dcfce7;color:#166534}.flash.error{background:#fee2e2;color:#991b1b}
.form{max-width:460px;margin:auto}.form.wide{max-width:720px}
label{display:block;font-weight:700;margin:14px 0 6px}
input,select,textarea{width:100%;padding:11px 14px;border:1px solid #cbd5e1;
border-radius:11px;font-size:15px;font-family:inherit;background:#fff}
.row{display:flex;gap:14px;flex-wrap:wrap}.row>*{flex:1}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:18px;
margin-bottom:24px}.stat{background:#fff;border-radius:18px;padding:22px;
box-shadow:0 8px 24px rgba(15,42,92,.08)}.stat b{display:block;font-size:30px;color:#1d4ed8}
.stat span{color:#64748b;font-weight:600}
.detail{display:grid;grid-template-columns:1fr 1.2fr;gap:28px}
@media(max-width:760px){.detail{grid-template-columns:1fr}.hero h1{font-size:30px}}
.total{font-size:24px;font-weight:800;text-align:right;margin:18px 0}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:16px}
footer{text-align:center;color:#94a3b8;padding:26px}
.qty{width:84px}.inline{display:inline}
"""

ICONS = ["📱", "💻", "🎧", "⌚", "🖱️", "⌨️", "📷", "🎮"]


class WebApp:
    """Logic Web tách khỏi socket để test được không cần mở cổng."""

    def __init__(self, service_factory: Callable[[], ShopService] = ShopService):
        self.service_factory = service_factory
        self.sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    # ---------- hạ tầng ----------

    def _session(self, cookies: dict[str, str]) -> tuple[str, Session, bool]:
        token = cookies.get(SESSION_COOKIE, "")
        with self._lock:
            if token in self.sessions:
                return token, self.sessions[token], False
            token = secrets.token_urlsafe(32)
            session = Session()
            self.sessions[token] = session
            return token, session, True

    def handle(self, method: str, raw_path: str,
               form: Optional[dict[str, str]] = None,
               cookies: Optional[dict[str, str]] = None) -> Response:
        form = form or {}
        parsed = urlparse(raw_path)
        path = parsed.path.rstrip("/") or "/"
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        token, session, is_new = self._session(cookies or {})
        try:
            if method == "POST" and form.get("csrf") != session.csrf:
                response = self._page(session, "Lỗi bảo mật",
                                      "<div class='panel'><h2>Phiên làm việc đã hết hạn</h2>"
                                      "<p>Hãy tải lại trang và thử lại.</p></div>", 400)
            else:
                response = self._route(method, path, query, form, session)
        except ShopError as exc:
            session.flash, session.flash_kind = str(exc), "error"
            response = self._redirect(form.get("back") or "/")
        except Exception:
            response = self._page(
                session, "Lỗi hệ thống",
                "<div class='panel'><h2>Chưa kết nối được database</h2>"
                "<p>Hãy kiểm tra MySQL trong XAMPP đã Start và đã chạy "
                "<code>migration.sql</code> chưa, rồi tải lại trang.</p></div>", 500)
        if is_new:
            response.headers.append(
                ("Set-Cookie",
                 f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax"))
        return response

    def _redirect(self, location: str) -> Response:
        return Response(303, b"", headers=[("Location", location)])

    def _csrf(self, session: Session) -> str:
        return f'<input type="hidden" name="csrf" value="{esc(session.csrf)}">'

    def _page(self, session: Session, title: str, content: str,
              status: int = 200) -> Response:
        flash = ""
        if session.flash:
            flash = (f"<div class='flash {esc(session.flash_kind)}'>"
                     f"{esc(session.flash)}</div>")
            session.flash = ""
        if session.logged_in:
            account = (f"<span class='user-chip'>{esc(session.email)}"
                       f"{' · Admin' if session.is_admin else ''}</span>"
                       f"<a href='/orders'>Đơn hàng</a>"
                       + ("<a href='/admin'>Quản trị</a>" if session.is_admin else "")
                       + "<a href='/account'>Tài khoản</a>"
                       f"<form class='inline' method='post' action='/logout'>"
                       f"{self._csrf(session)}<button class='btn small ghost'>"
                       f"Đăng xuất</button></form>")
        else:
            account = "<a href='/login'>Đăng nhập</a><a href='/register'>Đăng ký</a>"
        body = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · e_shop</title><style>{CSS}</style></head><body>
<header><nav class="nav"><a class="logo" href="/">e<span>_shop</span></a>
<a href="/">Trang chủ</a><span class="spacer"></span>{account}
<a class="cart-link" href="/cart">🛒 Giỏ hàng ({session.cart_count})</a>
</nav></header><main>{flash}{content}</main>
<footer>e_shop · Python thuần, DAO viết tay, không ORM</footer></body></html>"""
        return Response(status, body.encode("utf-8"))

    def _require_login(self, session: Session) -> Optional[Response]:
        if session.logged_in:
            return None
        session.flash = "Hãy đăng nhập để tiếp tục."
        session.flash_kind = "error"
        return self._redirect("/login")

    def _require_admin(self, session: Session) -> Optional[Response]:
        blocked = self._require_login(session)
        if blocked:
            return blocked
        if not session.is_admin:
            return self._page(session, "Không có quyền",
                              "<div class='panel'><h2>Chỉ quản trị viên</h2>"
                              "<p>Tài khoản của bạn không có quyền vào khu vực này.</p></div>",
                              403)
        return None

    @staticmethod
    def _int(value, default: int = 0) -> int:
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _price(value) -> Decimal:
        text = str(value or "").strip().replace(".", "").replace(",", ".")
        try:
            return Decimal(text)
        except InvalidOperation:
            raise ShopError("Giá phải là một con số, ví dụ 22990000.")

    # ---------- định tuyến ----------

    def _route(self, method, path, query, form, session) -> Response:
        svc = self.service_factory()
        routes = {
            ("GET", "/"): lambda: self._home(svc, session, query),
            ("GET", "/product"): lambda: self._product(svc, session, query),
            ("GET", "/cart"): lambda: self._cart(svc, session),
            ("POST", "/cart/add"): lambda: self._cart_add(session, form),
            ("POST", "/cart/update"): lambda: self._cart_update(session, form),
            ("POST", "/checkout"): lambda: self._checkout(svc, session),
            ("GET", "/login"): lambda: self._auth_form(session, login=True),
            ("POST", "/login"): lambda: self._login(svc, session, form),
            ("GET", "/register"): lambda: self._auth_form(session, login=False),
            ("POST", "/register"): lambda: self._register(svc, session, form),
            ("POST", "/logout"): lambda: self._logout(session),
            ("GET", "/account"): lambda: self._account(session),
            ("POST", "/account/password"): lambda: self._change_password(svc, session, form),
            ("GET", "/orders"): lambda: self._orders(svc, session, query),
            ("GET", "/order"): lambda: self._order_detail(svc, session, query),
            ("POST", "/order/status"): lambda: self._order_status(svc, session, form),
            ("GET", "/order/invoice"): lambda: self._invoice(svc, session, query),
            ("GET", "/admin"): lambda: self._admin(svc, session),
            ("POST", "/admin/seed"): lambda: self._seed(svc, session),
            ("GET", "/admin/products"): lambda: self._admin_products(svc, session, query),
            ("POST", "/admin/products/save"): lambda: self._save_product(svc, session, form),
            ("POST", "/admin/products/delete"): lambda: self._delete_product(svc, session, form),
            ("GET", "/admin/categories"): lambda: self._admin_categories(svc, session, query),
            ("POST", "/admin/categories/save"): lambda: self._save_category(svc, session, form),
            ("POST", "/admin/categories/delete"): lambda: self._delete_category(svc, session, form),
            ("GET", "/admin/users"): lambda: self._admin_users(svc, session, query),
            ("POST", "/admin/users/save"): lambda: self._save_user(svc, session, form),
            ("POST", "/admin/users/delete"): lambda: self._delete_user(svc, session, form),
            ("GET", "/admin/report"): lambda: self._download(svc, session, "report"),
            ("GET", "/admin/products.csv"): lambda: self._download(svc, session, "products"),
            ("GET", "/admin/orders.csv"): lambda: self._download(svc, session, "orders"),
        }
        handler = routes.get((method, path))
        if handler is None:
            return self._page(session, "Không tìm thấy",
                              "<div class='panel'><h2>404</h2>"
                              "<p>Trang bạn tìm không tồn tại.</p></div>", 404)
        return handler()

    # ---------- cửa hàng ----------

    def _home(self, svc, session, query) -> Response:
        keyword = query.get("q", "")
        category_id = self._int(query.get("category")) or None
        categories = svc.list_categories()
        products = svc.list_products(keyword, category_id)
        cat_name = {c.id: c.name for c in categories}
        chips = [f"<a class='chip{' active' if not category_id else ''}' href='/'>Tất cả</a>"]
        for c in categories:
            active = " active" if category_id == c.id else ""
            chips.append(f"<a class='chip{active}' href='/?category={c.id}'>{esc(c.name)}</a>")
        cards = []
        for i, p in enumerate(products):
            if p.quantity <= 0:
                badge = "<span class='badge out'>Hết hàng</span>"
                button = "<button class='btn ghost' disabled>Hết hàng</button>"
            else:
                badge = (f"<span class='badge{' low' if p.quantity <= 5 else ''}'>"
                         f"Còn {p.quantity}</span>")
                button = (f"<form method='post' action='/cart/add'>{self._csrf(session)}"
                          f"<input type='hidden' name='product_id' value='{p.id}'>"
                          f"<input type='hidden' name='quantity' value='1'>"
                          f"<button class='btn amber'>Thêm vào giỏ</button></form>")
            cards.append(f"""<article class="card">
<div class="thumb">{ICONS[i % len(ICONS)]}</div>
<div><span class="muted">{esc(cat_name.get(p.category_id, ''))}</span> {badge}</div>
<h3><a href="/product?id={p.id}">{esc(p.name)}</a></h3>
<p class="muted">{esc(p.description or '')}</p>
<div class="price">{esc(money(p.price))}</div>{button}</article>""")
        listing = ("<div class='grid'>" + "".join(cards) + "</div>") if cards else \
            "<div class='panel'><h2>Chưa có sản phẩm nào</h2><p>Hãy đăng nhập admin và tạo dữ liệu mẫu ở trang Quản trị.</p></div>"
        content = f"""<section class="hero"><h1>Mua sắm công nghệ, giá rõ ràng</h1>
<p>Điện thoại, laptop và phụ kiện chính hãng — đặt hàng trong vài cú bấm.</p>
<form class="search" method="get" action="/">
<input name="q" value="{esc(keyword)}" placeholder="Tìm sản phẩm...">
<button class="btn amber">Tìm kiếm</button></form></section>
<div class="chips">{''.join(chips)}</div>{listing}"""
        return self._page(session, "Trang chủ", content)

    def _product(self, svc, session, query) -> Response:
        product = svc.get_product(self._int(query.get("id")), count_view=True)
        categories = {c.id: c.name for c in svc.list_categories()}
        icon = ICONS[(product.id or 0) % len(ICONS)]
        buy = ""
        if product.quantity > 0:
            buy = f"""<form method="post" action="/cart/add">{self._csrf(session)}
<input type="hidden" name="product_id" value="{product.id}">
<label>Số lượng</label><input class="qty" type="number" name="quantity"
value="1" min="1" max="{product.quantity}">
<div class="actions"><button class="btn amber">Thêm vào giỏ hàng</button></div></form>"""
        else:
            buy = "<p><span class='badge out'>Hết hàng</span></p>"
        content = f"""<div class="panel detail">
<div class="thumb" style="height:320px;font-size:110px">{icon}</div>
<div><p class="muted">{esc(categories.get(product.category_id, ''))} ·
{product.view or 0} lượt xem</p><h1>{esc(product.name)}</h1>
<p>{esc(product.description or 'Chưa có mô tả.')}</p>
<div class="price">{esc(money(product.price))}</div>
<p>Còn <b>{product.quantity}</b> sản phẩm trong kho.</p>{buy}</div></div>"""
        return self._page(session, product.name, content)

    # ---------- giỏ hàng & đặt hàng ----------

    def _cart_add(self, session, form) -> Response:
        product_id = self._int(form.get("product_id"))
        quantity = max(1, self._int(form.get("quantity"), 1))
        if product_id:
            session.cart[product_id] = session.cart.get(product_id, 0) + quantity
            session.flash = "Đã thêm sản phẩm vào giỏ hàng."
            session.flash_kind = "ok"
        return self._redirect("/cart")

    def _cart_update(self, session, form) -> Response:
        for key, value in form.items():
            if key.startswith("qty_"):
                product_id = self._int(key[4:])
                quantity = self._int(value)
                if quantity <= 0:
                    session.cart.pop(product_id, None)
                else:
                    session.cart[product_id] = quantity
        session.flash = "Đã cập nhật giỏ hàng."
        session.flash_kind = "ok"
        return self._redirect("/cart")

    def _cart(self, svc, session) -> Response:
        if not session.cart:
            return self._page(session, "Giỏ hàng",
                              "<div class='panel'><h2>Giỏ hàng đang trống</h2>"
                              "<p><a class='btn' href='/'>Tiếp tục mua sắm</a></p></div>")
        rows, total = [], Decimal("0")
        for product_id, quantity in list(session.cart.items()):
            try:
                product = svc.get_product(product_id)
            except ShopError:
                session.cart.pop(product_id, None)
                continue
            amount = Decimal(quantity) * Decimal(str(product.price))
            total += amount
            rows.append(f"""<tr><td><a href="/product?id={product.id}">{esc(product.name)}</a></td>
<td>{esc(money(product.price))}</td>
<td><input class="qty" type="number" min="0" name="qty_{product.id}" value="{quantity}"></td>
<td>{esc(money(amount))}</td></tr>""")
        checkout = ""
        if session.logged_in:
            checkout = (f"<form method='post' action='/checkout'>{self._csrf(session)}"
                        "<button class='btn amber'>Đặt hàng ngay</button></form>")
        else:
            checkout = "<a class='btn amber' href='/login'>Đăng nhập để đặt hàng</a>"
        content = f"""<div class="panel"><h1>Giỏ hàng</h1>
<form method="post" action="/cart/update">{self._csrf(session)}
<table><tr><th>Sản phẩm</th><th>Đơn giá</th><th>Số lượng</th><th>Thành tiền</th></tr>
{''.join(rows)}</table>
<p class="muted">Đặt số lượng = 0 để xóa khỏi giỏ.</p>
<button class="btn ghost small">Cập nhật giỏ</button></form>
<div class="total">Tổng tiền: {esc(money(total))}</div>
<div class="actions">{checkout}<a class="btn ghost" href="/">Mua thêm</a></div></div>"""
        return self._page(session, "Giỏ hàng", content)

    def _checkout(self, svc, session) -> Response:
        blocked = self._require_login(session)
        if blocked:
            return blocked
        detail = svc.create_order(session.user_id, list(session.cart.items()))
        session.cart.clear()
        session.flash = (f"Đặt hàng thành công! Mã đơn {detail.order.code}, "
                         f"tổng tiền {money(detail.total)}.")
        session.flash_kind = "ok"
        return self._redirect(f"/order?id={detail.order.id}")

    # ---------- tài khoản ----------

    def _auth_form(self, session, *, login: bool) -> Response:
        if session.logged_in:
            return self._redirect("/")
        title = "Đăng nhập" if login else "Đăng ký tài khoản"
        action = "/login" if login else "/register"
        hint = ("<p class='muted'>Tài khoản quản trị mặc định: "
                "<code>admin@eshop.local</code> / <code>admin123</code></p>") if login else ""
        content = f"""<div class="panel form"><h1>{title}</h1>{hint}
<form method="post" action="{action}">{self._csrf(session)}
<label>Email</label><input type="email" name="email" required autofocus>
<label>Mật khẩu</label><input type="password" name="password" required>
<div class="actions"><button class="btn">{title}</button></div></form></div>"""
        return self._page(session, title, content)

    def _login(self, svc, session, form) -> Response:
        user = svc.authenticate(form.get("email", ""), form.get("password", ""))
        if user is None:
            session.flash = "Email hoặc mật khẩu không đúng."
            session.flash_kind = "error"
            return self._redirect("/login")
        session.user_id, session.email, session.role = user.id, user.email, user.role
        session.csrf = secrets.token_urlsafe(24)
        session.flash = f"Xin chào {user.email}!"
        session.flash_kind = "ok"
        return self._redirect("/admin" if session.is_admin else "/")

    def _register(self, svc, session, form) -> Response:
        user = svc.register(form.get("email", ""), form.get("password", ""))
        session.user_id, session.email, session.role = user.id, user.email, user.role
        session.csrf = secrets.token_urlsafe(24)
        session.flash = "Đăng ký thành công, chào mừng bạn đến e_shop!"
        session.flash_kind = "ok"
        return self._redirect("/")

    def _logout(self, session) -> Response:
        session.user_id, session.email, session.role = None, "", ""
        session.cart.clear()
        session.csrf = secrets.token_urlsafe(24)
        session.flash = "Đã đăng xuất."
        session.flash_kind = "ok"
        return self._redirect("/")

    def _account(self, session) -> Response:
        blocked = self._require_login(session)
        if blocked:
            return blocked
        content = f"""<div class="panel form"><h1>Tài khoản</h1>
<p>Email: <b>{esc(session.email)}</b><br>Vai trò: <b>{esc(session.role)}</b></p>
<h2>Đổi mật khẩu</h2>
<form method="post" action="/account/password">{self._csrf(session)}
<label>Mật khẩu hiện tại</label><input type="password" name="old_password" required>
<label>Mật khẩu mới</label><input type="password" name="new_password" required>
<div class="actions"><button class="btn">Đổi mật khẩu</button></div></form></div>"""
        return self._page(session, "Tài khoản", content)

    def _change_password(self, svc, session, form) -> Response:
        blocked = self._require_login(session)
        if blocked:
            return blocked
        svc.change_password(session.user_id, form.get("old_password", ""),
                            form.get("new_password", ""))
        session.flash = "Đã đổi mật khẩu thành công."
        session.flash_kind = "ok"
        return self._redirect("/account")

    # ---------- đơn hàng ----------

    def _status_badge(self, status: str) -> str:
        status = status or "pending"
        return (f"<span class='badge {esc(status)}'>"
                f"{esc(STATUS_LABELS.get(status, status))}</span>")

    def _orders(self, svc, session, query) -> Response:
        blocked = self._require_login(session)
        if blocked:
            return blocked
        status = query.get("status") or None
        details = svc.list_orders(
            user_id=None if session.is_admin else session.user_id,
            status=status if status in STATUS_LABELS else None,
            keyword=query.get("q", ""))
        rows = "".join(
            f"<tr><td><a href='/order?id={d.order.id}'>{esc(d.order.code)}</a></td>"
            f"<td>{esc(d.customer_email)}</td><td>{self._status_badge(d.order.status)}</td>"
            f"<td>{esc(money(d.total))}</td><td>{esc(d.order.created_at or '')}</td></tr>"
            for d in details)
        options = "<option value=''>Tất cả trạng thái</option>" + "".join(
            f"<option value='{k}'{' selected' if status == k else ''}>{esc(v)}</option>"
            for k, v in STATUS_LABELS.items())
        content = f"""<div class="panel"><h1>{'Tất cả đơn hàng' if session.is_admin else 'Đơn hàng của tôi'}</h1>
<form class="search" method="get" action="/orders">
<input name="q" value="{esc(query.get('q', ''))}" placeholder="Tìm mã đơn...">
<select name="status">{options}</select><button class="btn">Lọc</button></form>
<table><tr><th>Mã đơn</th><th>Khách hàng</th><th>Trạng thái</th><th>Tổng tiền</th><th>Ngày tạo</th></tr>
{rows or "<tr><td colspan='5'>Chưa có đơn hàng nào.</td></tr>"}</table></div>"""
        return self._page(session, "Đơn hàng", content)

    def _owned_order(self, svc, session, order_id: int):
        detail = svc.get_order_detail(order_id)
        if not session.is_admin and detail.order.user_id != session.user_id:
            raise ShopError("Bạn không có quyền xem đơn hàng này.")
        return detail

    def _order_detail(self, svc, session, query) -> Response:
        blocked = self._require_login(session)
        if blocked:
            return blocked
        detail = self._owned_order(svc, session, self._int(query.get("id")))
        products = {p.id: p.name for p in svc.list_products()}
        rows = "".join(
            f"<tr><td>{esc(products.get(i.product_id, '#' + str(i.product_id)))}</td>"
            f"<td>{i.quantity}</td><td>{esc(money(i.price))}</td>"
            f"<td>{esc(money(Decimal(i.quantity) * Decimal(str(i.price))))}</td></tr>"
            for i in detail.items)
        actions = [f"<a class='btn ghost' href='/order/invoice?id={detail.order.id}'>"
                   "Tải hóa đơn .txt</a>"]
        status = detail.order.status or "pending"
        if status == "pending":
            actions.append(self._status_form(session, detail.order.id, "paid",
                                             "Đánh dấu đã thanh toán", "btn"))
        if status in ("pending", "paid"):
            actions.append(self._status_form(session, detail.order.id, "cancelled",
                                             "Hủy đơn (hoàn tồn kho)", "btn danger"))
        content = f"""<div class="panel"><h1>Đơn {esc(detail.order.code)}</h1>
<p>Khách hàng: <b>{esc(detail.customer_email)}</b> · {self._status_badge(status)} ·
{esc(detail.order.created_at or '')}</p>
<table><tr><th>Sản phẩm</th><th>Số lượng</th><th>Đơn giá</th><th>Thành tiền</th></tr>{rows}</table>
<div class="total">Tổng tiền: {esc(money(detail.total))}</div>
<div class="actions">{''.join(actions)}</div></div>"""
        return self._page(session, f"Đơn {detail.order.code}", content)

    def _status_form(self, session, order_id, status, label, css) -> str:
        return (f"<form class='inline' method='post' action='/order/status'>"
                f"{self._csrf(session)}<input type='hidden' name='order_id' value='{order_id}'>"
                f"<input type='hidden' name='status' value='{status}'>"
                f"<button class='{css}'>{esc(label)}</button></form>")

    def _order_status(self, svc, session, form) -> Response:
        blocked = self._require_login(session)
        if blocked:
            return blocked
        order_id = self._int(form.get("order_id"))
        self._owned_order(svc, session, order_id)
        detail = svc.update_order_status(order_id, form.get("status", ""))
        session.flash = (f"Đơn {detail.order.code} đã chuyển sang "
                         f"'{STATUS_LABELS[detail.order.status]}'.")
        session.flash_kind = "ok"
        return self._redirect(f"/order?id={order_id}")

    def _invoice(self, svc, session, query) -> Response:
        blocked = self._require_login(session)
        if blocked:
            return blocked
        order_id = self._int(query.get("id"))
        self._owned_order(svc, session, order_id)
        text = svc.invoice_text(order_id)
        return Response(200, text.encode("utf-8-sig"), "text/plain; charset=utf-8",
                        [("Content-Disposition",
                          f"attachment; filename=hoa_don_{order_id}.txt")])

    # ---------- quản trị ----------

    def _admin_nav(self) -> str:
        return ("<div class='chips'><a class='chip' href='/admin'>Tổng quan</a>"
                "<a class='chip' href='/admin/products'>Sản phẩm</a>"
                "<a class='chip' href='/admin/categories'>Danh mục</a>"
                "<a class='chip' href='/admin/users'>Người dùng</a>"
                "<a class='chip' href='/orders'>Đơn hàng</a></div>")

    def _admin(self, svc, session) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        s = svc.dashboard()
        low = "".join(f"<tr><td>{esc(p.name)}</td><td>{p.quantity}</td></tr>"
                      for p in s.low_stock_products) or \
            "<tr><td colspan='2'>Không có sản phẩm sắp hết.</td></tr>"
        recent = "".join(
            f"<tr><td><a href='/order?id={o.id}'>{esc(o.code)}</a></td>"
            f"<td>{self._status_badge(o.status)}</td><td>{esc(o.created_at or '')}</td></tr>"
            for o in s.recent_orders) or "<tr><td colspan='3'>Chưa có đơn.</td></tr>"
        content = f"""{self._admin_nav()}<h1>Tổng quan quản trị</h1>
<div class="stats">
<div class="stat"><b>{esc(money(s.revenue_paid))}</b><span>Doanh thu đã thu</span></div>
<div class="stat"><b>{s.total_orders}</b><span>Đơn hàng ({s.pending_orders} chờ xử lý)</span></div>
<div class="stat"><b>{s.total_products}</b><span>Sản phẩm</span></div>
<div class="stat"><b>{s.total_categories}</b><span>Danh mục</span></div>
<div class="stat"><b>{s.total_users}</b><span>Người dùng</span></div></div>
<div class="row"><div class="panel"><h2>Sắp hết hàng</h2>
<table><tr><th>Sản phẩm</th><th>Tồn kho</th></tr>{low}</table></div>
<div class="panel"><h2>Đơn gần đây</h2>
<table><tr><th>Mã đơn</th><th>Trạng thái</th><th>Ngày tạo</th></tr>{recent}</table></div></div>
<div class="panel" style="margin-top:20px"><h2>Dữ liệu & báo cáo</h2>
<div class="actions">
<form class="inline" method="post" action="/admin/seed">{self._csrf(session)}
<button class="btn amber">Tạo dữ liệu mẫu</button></form>
<a class="btn ghost" href="/admin/report">Báo cáo .txt</a>
<a class="btn ghost" href="/admin/products.csv">Sản phẩm .csv</a>
<a class="btn ghost" href="/admin/orders.csv">Đơn hàng .csv</a></div></div>"""
        return self._page(session, "Quản trị", content)

    def _seed(self, svc, session) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        created = svc.seed_demo_data()
        session.flash = ("Đã tạo dữ liệu mẫu." if created
                         else "Đã có sản phẩm nên không tạo thêm dữ liệu mẫu.")
        session.flash_kind = "ok"
        return self._redirect("/admin")

    def _download(self, svc, session, kind: str) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        files = {
            "report": (svc.report_text(), "bao_cao_e_shop.txt", "text/plain"),
            "products": (svc.products_csv(), "san_pham.csv", "text/csv"),
            "orders": (svc.orders_csv(), "don_hang.csv", "text/csv"),
        }
        text, filename, mime = files[kind]
        return Response(200, text.encode("utf-8-sig"), f"{mime}; charset=utf-8",
                        [("Content-Disposition", f"attachment; filename={filename}")])

    def _delete_form(self, session, action, item_id, label="Xóa") -> str:
        return (f"<form class='inline' method='post' action='{action}' "
                f"onsubmit=\"return confirm('Bạn chắc chắn muốn xóa?')\">"
                f"{self._csrf(session)}<input type='hidden' name='id' value='{item_id}'>"
                f"<button class='btn danger small'>{label}</button></form>")

    def _admin_products(self, svc, session, query) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        categories = svc.list_categories()
        edit = None
        if query.get("edit"):
            try:
                edit = svc.get_product(self._int(query["edit"]))
            except ShopError:
                edit = None
        options = "".join(
            f"<option value='{c.id}'{' selected' if edit and edit.category_id == c.id else ''}>"
            f"{esc(c.name)}</option>" for c in categories)
        cat_name = {c.id: c.name for c in categories}
        rows = "".join(
            f"<tr><td>{esc(p.name)}</td><td>{esc(cat_name.get(p.category_id, ''))}</td>"
            f"<td>{esc(money(p.price))}</td><td>{p.quantity}</td><td>{p.view or 0}</td>"
            f"<td><a class='btn ghost small' href='/admin/products?edit={p.id}'>Sửa</a> "
            f"{self._delete_form(session, '/admin/products/delete', p.id)}</td></tr>"
            for p in svc.list_products(query.get("q", "")))
        content = f"""{self._admin_nav()}
<div class="panel"><h1>{'Sửa sản phẩm' if edit else 'Thêm sản phẩm'}</h1>
<form method="post" action="/admin/products/save">{self._csrf(session)}
<input type="hidden" name="id" value="{edit.id if edit else ''}">
<div class="row"><div><label>Tên sản phẩm</label>
<input name="name" required value="{esc(edit.name if edit else '')}"></div>
<div><label>Danh mục</label><select name="category_id">{options}</select></div></div>
<div class="row"><div><label>Giá (VND)</label>
<input name="price" required value="{esc(int(edit.price) if edit else '')}"></div>
<div><label>Tồn kho</label>
<input type="number" name="quantity" min="0" required value="{edit.quantity if edit else 0}"></div></div>
<label>Mô tả</label><textarea name="description" rows="2">{esc(edit.description if edit else '')}</textarea>
<div class="actions"><button class="btn">{'Cập nhật' if edit else 'Thêm sản phẩm'}</button>
<a class="btn ghost" href="/admin/products">Làm trống</a></div></form></div>
<div class="panel" style="margin-top:20px"><h2>Danh sách sản phẩm</h2>
<table><tr><th>Tên</th><th>Danh mục</th><th>Giá</th><th>Tồn</th><th>Xem</th><th></th></tr>
{rows or "<tr><td colspan='6'>Chưa có sản phẩm.</td></tr>"}</table></div>"""
        return self._page(session, "Quản lý sản phẩm", content)

    def _save_product(self, svc, session, form) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        args = (form.get("name", ""), self._int(form.get("category_id")),
                self._price(form.get("price")), self._int(form.get("quantity")),
                form.get("description", ""))
        if form.get("id"):
            svc.update_product(self._int(form["id"]), *args)
            session.flash = "Đã cập nhật sản phẩm."
        else:
            svc.create_product(*args)
            session.flash = "Đã thêm sản phẩm."
        session.flash_kind = "ok"
        return self._redirect("/admin/products")

    def _delete_product(self, svc, session, form) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        svc.delete_product(self._int(form.get("id")))
        session.flash, session.flash_kind = "Đã xóa sản phẩm.", "ok"
        return self._redirect("/admin/products")

    def _admin_categories(self, svc, session, query) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        categories = svc.list_categories()
        edit = next((c for c in categories
                     if c.id == self._int(query.get("edit"))), None)
        rows = "".join(
            f"<tr><td>{c.id}</td><td>{esc(c.name)}</td><td>{esc(c.thumbnail or '')}</td>"
            f"<td><a class='btn ghost small' href='/admin/categories?edit={c.id}'>Sửa</a> "
            f"{self._delete_form(session, '/admin/categories/delete', c.id)}</td></tr>"
            for c in categories)
        content = f"""{self._admin_nav()}
<div class="panel"><h1>{'Sửa danh mục' if edit else 'Thêm danh mục'}</h1>
<form method="post" action="/admin/categories/save">{self._csrf(session)}
<input type="hidden" name="id" value="{edit.id if edit else ''}">
<div class="row"><div><label>Tên danh mục</label>
<input name="name" required value="{esc(edit.name if edit else '')}"></div>
<div><label>Ảnh đại diện (URL, tùy chọn)</label>
<input name="thumbnail" value="{esc(edit.thumbnail if edit else '')}"></div></div>
<div class="actions"><button class="btn">{'Cập nhật' if edit else 'Thêm danh mục'}</button>
<a class="btn ghost" href="/admin/categories">Làm trống</a></div></form>
<p class="muted">Lưu ý: xóa danh mục sẽ xóa luôn sản phẩm thuộc danh mục đó.</p></div>
<div class="panel" style="margin-top:20px"><h2>Danh sách danh mục</h2>
<table><tr><th>ID</th><th>Tên</th><th>Ảnh</th><th></th></tr>
{rows or "<tr><td colspan='4'>Chưa có danh mục.</td></tr>"}</table></div>"""
        return self._page(session, "Quản lý danh mục", content)

    def _save_category(self, svc, session, form) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        if form.get("id"):
            svc.update_category(self._int(form["id"]), form.get("name", ""),
                                form.get("thumbnail", ""))
            session.flash = "Đã cập nhật danh mục."
        else:
            svc.create_category(form.get("name", ""), form.get("thumbnail", ""))
            session.flash = "Đã thêm danh mục."
        session.flash_kind = "ok"
        return self._redirect("/admin/categories")

    def _delete_category(self, svc, session, form) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        svc.delete_category(self._int(form.get("id")))
        session.flash, session.flash_kind = "Đã xóa danh mục.", "ok"
        return self._redirect("/admin/categories")

    def _admin_users(self, svc, session, query) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        users = svc.list_users(query.get("q", ""))
        edit = next((u for u in svc.list_users()
                     if u.id == self._int(query.get("edit"))), None)
        role_options = "".join(
            f"<option value='{r}'{' selected' if edit and edit.role == r else ''}>{r}</option>"
            for r in ("user", "admin"))
        rows = "".join(
            f"<tr><td>{u.id}</td><td>{esc(u.email)}</td><td>{esc(u.role)}</td>"
            f"<td><a class='btn ghost small' href='/admin/users?edit={u.id}'>Sửa</a> "
            f"{self._delete_form(session, '/admin/users/delete', u.id)}</td></tr>"
            for u in users)
        content = f"""{self._admin_nav()}
<div class="panel"><h1>{'Sửa người dùng' if edit else 'Thêm người dùng'}</h1>
<form method="post" action="/admin/users/save">{self._csrf(session)}
<input type="hidden" name="id" value="{edit.id if edit else ''}">
<div class="row"><div><label>Email</label>
<input type="email" name="email" required value="{esc(edit.email if edit else '')}"></div>
<div><label>Vai trò</label><select name="role">{role_options}</select></div></div>
<label>Mật khẩu{' (để trống nếu không đổi)' if edit else ''}</label>
<input type="password" name="password" {'required' if not edit else ''}>
<div class="actions"><button class="btn">{'Cập nhật' if edit else 'Thêm người dùng'}</button>
<a class="btn ghost" href="/admin/users">Làm trống</a></div></form>
<p class="muted">Xóa người dùng sẽ xóa luôn đơn hàng của họ.</p></div>
<div class="panel" style="margin-top:20px"><h2>Danh sách người dùng</h2>
<table><tr><th>ID</th><th>Email</th><th>Vai trò</th><th></th></tr>
{rows or "<tr><td colspan='4'>Chưa có người dùng.</td></tr>"}</table></div>"""
        return self._page(session, "Quản lý người dùng", content)

    def _save_user(self, svc, session, form) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        if form.get("id"):
            svc.update_user(self._int(form["id"]), form.get("email", ""),
                            form.get("role", "user"), form.get("password", ""))
            session.flash = "Đã cập nhật người dùng."
        else:
            svc.register(form.get("email", ""), form.get("password", ""),
                         form.get("role", "user"))
            session.flash = "Đã thêm người dùng."
        session.flash_kind = "ok"
        return self._redirect("/admin/users")

    def _delete_user(self, svc, session, form) -> Response:
        blocked = self._require_admin(session)
        if blocked:
            return blocked
        user_id = self._int(form.get("id"))
        if user_id == session.user_id:
            raise ShopError("Bạn không thể xóa chính tài khoản đang đăng nhập.")
        svc.delete_user(user_id)
        session.flash, session.flash_kind = "Đã xóa người dùng.", "ok"
        return self._redirect("/admin/users")


# ---------- máy chủ HTTP (thư viện chuẩn) ----------

def make_handler(app: WebApp):
    class Handler(BaseHTTPRequestHandler):
        server_version = "e_shop/1.0"

        def _dispatch(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
            form = {k: v[0] for k, v in parse_qs(raw).items()}
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            cookies = {k: morsel.value for k, morsel in cookie.items()}
            response = app.handle(method, self.path, form, cookies)
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            for name, value in response.headers:
                self.send_header(name, value)
            self.end_headers()
            if response.body:
                self.wfile.write(response.body)

        def do_GET(self):  # noqa: N802
            self._dispatch("GET")

        def do_POST(self):  # noqa: N802
            self._dispatch("POST")

        def log_message(self, format, *args):  # noqa: A002
            print(f"[{self.log_date_time_string()}] {format % args}")

    return Handler


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Ứng dụng Web e_shop")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--seed-demo", action="store_true",
                        help="Tạo dữ liệu mẫu nếu chưa có sản phẩm")
    parser.add_argument("--no-browser", action="store_true",
                        help="Không tự mở trình duyệt")
    args = parser.parse_args(argv)

    service = ShopService()
    try:
        service.ensure_default_admin()
        if args.seed_demo:
            service.seed_demo_data()
    except Exception as exc:
        print(f"Cảnh báo: chưa kết nối được database ({exc}).")
        print("Hãy Start MySQL trong XAMPP và chạy migration.sql, "
              "trang Web vẫn mở để bạn xem thông báo.")

    server = ThreadingHTTPServer((args.host, args.port), make_handler(WebApp()))
    url = f"http://{args.host}:{args.port}"
    print(f"e_shop Web đang chạy tại {url}  (Ctrl+C để dừng)")
    print("Đăng nhập admin: admin@eshop.local / admin123")
    if not args.no_browser:
        threading.Timer(0.6, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng máy chủ Web.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
