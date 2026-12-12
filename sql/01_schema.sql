CREATE SCHEMA brilliant;
SET search_path=brilliant;
SET TIME ZONE 'Europe/Minsk';
CREATE TABLE product_categories(code varchar(32) PRIMARY KEY,title varchar(100) UNIQUE NOT NULL,sort_order smallint UNIQUE NOT NULL);
CREATE TABLE product_statuses(LIKE product_categories INCLUDING ALL);
CREATE TABLE order_statuses(LIKE product_categories INCLUDING ALL);
CREATE TABLE accounts(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 email varchar(320) UNIQUE NOT NULL CHECK(email=lower(email)),
 password_hash text NOT NULL,full_name varchar(200) NOT NULL CHECK(trim(full_name)<>''),
 role varchar(16) NOT NULL CHECK(role IN ('ADMIN','OPERATOR','USER')),
 email_confirmed boolean NOT NULL DEFAULT false,is_logged_in boolean NOT NULL DEFAULT false,
 is_blocked boolean NOT NULL DEFAULT false CHECK(NOT(is_blocked AND is_logged_in)),
 created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE products(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 article varchar(20) UNIQUE NOT NULL CHECK(article ~ '^[A-Z]{2}-[A-Z]{3}-[0-9]{4}$'),
 name varchar(200) NOT NULL CHECK(trim(name)<>''),category_code varchar(32) NOT NULL REFERENCES product_categories,
 fineness smallint NOT NULL CHECK(fineness IN (375,500,585,750,875,916,925,958,999)),
 weight_g numeric(7,2) NOT NULL CHECK(weight_g>0),insert_stone varchar(100) CHECK(trim(insert_stone)<>''),
 price numeric(10,2) NOT NULL CHECK(price>0),stock_quantity integer NOT NULL DEFAULT 0 CHECK(stock_quantity>=0),
 status_code varchar(32) NOT NULL REFERENCES product_statuses CHECK(status_code<>'IN_STOCK' OR stock_quantity>0),
 created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE orders(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),user_id uuid NOT NULL REFERENCES accounts,
 product_id uuid REFERENCES products ON DELETE SET NULL,
 quantity smallint NOT NULL CHECK(quantity BETWEEN 1 AND 10),
 ring_size numeric(3,1) CHECK(ring_size BETWEEN 14 AND 24 AND mod(ring_size,0.5)=0),
 contact_phone varchar(13) CHECK(contact_phone ~ '^[+]375(25|29|33|44)[0-9]{7}$'),comment varchar(500),
 status_code varchar(32) NOT NULL DEFAULT 'NEW' REFERENCES order_statuses,
 CHECK(product_id IS NOT NULL OR status_code IN ('ISSUED','CANCELLED')),
 created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now());
CREATE SEQUENCE receipt_number_seq START 3 MAXVALUE 999999;
CREATE TABLE receipts(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 number varchar(20) UNIQUE NOT NULL DEFAULT ('BR-'||to_char(now(),'YYYY')||'-'||lpad(nextval('brilliant.receipt_number_seq')::text,6,'0')) CHECK(number ~ '^BR-[0-9]{4}-[0-9]{6}$'),
 order_id uuid UNIQUE NOT NULL REFERENCES orders,user_id uuid NOT NULL REFERENCES accounts,
 product_id uuid REFERENCES products ON DELETE SET NULL,product_article varchar(20) NOT NULL,product_name varchar(200) NOT NULL,
 quantity smallint NOT NULL CHECK(quantity BETWEEN 1 AND 10),unit_price numeric(10,2) NOT NULL CHECK(unit_price>0),
 total_amount numeric(12,2) NOT NULL CHECK(total_amount=unit_price*quantity),issued_by uuid NOT NULL REFERENCES accounts,
 issued_at timestamptz NOT NULL DEFAULT now());
CREATE FUNCTION touch() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at=now(); RETURN NEW; END $$;
CREATE TRIGGER touch BEFORE UPDATE ON accounts FOR EACH ROW EXECUTE FUNCTION touch();
CREATE TRIGGER touch BEFORE UPDATE ON products FOR EACH ROW EXECUTE FUNCTION touch();
CREATE TRIGGER touch BEFORE UPDATE ON orders FOR EACH ROW EXECUTE FUNCTION touch();
CREATE INDEX orders_product ON orders(product_id);
CREATE INDEX orders_customer ON orders(user_id);
CREATE INDEX receipts_customer ON receipts(user_id);
