
import sqlite3
import random
from pathlib import Path
from datetime import date, timedelta

# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "ecommerce.db"

DATA_DIR.mkdir(exist_ok=True, parents=True)

# Reproducible dummy data
random.seed(42)


def create_database():
    """Create the e-commerce database and its tables."""

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    cursor = conn.cursor()

    # Reset tables so the script can be run again safely.
    cursor.executescript("""
        DROP TABLE IF EXISTS order_items;
        DROP TABLE IF EXISTS orders;
        DROP TABLE IF EXISTS products;
        DROP TABLE IF EXISTS customers;

        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            customer_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL,
            registration_date TEXT NOT NULL
        );

        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL CHECK(price >= 0),
            stock_quantity INTEGER NOT NULL CHECK(stock_quantity >= 0)
        );

        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            order_date TEXT NOT NULL,
            status TEXT NOT NULL,
            total_amount REAL NOT NULL DEFAULT 0,
            FOREIGN KEY (customer_id)
                REFERENCES customers(customer_id)
        );

        CREATE TABLE order_items (
            item_id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            unit_price REAL NOT NULL CHECK(unit_price >= 0),
            FOREIGN KEY (order_id)
                REFERENCES orders(order_id),
            FOREIGN KEY (product_id)
                REFERENCES products(product_id),
            UNIQUE(order_id, product_id)
        );

        CREATE INDEX idx_orders_customer
        ON orders(customer_id);

        CREATE INDEX idx_orders_date
        ON orders(order_date);

        CREATE INDEX idx_order_items_order
        ON order_items(order_id);

        CREATE INDEX idx_order_items_product
        ON order_items(product_id);
    """)

    # 1. Insert customers
    customers = [
        ("Aarav Sharma", "aarav@example.com", "Dublin", "2024-01-15"),
        ("Emma Wilson", "emma@example.com", "Galway", "2024-02-20"),
        ("Oliver Brown", "oliver@example.com", "Cork", "2024-03-10"),
        ("Sophia Davis", "sophia@example.com", "Limerick", "2024-04-05"),
        ("Noah Taylor", "noah@example.com", "Dublin", "2024-05-12"),
        ("Isabella Thomas", "isabella@example.com", "Waterford", "2024-06-18"),
        ("Liam Anderson", "liam@example.com", "Galway", "2024-07-22"),
        ("Mia Martin", "mia@example.com", "Cork", "2024-08-14"),
        ("Ethan White", "ethan@example.com", "Limerick", "2024-09-01"),
        ("Amelia Harris", "amelia@example.com", "Dublin", "2024-10-11"),
        ("Lucas Clark", "lucas@example.com", "Belfast", "2024-11-25"),
        ("Charlotte Lewis", "charlotte@example.com", "Galway", "2024-12-03"),
        ("James Walker", "james@example.com", "Cork", "2025-01-08"),
        ("Ava Hall", "ava@example.com", "Dublin", "2025-02-14"),
        ("Benjamin Allen", "benjamin@example.com", "Limerick", "2025-03-19"),
    ]

    cursor.executemany("""
        INSERT INTO customers
        (customer_name, email, city, registration_date)
        VALUES (?, ?, ?, ?)
    """, customers)

    # 2. Insert products
    products = [
        ("Laptop", "Electronics", 899.99, 25),
        ("Smartphone", "Electronics", 699.99, 40),
        ("Headphones", "Electronics", 89.99, 100),
        ("Smart Watch", "Electronics", 149.99, 60),
        ("Office Chair", "Furniture", 199.99, 30),
        ("Desk", "Furniture", 249.99, 20),
        ("Bookshelf", "Furniture", 129.99, 15),
        ("Running Shoes", "Fashion", 79.99, 80),
        ("Backpack", "Fashion", 49.99, 100),
        ("Jacket", "Fashion", 119.99, 50),
        ("Coffee Maker", "Home Appliances", 69.99, 35),
        ("Blender", "Home Appliances", 54.99, 45),
    ]

    cursor.executemany("""
        INSERT INTO products
        (product_name, category, price, stock_quantity)
        VALUES (?, ?, ?, ?)
    """, products)

    # 3. Generate orders and order items
    statuses = ["Delivered", "Shipped", "Processing", "Cancelled"]
    start_date = date(2025, 1, 1)

    for order_id in range(1, 61):

        customer_id = random.randint(1, len(customers))

        order_date = start_date + timedelta(
            days=random.randint(0, 364)
        )

        status = random.choices(
            statuses,
            weights=[65, 15, 15, 5]
        )[0]

        cursor.execute("""
            INSERT INTO orders
            (customer_id, order_date, status, total_amount)
            VALUES (?, ?, ?, ?)
        """, (
            customer_id,
            order_date.isoformat(),
            status,
            0
        ))

        # Select between 1 and 4 different products
        selected_products = random.sample(
            range(1, len(products) + 1),
            random.randint(1, 4)
        )

        total_amount = 0

        for product_id in selected_products:

            product = products[product_id - 1]
            unit_price = product[2]
            quantity = random.randint(1, 3)

            cursor.execute("""
                INSERT INTO order_items
                (order_id, product_id, quantity, unit_price)
                VALUES (?, ?, ?, ?)
            """, (
                order_id,
                product_id,
                quantity,
                unit_price
            ))

            total_amount += unit_price * quantity

        # Update the order with its calculated total
        cursor.execute("""
            UPDATE orders
            SET total_amount = ?
            WHERE order_id = ?
        """, (round(total_amount, 2), order_id))

    conn.commit()
    conn.close()

    print("Database created successfully!")
    print(f"Database location: {DB_PATH}")


if __name__ == "__main__":
    create_database()
