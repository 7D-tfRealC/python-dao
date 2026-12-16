-- Nâng cấp schema e_shop cho ứng dụng Desktop.
-- Bản này chạy lại bao nhiêu lần cũng được: khóa UNIQUE nào đã có thì tự
-- bỏ qua, không còn lỗi "Duplicate key name" như bản cũ.
--
-- Cách chạy: mở phpMyAdmin -> chọn database e_shop -> tab SQL -> dán toàn bộ
-- nội dung file này -> Go. Hoặc trong Command Prompt tại thư mục project:
--   C:\xampp\mysql\bin\mysql.exe -u root e_shop < migration.sql
-- Hoặc đơn giản nhất: bấm đúp chay_ung_dung.bat, file đó tự chạy migration
-- này rồi mở ứng dụng.
--
-- Lưu ý trước khi chạy lần đầu:
--   * Nếu users.email đang có giá trị trùng nhau, lệnh thêm UNIQUE sẽ lỗi.
--     Hãy sửa/xóa các email trùng trước.
--   * Nếu orders.code dài hơn 64 ký tự, lệnh thu hẹp cột sẽ lỗi ở chế độ
--     strict mode. Hãy rút ngắn các mã đơn quá dài trước.
-- Dữ liệu hiện có được giữ nguyên.

USE e_shop;

-- 1. Mật khẩu băm (PBKDF2) dài hơn 45 ký tự nên cần cột rộng hơn.
--    MODIFY chạy lại nhiều lần vẫn an toàn.
ALTER TABLE users
    MODIFY COLUMN password VARCHAR(255) NOT NULL;

-- 2. Email đăng nhập phải duy nhất (chỉ thêm khi chưa có khóa).
SET @co_uq_users_email = (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'users'
      AND INDEX_NAME = 'uq_users_email'
);
SET @lenh = IF(@co_uq_users_email = 0,
    'ALTER TABLE users ADD UNIQUE KEY uq_users_email (email)',
    'SELECT ''uq_users_email đã có, bỏ qua'' AS thong_bao');
PREPARE stmt FROM @lenh;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 3. Mã đơn: thu hẹp để tạo được UNIQUE index (1028 ký tự utf8mb4 vượt
--    giới hạn độ dài khóa của InnoDB), trạng thái chỉ cần ngắn.
ALTER TABLE orders
    MODIFY COLUMN code VARCHAR(64) NOT NULL,
    MODIFY COLUMN status VARCHAR(32) DEFAULT 'pending';

-- 4. Mã đơn phải duy nhất (chỉ thêm khi chưa có khóa).
SET @co_uq_orders_code = (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'orders'
      AND INDEX_NAME = 'uq_orders_code'
);
SET @lenh = IF(@co_uq_orders_code = 0,
    'ALTER TABLE orders ADD UNIQUE KEY uq_orders_code (code)',
    'SELECT ''uq_orders_code đã có, bỏ qua'' AS thong_bao');
PREPARE stmt FROM @lenh;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
