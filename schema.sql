-- Tạo cơ sở dữ liệu
CREATE DATABASE IF NOT EXISTS e_shop CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE e_shop;

-- 1. Bảng users
CREATE TABLE users (
    id INT(11) NOT NULL AUTO_INCREMENT,
    email VARCHAR(50) NOT NULL,
    password VARCHAR(45) NOT NULL,
    role VARCHAR(45) DEFAULT 'user',
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2. Bảng categories
CREATE TABLE categories (
    id INT(11) NOT NULL AUTO_INCREMENT,
    name VARCHAR(128) NOT NULL,
    thumbnail VARCHAR(1024) DEFAULT NULL,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. Bảng orders (Liên kết khóa ngoại tới users)
CREATE TABLE orders (
    id INT(11) NOT NULL AUTO_INCREMENT,
    code VARCHAR(1028) NOT NULL,
    status VARCHAR(1028) DEFAULT NULL,
    user_id INT(11) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT fk_orders_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4. Bảng products (Liên kết khóa ngoại tới categories)
CREATE TABLE products (
    id INT(11) NOT NULL AUTO_INCREMENT,
    name VARCHAR(128) NOT NULL,
    description TEXT,
    price DECIMAL(10,0) NOT NULL DEFAULT 0,
    quantity INT(11) NOT NULL DEFAULT 0,
    view INT(11) NOT NULL DEFAULT 0,
    category_id INT(11) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT fk_products_category FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 5. Bảng order_items (Liên kết khóa ngoại tới orders và products)
CREATE TABLE order_items (
    id INT(11) NOT NULL AUTO_INCREMENT,
    quantity INT(11) NOT NULL DEFAULT 1,
    price DECIMAL(10,0) NOT NULL DEFAULT 0,
    order_id INT(11) NOT NULL,
    product_id INT(11) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_order_items_order FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_order_items_product FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
