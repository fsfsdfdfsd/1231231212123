



    python shop_db.py build     
    python shop_db.py reports   
    python shop_db.py test      
    python shop_db.py all       
"""
import pathlib
import sqlite3
import sys

DB_PATH = pathlib.Path(__file__).with_name("shop.db")

# ─────────────────────────── СХЕМА ───────────────────────────
SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE customers (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name  TEXT    NOT NULL,
    email      TEXT    NOT NULL UNIQUE,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE products (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT    NOT NULL,
    price REAL    NOT NULL CHECK (price >= 0),
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0)
);

CREATE TABLE orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    status      TEXT    NOT NULL DEFAULT 'new'
                CHECK (status IN ('new', 'paid', 'shipped', 'cancelled'))
);

CREATE TABLE order_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL REFERENCES orders(id)   ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    quantity   INTEGER NOT NULL CHECK (quantity > 0)
);

CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_items_order     ON order_items(order_id);
CREATE INDEX idx_items_product   ON order_items(product_id);
"""

# ─────────────────────────── ДАННЫЕ ───────────────────────────
SEED_SQL = """
INSERT INTO customers (full_name, email) VALUES
  ('Иван Петров',     'ivan@example.com'),
  ('Мария Сидорова',  'maria@example.com'),
  ('Алексей Кузнецов','alex@example.com');

INSERT INTO products (name, price, stock) VALUES
  ('Клавиатура', 2500.00, 10),
  ('Мышь',        900.00, 25),
  ('Монитор',   18000.00,  5),
  ('Наушники',   4500.00, 12);

INSERT INTO orders (customer_id, status) VALUES
  (1, 'paid'),
  (2, 'new'),
  (1, 'shipped');

INSERT INTO order_items (order_id, product_id, quantity) VALUES
  (1, 1, 1),
  (1, 2, 2),
  (2, 3, 1),
  (3, 4, 1),
  (3, 2, 1);
"""


REPORTS = [
    ("Сумма каждого заказа", """
        SELECT o.id AS order_id, c.full_name AS customer,
               o.status AS status,
               SUM(p.price * oi.quantity) AS total
        FROM orders o
        JOIN customers  c  ON c.id = o.customer_id
        JOIN order_items oi ON oi.order_id = o.id
        JOIN products   p  ON p.id = oi.product_id
        GROUP BY o.id ORDER BY o.id
    """),
    ("Топ-3 товара по продажам", """
        SELECT p.name AS product,
               SUM(oi.quantity) AS sold,
               SUM(p.price * oi.quantity) AS revenue
        FROM order_items oi
        JOIN products p ON p.id = oi.product_id
        GROUP BY p.id ORDER BY sold DESC LIMIT 3
    """),
    ("Выручка по покупателям", """
        SELECT c.full_name AS customer,
               SUM(p.price * oi.quantity) AS total_spent
        FROM customers c
        JOIN orders      o  ON o.customer_id = c.id
        JOIN order_items oi ON oi.order_id = o.id
        JOIN products    p  ON p.id = oi.product_id
        GROUP BY c.id ORDER BY total_spent DESC
    """),
]



def build() -> pathlib.Path:
    """Создать БД с нуля: схема + данные."""
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    try:
        con.executescript(SCHEMA_SQL)
        con.executescript(SEED_SQL)
        con.commit()
    finally:
        con.close()
    print(f"✅ База собрана: {DB_PATH}")
    return DB_PATH


def reports() -> None:
    """Выполнить все отчёты и напечатать результаты."""
    if not DB_PATH.exists():
        raise SystemExit("❌ shop.db не найдена. Запустите: python shop_db.py build")
    con = sqlite3.connect(DB_PATH)
    try:
        for i, (title, sql) in enumerate(REPORTS, 1):
            print(f"\n─── Отчёт #{i}: {title} ───")
            cur = con.execute(sql)
            cols = [d[0] for d in cur.description]
            print(" | ".join(cols))
            for row in cur.fetchall():
                print(" | ".join(str(v) for v in row))
    finally:
        con.close()


def test() -> bool:
    """Мини-тесты без внешних зависимостей. Возвращает True при успехе."""
    if not DB_PATH.exists():
        build()
    con = sqlite3.connect(DB_PATH)
    results: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        results.append((name, cond, detail))

    try:
       
        names = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        check("Таблицы созданы",
              {"customers", "products", "orders", "order_items"} <= names,
              f"найдено: {sorted(names)}")

      
        try:
            con.execute("INSERT INTO orders (customer_id) VALUES (999)")
            con.commit()
            check("FK customers→orders", False, "вставка прошла, ожидалась ошибка")
        except sqlite3.IntegrityError:
            con.rollback()
            check("FK customers→orders", True)

       
        try:
            con.execute("INSERT INTO products (name, price) VALUES ('X', -1)")
            con.commit()
            check("CHECK price >= 0", False, "отрицательная цена принята")
        except sqlite3.IntegrityError:
            con.rollback()
            check("CHECK price >= 0", True)

       
        try:
            con.execute(
                "INSERT INTO customers (full_name, email) "
                "VALUES ('Дубль', 'ivan@example.com')")
            con.commit()
            check("UNIQUE customers.email", False, "дубликат email принят")
        except sqlite3.IntegrityError:
            con.rollback()
            check("UNIQUE customers.email", True)

        
        total = con.execute("""
            SELECT SUM(p.price * oi.quantity)
            FROM order_items oi JOIN products p ON p.id = oi.product_id
        """).fetchone()[0]
        expected = 2500 + 900*2 + 18000 + 4500 + 900
        check("Общая выручка", abs(total - expected) < 1e-6,
              f"получено {total}, ожидалось {expected}")
    finally:
        con.close()

    print("\n─── Тесты ───")
    ok = True
    for name, cond, detail in results:
        mark = "✅" if cond else "❌"
        line = f"{mark} {name}"
        if detail:
            line += f"  ({detail})"
        print(line)
        ok &= cond

    print(f"\nИтог: {'все тесты пройдены ✅' if ok else 'есть ошибки ❌'}")
    return ok


def all_in_one() -> int:
    build()
    reports()
    return 0 if test() else 1



def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "build":
        build(); return 0
    if cmd == "reports":
        reports(); return 0
    if cmd == "test":
        return 0 if test() else 1
    if cmd == "all":
        return all_in_one()
    print(f"Неизвестная команда: {cmd}\n"
          "Использование: python shop_db.py [build|reports|test|all]")
    return 2


if __name__ == "__main__":
    sys.exit(main())