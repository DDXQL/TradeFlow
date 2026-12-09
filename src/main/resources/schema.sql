CREATE TABLE IF NOT EXISTS accounts (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, username VARCHAR(48) COLLATE utf8mb4_bin NOT NULL UNIQUE,
 password_hash VARCHAR(80) NOT NULL, role VARCHAR(12) NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, name VARCHAR(80) NOT NULL, price_cents BIGINT NOT NULL CHECK(price_cents>0),
 stock INT NOT NULL CHECK(stock>=0), revision BIGINT NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS orders (
 id CHAR(36) PRIMARY KEY, account_id BIGINT NOT NULL, request_key VARCHAR(96) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 product_id BIGINT NOT NULL, quantity INT NOT NULL CHECK(quantity>0), total_cents BIGINT NOT NULL,
 state VARCHAR(16) NOT NULL, created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
 UNIQUE(account_id,request_key), INDEX(account_id,created_at), INDEX(state,created_at),
 FOREIGN KEY(account_id) REFERENCES accounts(id)
);
CREATE TABLE IF NOT EXISTS outbox (
 id BIGINT PRIMARY KEY AUTO_INCREMENT, order_id CHAR(36) NOT NULL, state VARCHAR(16) NOT NULL,
 sent_at TIMESTAMP(6) NULL, INDEX(sent_at,id), FOREIGN KEY(order_id) REFERENCES orders(id)
);
CREATE TABLE IF NOT EXISTS audit_events (
 event_id BIGINT PRIMARY KEY, order_id CHAR(36) NOT NULL, state VARCHAR(16) NOT NULL,
 received_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
);
INSERT INTO products(id,name,price_cents,stock) VALUES(1,'岩灰便携键盘',32900,80),(2,'雾蓝桌面支架',14900,50),(3,'石墨旅行收纳包',8900,120) ON DUPLICATE KEY UPDATE id=products.id;
CREATE TABLE IF NOT EXISTS stock_receipts (
 id CHAR(36) PRIMARY KEY, operator_id BIGINT NOT NULL, request_key VARCHAR(96) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
 product_id BIGINT NOT NULL, quantity INT NOT NULL CHECK(quantity>0), created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
 UNIQUE(operator_id,request_key), FOREIGN KEY(operator_id) REFERENCES accounts(id)
);
