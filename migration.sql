-- Nâng cấp schema e_shop cho ứng dụng Desktop (chạy MỘT LẦN).
-- Cách chạy: mở phpMyAdmin -> chọn database e_shop -> tab SQL -> dán toàn bộ
-- nội dung file này -> Go. Hoặc trong Command Prompt tại thư mục project:
--   C:\xampp\mysql\bin\mysql.exe -u root e_shop < migration.sql
--
-- Lưu ý trước khi chạy:
--   * Nếu users.email đang có giá trị trùng nhau, lệnh thêm UNIQUE sẽ lỗi.
--     Hãy sửa/xóa các email trùng trước.
--   * Nếu orders.code dài hơn 64 ký tự, lệnh thu hẹp cột sẽ lỗi ở chế độ
--     strict mode. Hãy rút ngắn các mã đơn quá dài trước.
-- Dữ liệu hiện có được giữ nguyên.

USE e_shop;

-- 1. Mật khẩu băm (PBKDF2) dài hơn 45 ký tự nên cần cột rộng hơn.
ALTER TABLE users
    MODIFY COLUMN password VARCHAR(255) NOT NULL;

-- 2. Email đăng nhập phải duy nhất.
ALTER TABLE users
    ADD UNIQUE KEY uq_users_email (email);

-- 3. Mã đơn: thu hẹp để tạo được UNIQUE index (1028 ký tự utf8mb4 vượt
--    giới hạn độ dài khóa của InnoDB), trạng thái chỉ cần ngắn.
ALTER TABLE orders
    MODIFY COLUMN code VARCHAR(64) NOT NULL,
    MODIFY COLUMN status VARCHAR(32) DEFAULT 'pending';

ALTER TABLE orders
    ADD UNIQUE KEY uq_orders_code (code);
