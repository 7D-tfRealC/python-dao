# python-dao

Ứng dụng quản lý bán hàng `e_shop` hoàn chỉnh với cả bản **Desktop**
(`app.py`, Tkinter) và bản **Web** (`web_app.py`, mở bằng trình duyệt),
xây trên bản DAO (Data Access Object) thuần Python tự viết toàn bộ câu
SQL, **không dùng thư viện ORM** (không SQLAlchemy, không Django ORM,
không Peewee...) và không dùng web framework — tầng Web chỉ dùng
`http.server` của thư viện chuẩn. Hai bản dùng chung tầng nghiệp vụ
`services/` và cùng một database.

Thư viện duy nhất cần cài là `mysql-connector-python` — đây chỉ là
*driver* để Python kết nối tới MySQL, tương đương JDBC driver bên Java.
Mọi câu lệnh `INSERT / SELECT / UPDATE / DELETE` đều được viết tay
trong các lớp DAO và truyền giá trị qua tham số (`%s`) để chống
SQL injection.

## Mô hình dữ liệu

| Bảng          | Model       | DAO            | Quan hệ                          |
|---------------|-------------|----------------|----------------------------------|
| `users`       | `User`      | `UserDAO`      | 1 user có nhiều orders           |
| `categories`  | `Category`  | `CategoryDAO`  | 1 category có nhiều products     |
| `products`    | `Product`   | `ProductDAO`   | thuộc 1 category                 |
| `orders`      | `Order`     | `OrderDAO`     | thuộc 1 user                     |
| `order_items` | `OrderItem` | `OrderItemDAO` | thuộc 1 order và 1 product       |

Xóa `users` / `categories` / `orders` / `products` sẽ xóa dây chuyền
các dòng liên quan theo `ON DELETE CASCADE` trong schema.

## Cấu trúc project

```
python-dao/
├── dao/
│   ├── __init__.py        # export model + DAO
│   ├── config.py          # cấu hình DB từ biến môi trường
│   ├── database.py        # get_connection() + transaction()
│   ├── models.py          # dataclass: User, Category, Product, Order, OrderItem
│   ├── base.py            # BaseDAO: CRUD dùng chung, SQL viết tay
│   ├── user_dao.py
│   ├── category_dao.py
│   ├── product_dao.py
│   ├── order_dao.py
│   └── order_item_dao.py
├── services/
│   ├── shop_service.py    # tầng nghiệp vụ: đăng nhập, đơn hàng, báo cáo
│   └── security.py        # băm mật khẩu PBKDF2 (thư viện chuẩn)
├── tests/                 # test bằng sqlite3, không cần MySQL
├── app.py                 # ứng dụng Desktop (Tkinter)
├── web_app.py             # ứng dụng Web (http.server, không framework)
├── main.py                # demo CRUD trên MySQL thật, xuất ket_qua_demo.txt
├── schema.sql             # script tạo database e_shop
├── migration.sql          # nâng cấp schema (chạy lại nhiều lần vẫn an toàn)
├── chay_ung_dung.bat      # Windows: bấm đúp để chạy migration + mở app Desktop
├── chay_web.bat           # Windows: bấm đúp để chạy migration + mở Web
├── requirements.txt
└── .env.example
```

## Mỗi DAO có gì?

CRUD cơ bản cho cả 5 bảng:

- `insert(model)` → trả về chính model, đã có `id` (và `created_at` nếu có)
- `find_by_id(id)` → model hoặc `None`
- `find_all(limit=None, offset=0)` → danh sách model
- `update(model)` → `True` nếu có dòng được cập nhật
- `delete(id)` → `True` nếu có dòng bị xóa

Truy vấn riêng theo nghiệp vụ:

- `UserDAO`: `find_by_email`, `find_by_role`
- `CategoryDAO`: `find_by_name`, `search_by_name`
- `ProductDAO`: `find_by_category`, `search_by_name`, `find_most_viewed`, `increment_view`
- `OrderDAO`: `find_by_code`, `find_by_user`, `find_by_status`, `update_status`
- `OrderItemDAO`: `find_by_order`, `find_by_product`, `total_amount_by_order`

## Ứng dụng Desktop

Ứng dụng quản lý bán hàng hoàn chỉnh trong `app.py`, dùng tầng nghiệp vụ
`services/` và các DAO ở trên:

- Đăng nhập/đăng ký, phân quyền admin và khách hàng, mật khẩu băm PBKDF2.
- Tổng quan: số lượng sản phẩm/danh mục/người dùng/đơn, doanh thu đã thu,
  sản phẩm sắp hết hàng, sản phẩm xem nhiều, đơn gần đây.
- Quản lý sản phẩm, danh mục, người dùng: thêm/sửa/xóa/tìm kiếm.
- Tạo đơn hàng từ giỏ hàng: kiểm tra và trừ tồn kho trong transaction,
  hủy đơn hoàn lại tồn kho, chuyển trạng thái chờ xử lý → đã thanh toán.
- Xuất hóa đơn/báo cáo `.txt` mở bằng Notepad, xuất sản phẩm/đơn hàng
  `.csv` mở bằng Excel. Có nút tạo dữ liệu mẫu.

Cách chạy trên Windows với XAMPP:

Start MySQL trong XAMPP, import `schema.sql` (nếu chưa), cài driver
`py -m pip install -r requirements.txt` (nếu chưa), rồi **bấm đúp
`chay_ung_dung.bat`**: file này tự chạy `migration.sql` nâng cấp schema
(chạy lại bao nhiêu lần cũng an toàn, khóa nào đã có thì bỏ qua) rồi mở
ứng dụng. Hoặc chạy tay:

```bat
C:\xampp\mysql\bin\mysql.exe -u root e_shop < migration.sql
py app.py
```

Lần đầu mở, ứng dụng tự tạo tài khoản quản trị mặc định
`admin@eshop.local` / `admin123` nếu hệ thống chưa có admin.
Hãy đăng nhập và đổi mật khẩu ngay. Khách hàng có thể tự đăng ký
tài khoản ngay ở màn hình đăng nhập. Muốn có sẵn dữ liệu để thử,
bấm nút **Tạo dữ liệu mẫu** ở tab Tổng quan, hoặc chạy
`py app.py --seed-demo`.

## Ứng dụng Web

Bản Web trong `web_app.py` là cửa hàng trực tuyến dùng chung database
với bản Desktop:

- Trang chủ dạng cửa hàng: banner, tìm kiếm, lọc theo danh mục, lưới
  thẻ sản phẩm có giá/tồn kho; trang chi tiết sản phẩm tăng lượt xem.
- Giỏ hàng, đặt hàng (trừ tồn kho trong transaction), xem đơn của mình,
  hủy đơn hoàn tồn kho, tải hóa đơn `.txt`.
- Đăng nhập/đăng ký/đổi mật khẩu, phân quyền admin/khách, session cookie
  và chống CSRF cho mọi form.
- Khu quản trị cho admin: tổng quan doanh thu, CRUD sản phẩm/danh mục/
  người dùng, tạo dữ liệu mẫu, tải báo cáo `.txt` và `.csv`.

Cách chạy trên Windows với XAMPP: Start MySQL, rồi **bấm đúp
`chay_web.bat`** — file tự chạy `migration.sql` rồi mở trình duyệt tại
`http://127.0.0.1:8000`. Giữ cửa sổ đen mở trong lúc dùng Web,
bấm Ctrl+C để dừng. Hoặc chạy tay:

```bat
py web_app.py --seed-demo
:: đổi cổng: py web_app.py --port 8080
```

Đăng nhập quản trị vẫn là `admin@eshop.local` / `admin123` (đổi ngay
sau lần đầu). Mặc định Web chỉ nghe ở `127.0.0.1` trên máy của bạn.

## Cài đặt và chạy

Yêu cầu: Python 3.10+ và MySQL đang chạy.

```bash
# 1. Tạo database và các bảng
mysql -u root -p < schema.sql

# 2. Cài driver
pip install -r requirements.txt

# 3. Cấu hình kết nối (bỏ qua nếu dùng mặc định localhost/root/không mật khẩu)
export DB_HOST=localhost
export DB_PORT=3306
export DB_USER=root
export DB_PASSWORD=mat-khau-cua-ban
export DB_NAME=e_shop

# 4. Chạy demo CRUD (tạo dữ liệu mẫu rồi tự dọn sạch)
python main.py
```

Trên Windows PowerShell, đặt biến môi trường bằng:

```powershell
$env:DB_PASSWORD = "mat-khau-cua-ban"
```

## Chạy bằng XAMPP (Windows)

Được. XAMPP không chạy code Python, nhưng nó cung cấp sẵn MariaDB
(tương thích MySQL) và phpMyAdmin để tạo database. Python vẫn cài riêng
từ python.org và chạy bằng terminal như bình thường.

1. Mở **XAMPP Control Panel**, bấm **Start** ở dòng **MySQL**
   (không cần Start Apache, trừ khi muốn mở phpMyAdmin).
2. Tạo database bằng một trong hai cách:
   - **phpMyAdmin:** Start thêm Apache, mở `http://localhost/phpmyadmin`,
     vào tab **Import**, chọn file `schema.sql`, bấm **Import**.
     File này tự tạo database `e_shop` và cả 5 bảng.
   - **Dòng lệnh:** mở PowerShell tại thư mục project và chạy
     (PowerShell không hỗ trợ dấu `<` nên phải gọi qua `cmd /c`):

     ```powershell
     cmd /c "C:\xampp\mysql\bin\mysql.exe -u root < schema.sql"
     ```

3. Cài driver và chạy demo (PowerShell, tại thư mục project).
   Dùng `py` (Python Launcher) để chắc chắn cài thư viện và chạy code
   bằng cùng một bản Python:

   ```powershell
   py -m pip install -r requirements.txt
   py main.py
   ```

Mặc định XAMPP dùng `root` không mật khẩu, cổng `3306`, khớp với cấu hình
mặc định của project nên không cần đặt biến môi trường. Nếu bạn đã đổi
mật khẩu root hoặc cổng MySQL trong XAMPP, đặt lại trước khi chạy:

```powershell
$env:DB_PASSWORD = "mat-khau-cua-ban"
$env:DB_PORT = "3306"
py main.py
```

Lỗi thường gặp:

- `Can't connect to MySQL server` → chưa Start MySQL trong XAMPP,
  hoặc cổng 3306 đang bị một MySQL khác chiếm.
- `Access denied for user 'root'` → mật khẩu root đã bị đổi,
  đặt lại bằng `$env:DB_PASSWORD` như trên.
- `Unknown database 'e_shop'` → chưa import `schema.sql`.
- `'python' is not recognized` → chưa cài Python, hoặc khi cài chưa tick
  **Add python.exe to PATH**; thử dùng lệnh `py main.py`.

## Chạy trong VS Code (Windows)

1. Cài extension **Python** của Microsoft trong VS Code.
2. Mở đúng thư mục project bằng **File → Open Folder**: chọn thư mục
   chứa trực tiếp `main.py`, `dao/`, `tests/` (nếu giải nén file zip bị
   lồng hai lớp, ví dụ `Desktop\python-dao\python-dao\main.py`, thì mở
   thư mục `python-dao` ở lớp trong). Đừng chỉ mở riêng file `main.py`.
3. Mở terminal tích hợp bằng **Terminal → New Terminal** (hoặc Ctrl+`)
   và kiểm tra từng bước:

   ```powershell
   py --version
   py -m pip install -r requirements.txt
   py -m unittest discover -s tests -v
   py main.py
   ```

   - Lệnh test không cần MySQL: nếu test pass mà `py main.py` lỗi thì
     vấn đề nằm ở kết nối XAMPP/MySQL, không phải ở code DAO.
   - `py main.py` cần MySQL trong XAMPP đã Start và `schema.sql` đã import.
   - Kết quả demo vừa in ra terminal, vừa ghi vào file `ket_qua_demo.txt`
     trong thư mục project, mở bằng Notepad để xem rõ hơn. Chạy
     `py main.py --open` để tự mở file kết quả sau khi chạy xong,
     hoặc `py main.py --no-file` nếu không muốn ghi file.
4. Muốn bấm nút Run (hình tam giác) hoặc F5 thay vì gõ lệnh: nhấn
   Ctrl+Shift+P, chọn **Python: Select Interpreter**, chọn đúng bản
   Python mà lệnh `py` đang dùng, rồi mở `main.py` và bấm Run.
   Project đã có sẵn `.vscode/launch.json` cho F5.
   Lỗi `ModuleNotFoundError: No module named 'mysql'` khi bấm Run thường
   do VS Code đang chọn một bản Python khác với bản đã cài thư viện.

## Chạy test (không cần MySQL)

Test dùng sqlite3 trong bộ nhớ với cùng các câu SQL của DAO
(chỉ khác placeholder `?` thay cho `%s`):

```bash
python -m unittest discover -s tests -v
```

## Ví dụ sử dụng

```python
from decimal import Decimal
from dao import Category, CategoryDAO, Product, ProductDAO, transaction

# Nhiều thao tác trong một transaction: lỗi là rollback toàn bộ.
with transaction() as conn:
    categories = CategoryDAO(conn, commit_on_write=False)
    products = ProductDAO(conn, commit_on_write=False)

    category = categories.insert(Category(name="Điện thoại"))
    product = products.insert(Product(
        name="iPhone 15",
        price=Decimal("22990000"),
        quantity=10,
        category_id=category.id,
    ))
    print(product.id, product.created_at)
```

Nếu chỉ làm một thao tác lẻ, DAO tự commit sau mỗi lần ghi:

```python
from dao import UserDAO, get_connection

conn = get_connection()
try:
    user = UserDAO(conn).find_by_email("a@example.com")
finally:
    conn.close()
```

## Lưu ý về schema hiện tại

`schema.sql` giữ nguyên như được giao. Ứng dụng Desktop cần chạy thêm
`migration.sql` (chạy lại nhiều lần vẫn an toàn) để xử lý các điểm sau:

- `users.email` chưa có `UNIQUE` → có thể trùng email đăng nhập.
- `users.password VARCHAR(45)` quá ngắn để lưu mật khẩu đã băm.
- `orders.code VARCHAR(1028)` quá dài để tạo UNIQUE index và chưa duy nhất.

`migration.sql` mở rộng `password` lên `VARCHAR(255)`, thu hẹp
`orders.code` xuống `VARCHAR(64)`, và thêm UNIQUE cho `users.email`
cùng `orders.code`. Nếu email hoặc mã đơn đang trùng nhau, hãy xử lý
trùng trước khi chạy migration.
