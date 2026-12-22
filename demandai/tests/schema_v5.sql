-- Схема базы DemandAI 5.0 (SQLite): на ней проверяется обновление до новых версий
CREATE TABLE roles (
  id INTEGER NOT NULL,
  code VARCHAR(20) NOT NULL,
  name VARCHAR(100) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (code)
);
CREATE TABLE api_keys (
  id INTEGER NOT NULL,
  name VARCHAR(100) NOT NULL,
  key_hash VARCHAR(100) NOT NULL,
  prefix VARCHAR(12) NOT NULL,
  is_active BOOLEAN NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (key_hash)
);
CREATE TABLE categories (
  id INTEGER NOT NULL,
  name VARCHAR(100) NOT NULL,
  parent_id INTEGER,
  PRIMARY KEY (id),
  UNIQUE (name),
  FOREIGN KEY(parent_id) REFERENCES categories (id)
);
CREATE TABLE stores (
  id INTEGER NOT NULL,
  code VARCHAR(40) NOT NULL,
  name VARCHAR(120) NOT NULL,
  city VARCHAR(80),
  region VARCHAR(80),
  store_type VARCHAR(20) DEFAULT 'grocery' NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (code)
);
CREATE TABLE external_factors (
  id INTEGER NOT NULL,
  factor_date DATE NOT NULL,
  region VARCHAR(80) NOT NULL,
  temperature FLOAT,
  precipitation FLOAT,
  is_holiday BOOLEAN NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT uq_factor_day UNIQUE (factor_date, region)
);
CREATE TABLE ml_models (
  id INTEGER NOT NULL,
  name VARCHAR(100) NOT NULL,
  algorithm VARCHAR(50) NOT NULL,
  version VARCHAR(20) NOT NULL,
  hyperparams JSON,
  features JSON,
  mape FLOAT,
  rmse FLOAT,
  mae FLOAT,
  wape FLOAT,
  wape_week FLOAT,
  dataset_ref VARCHAR(200),
  artifact_uri TEXT NOT NULL,
  is_active BOOLEAN NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id)
);
CREATE TABLE settings (
  "key" VARCHAR(60) NOT NULL,
  value JSON,
  PRIMARY KEY ("key")
);
CREATE TABLE users (
  id INTEGER NOT NULL,
  username VARCHAR(50) NOT NULL,
  email VARCHAR(120),
  full_name VARCHAR(120),
  password_hash VARCHAR(100) NOT NULL,
  role_id INTEGER NOT NULL,
  is_active BOOLEAN NOT NULL,
  reset_token VARCHAR(100),
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(role_id) REFERENCES roles (id)
);
CREATE TABLE products (
  id INTEGER NOT NULL,
  category_id INTEGER,
  sku VARCHAR(40) NOT NULL,
  name VARCHAR(200) NOT NULL,
  unit VARCHAR(10) NOT NULL,
  price FLOAT NOT NULL,
  shelf_life INTEGER,
  lead_time_days INTEGER NOT NULL,
  pack_size INTEGER NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT ck_products_price CHECK (price >= 0),
  FOREIGN KEY(category_id) REFERENCES categories (id)
);
CREATE TABLE sales (
  id INTEGER NOT NULL,
  product_id INTEGER NOT NULL,
  store_id INTEGER NOT NULL,
  sale_date DATE NOT NULL,
  quantity FLOAT NOT NULL,
  revenue FLOAT NOT NULL,
  stock_left FLOAT,
  is_promo BOOLEAN NOT NULL,
  price FLOAT,
  PRIMARY KEY (id),
  CONSTRAINT uq_sales_day UNIQUE (product_id, store_id, sale_date),
  CONSTRAINT ck_sales_qty CHECK (quantity >= 0),
  CONSTRAINT ck_sales_revenue CHECK (revenue >= 0),
  FOREIGN KEY(product_id) REFERENCES products (id),
  FOREIGN KEY(store_id) REFERENCES stores (id)
);
CREATE TABLE import_logs (
  id INTEGER NOT NULL,
  data_type VARCHAR(30) NOT NULL,
  source VARCHAR(200) NOT NULL,
  rows_total INTEGER NOT NULL,
  rows_loaded INTEGER NOT NULL,
  rows_rejected INTEGER NOT NULL,
  status VARCHAR(20) NOT NULL,
  message TEXT,
  user_id INTEGER,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE TABLE training_jobs (
  id INTEGER NOT NULL,
  algorithm VARCHAR(50) NOT NULL,
  status VARCHAR(20) NOT NULL,
  "trigger" VARCHAR(20) NOT NULL,
  hyperparams JSON,
  model_id INTEGER,
  message TEXT,
  user_id INTEGER,
  started_at DATETIME,
  finished_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(model_id) REFERENCES ml_models (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE TABLE forecast_requests (
  id INTEGER NOT NULL,
  user_id INTEGER,
  model_id INTEGER,
  store_id INTEGER,
  store_type VARCHAR(20),
  category_id INTEGER,
  product_ids JSON,
  horizon_days INTEGER NOT NULL,
  start_date DATE,
  status VARCHAR(20) NOT NULL,
  message TEXT,
  duration_sec FLOAT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT ck_horizon CHECK (horizon_days BETWEEN 1 AND 365),
  FOREIGN KEY(user_id) REFERENCES users (id),
  FOREIGN KEY(model_id) REFERENCES ml_models (id),
  FOREIGN KEY(store_id) REFERENCES stores (id),
  FOREIGN KEY(category_id) REFERENCES categories (id)
);
CREATE TABLE reports (
  id INTEGER NOT NULL,
  report_type VARCHAR(40) NOT NULL,
  file_format VARCHAR(10) NOT NULL,
  file_path TEXT NOT NULL,
  user_id INTEGER,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE TABLE audit_log (
  id INTEGER NOT NULL,
  user_id INTEGER,
  username VARCHAR(50),
  action VARCHAR(60) NOT NULL,
  details TEXT,
  level VARCHAR(10) NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE TABLE notifications (
  id INTEGER NOT NULL,
  user_id INTEGER,
  role_code VARCHAR(20),
  message TEXT NOT NULL,
  is_read BOOLEAN NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE TABLE forecast_results (
  id INTEGER NOT NULL,
  request_id INTEGER NOT NULL,
  product_id INTEGER NOT NULL,
  store_id INTEGER NOT NULL,
  forecast_date DATE NOT NULL,
  predicted_qty FLOAT NOT NULL,
  lower_80 FLOAT NOT NULL,
  upper_80 FLOAT NOT NULL,
  lower_95 FLOAT NOT NULL,
  upper_95 FLOAT NOT NULL,
  actual_qty FLOAT,
  PRIMARY KEY (id),
  FOREIGN KEY(request_id) REFERENCES forecast_requests (id) ON DELETE CASCADE,
  FOREIGN KEY(product_id) REFERENCES products (id),
  FOREIGN KEY(store_id) REFERENCES stores (id)
);
CREATE TABLE recommendations (
  id INTEGER NOT NULL,
  request_id INTEGER NOT NULL,
  product_id INTEGER NOT NULL,
  store_id INTEGER NOT NULL,
  current_stock FLOAT NOT NULL,
  forecast_demand FLOAT NOT NULL,
  safety_stock FLOAT NOT NULL,
  reorder_point FLOAT NOT NULL,
  recommended_qty FLOAT NOT NULL,
  final_qty FLOAT NOT NULL,
  order_date DATE NOT NULL,
  coverage_days INTEGER NOT NULL,
  status VARCHAR(20) NOT NULL,
  comment TEXT,
  approved_by INTEGER,
  updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(request_id) REFERENCES forecast_requests (id) ON DELETE CASCADE,
  FOREIGN KEY(product_id) REFERENCES products (id),
  FOREIGN KEY(store_id) REFERENCES stores (id),
  FOREIGN KEY(approved_by) REFERENCES users (id)
);
CREATE INDEX ix_external_factors_factor_date ON external_factors (factor_date);
CREATE UNIQUE INDEX ix_users_username ON users (username);
CREATE UNIQUE INDEX ix_products_sku ON products (sku);
CREATE INDEX ix_sales_product_id ON sales (product_id);
CREATE INDEX ix_sales_sale_date ON sales (sale_date);
CREATE INDEX ix_sales_store_id ON sales (store_id);
CREATE INDEX ix_audit_log_created_at ON audit_log (created_at);
CREATE INDEX ix_forecast_results_forecast_date ON forecast_results (forecast_date);
CREATE INDEX ix_forecast_results_request_id ON forecast_results (request_id);
CREATE INDEX ix_recommendations_request_id ON recommendations (request_id);
