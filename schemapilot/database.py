"""Fictional transport company data, and a reader role that PostgreSQL itself keeps read-only."""
from __future__ import annotations

import os
import random
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg
from psycopg import sql

SCHEMA = "fleet"
TABLES = ("customers", "vehicles", "drivers", "routes", "trips", "expenses", "payments")
ADMIN_URL = os.environ.get("DATABASE_ADMIN_URL", "postgresql://postgres:postgres@127.0.0.1:5432/postgres")
READER_URL = os.environ.get("DATABASE_URL", "postgresql://fleet_reader:reader@127.0.0.1:5432/postgres")
TIMEOUT_MS = 2000

DDL = """
DROP SCHEMA IF EXISTS fleet CASCADE;
CREATE SCHEMA fleet;
CREATE TABLE fleet.customers (id int PRIMARY KEY, name text NOT NULL, city text NOT NULL, segment text NOT NULL);
CREATE TABLE fleet.vehicles (id int PRIMARY KEY, plate text NOT NULL UNIQUE, type text NOT NULL, capacity_tons numeric(5,1) NOT NULL, bought_on date NOT NULL);
CREATE TABLE fleet.drivers (id int PRIMARY KEY, name text NOT NULL, license_class text NOT NULL, hired_on date NOT NULL, active boolean NOT NULL);
CREATE TABLE fleet.routes (id int PRIMARY KEY, origin text NOT NULL, destination text NOT NULL, distance_km int NOT NULL);
CREATE TABLE fleet.trips (id int PRIMARY KEY, customer_id int NOT NULL REFERENCES fleet.customers, vehicle_id int NOT NULL REFERENCES fleet.vehicles,
  driver_id int NOT NULL REFERENCES fleet.drivers, route_id int NOT NULL REFERENCES fleet.routes, departed_at timestamp NOT NULL, promised_at timestamp NOT NULL,
  arrived_at timestamp, cargo_tons numeric(5,1) NOT NULL, price numeric(12,0) NOT NULL, status text NOT NULL);
CREATE TABLE fleet.expenses (id int PRIMARY KEY, trip_id int NOT NULL REFERENCES fleet.trips, kind text NOT NULL, amount numeric(12,0) NOT NULL);
CREATE TABLE fleet.payments (id int PRIMARY KEY, trip_id int NOT NULL REFERENCES fleet.trips, paid_on date NOT NULL, amount numeric(12,0) NOT NULL);
CREATE TABLE fleet.salaries (driver_id int PRIMARY KEY REFERENCES fleet.drivers, monthly numeric(12,0) NOT NULL);
COMMENT ON TABLE fleet.customers IS 'Khách hàng';
COMMENT ON COLUMN fleet.customers.segment IS 'Nhóm khách: ''doanh nghiệp'' hoặc ''cá nhân''';
COMMENT ON TABLE fleet.vehicles IS 'Xe';
COMMENT ON COLUMN fleet.vehicles.plate IS 'Biển số';
COMMENT ON COLUMN fleet.vehicles.type IS 'Loại xe: ''xe tải 8 tấn'', ''xe tải 15 tấn'', ''container'', ''xe lạnh''';
COMMENT ON TABLE fleet.drivers IS 'Tài xế';
COMMENT ON COLUMN fleet.drivers.active IS 'true nếu còn làm việc';
COMMENT ON TABLE fleet.routes IS 'Tuyến đường';
COMMENT ON TABLE fleet.trips IS 'Chuyến xe';
COMMENT ON COLUMN fleet.trips.departed_at IS 'Lúc xuất phát; dùng cột này khi lọc theo ngày, tháng, năm';
COMMENT ON COLUMN fleet.trips.promised_at IS 'Hạn giao đã hẹn với khách';
COMMENT ON COLUMN fleet.trips.arrived_at IS 'Lúc giao xong, NULL nếu chưa giao';
COMMENT ON COLUMN fleet.trips.price IS 'Giá cước của chuyến, đồng';
COMMENT ON COLUMN fleet.trips.status IS '''planned'' (đã lên lịch), ''running'' (đang chạy), ''delivered'' (đã giao), ''cancelled'' (đã hủy)';
COMMENT ON TABLE fleet.expenses IS 'Chi phí của chuyến, một chuyến có nhiều dòng';
COMMENT ON COLUMN fleet.expenses.kind IS '''fuel'' (dầu), ''toll'' (cầu đường), ''repair'' (sửa chữa)';
COMMENT ON TABLE fleet.payments IS 'Các lần khách thanh toán cho chuyến, một chuyến có thể có nhiều lần hoặc chưa có';
"""


def rows(seed: int = 815) -> dict[str, list[tuple]]:
    """Deterministic data: the same seed always gives the same answers."""
    rng = random.Random(seed)
    cities = ["TP.HCM", "Bình Dương", "Đồng Nai", "Cần Thơ", "Đà Nẵng"]
    names = ["An Phát", "Minh Long", "Hoàng Gia", "Tân Tiến", "Phú Quý", "Đại Nam", "Việt Hưng", "Thành Đạt", "Hải Âu", "Sao Mai",
             "Ngọc Lan", "Trường Sơn", "Bảo Tín", "Kim Ngân", "Đông Á"]
    customers = [(i, f"Công ty {n}" if i <= 10 else f"Cửa hàng {n}", cities[(i * 3) % 5], "doanh nghiệp" if i <= 10 else "cá nhân")
                 for i, n in enumerate(names, 1)]
    kinds = [("xe tải 8 tấn", 8), ("xe tải 15 tấn", 15), ("container", 28), ("xe lạnh", 10)]
    vehicles = [(i, f"51C-{100 + i * 37:03d}.{10 + i:02d}", *kinds[i % 4], date(2017 + i % 8, 1 + i % 12, 10)) for i in range(1, 13)]
    people = ["Nguyễn Văn Hùng", "Trần Quốc Bảo", "Lê Minh Tuấn", "Phạm Đức Anh", "Võ Thanh Long", "Đặng Hữu Phước", "Bùi Văn Nam",
              "Huỳnh Tấn Lộc", "Ngô Gia Khánh", "Đỗ Mạnh Cường"]
    drivers = [(i, n, "FC" if i % 3 == 0 else "C", date(2016 + i % 9, 1 + (i * 5) % 12, 15), i not in (4, 9)) for i, n in enumerate(people, 1)]
    routes = [(1, "TP.HCM", "Cần Thơ", 170), (2, "TP.HCM", "Vũng Tàu", 96), (3, "Bình Dương", "Đà Lạt", 300), (4, "Đồng Nai", "Nha Trang", 400),
              (5, "TP.HCM", "Đà Nẵng", 930), (6, "Long An", "Tây Ninh", 110), (7, "TP.HCM", "Phan Thiết", 180), (8, "Cần Thơ", "Cà Mau", 150)]
    trips, expenses, payments = [], [], []
    for i in range(1, 1201):
        vehicle, route = rng.choice(vehicles), rng.choice(routes)
        departed = datetime(2025, 1, 1) + timedelta(minutes=rng.randrange(0, 700 * 24 * 60, 15))
        promised = departed + timedelta(hours=round(route[3] / 40) + 4)
        status = "delivered" if departed < datetime(2026, 11, 20) else rng.choice(["planned", "running"])
        if rng.random() < 0.06:
            status = "cancelled"
        arrived = promised + timedelta(minutes=rng.randrange(-300, 120, 15)) if status == "delivered" else None
        tons = Decimal(rng.randrange(20, int(vehicle[3] * 10))) / 10
        price = round((route[3] * 14000 + float(tons) * 90000) * rng.uniform(0.9, 1.25), -4)
        trips.append((i, rng.choice(customers)[0], vehicle[0], rng.choice(drivers)[0], route[0], departed, promised, arrived, tons, int(price), status))
        if status in ("delivered", "running"):
            parts = [("fuel", route[3] * rng.randrange(4500, 6500)), ("toll", route[3] * rng.randrange(700, 1300))]
            if rng.random() < 0.08:
                parts.append(("repair", rng.randrange(500, 6000) * 1000))
            for kind, amount in parts:
                expenses.append((len(expenses) + 1, i, kind, round(amount, -3)))
        if status == "delivered" and rng.random() < 0.85:
            split = [0.5, 0.5] if rng.random() < 0.3 else [1.0] if rng.random() < 0.9 else [0.6]
            for n, share in enumerate(split):
                payments.append((len(payments) + 1, i, (arrived + timedelta(days=rng.randrange(1, 40) + 20 * n)).date(), int(price * share)))
    return {"customers": customers, "vehicles": vehicles, "drivers": drivers, "routes": routes, "trips": trips, "expenses": expenses,
            "payments": payments, "salaries": [(i, 9_000_000 + i * 500_000) for i in range(1, 11)]}


def setup(admin_url: str = ADMIN_URL, reader_url: str = READER_URL) -> None:
    """Create the data and a role that can only SELECT from the listed tables."""
    reader = psycopg.conninfo.conninfo_to_dict(reader_url)
    role, password = sql.Identifier(reader["user"]), sql.Literal(reader["password"])
    with psycopg.connect(admin_url) as db:
        db.execute(DDL)
        with db.cursor() as cursor:
            for table, data in rows().items():
                with cursor.copy(sql.SQL("COPY {} FROM STDIN").format(sql.Identifier(SCHEMA, table))) as copy:
                    for row in data:
                        copy.write_row(row)
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (reader["user"],)).fetchone():
            db.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD {}").format(role, password))
        db.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        db.execute(sql.SQL("GRANT USAGE ON SCHEMA fleet TO {}").format(role))
        for table in TABLES:
            db.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(sql.Identifier(SCHEMA, table), role))
        db.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(role))
        db.execute(sql.SQL("ALTER ROLE {} SET statement_timeout = {}").format(role, sql.Literal(f"{TIMEOUT_MS}ms")))


def describe(reader_url: str = READER_URL) -> str:
    """Schema text for the prompt, read through the reader role so it lists only what may be queried."""
    query = """
        SELECT c.table_name, c.column_name, c.data_type, col_description(k.oid, c.ordinal_position::int), obj_description(k.oid)
        FROM information_schema.columns c JOIN pg_class k ON k.relname = c.table_name JOIN pg_namespace n ON n.oid = k.relnamespace AND n.nspname = c.table_schema
        WHERE c.table_schema = 'fleet' ORDER BY k.oid, c.ordinal_position"""
    with psycopg.connect(reader_url) as db:
        columns = db.execute(query).fetchall()
    lines, current = [], None
    for table, column, kind, note, about in columns:
        if table != current:
            lines.append(f"\nfleet.{table} -- {about}")
            current = table
        short = {"timestamp without time zone": "timestamp", "integer": "int"}.get(kind, kind)
        lines.append(f"  {column} {short}" + (f" -- {note}" if note else ""))
    return "\n".join(lines).strip()


class QueryError(ValueError):
    """PostgreSQL rejected or stopped the query. The message is safe to show and to feed back."""


def execute(query: str, limit: int | None = 200, reader_url: str = READER_URL) -> tuple[list[str], list[tuple]]:
    """Run one statement as the reader. Pass only SQL that guard.check has returned."""
    try:
        with psycopg.connect(reader_url, connect_timeout=5) as db:
            cursor = db.execute(query)
            if cursor.description is None:
                raise QueryError("Câu lệnh không trả về dữ liệu")
            names = [c.name for c in cursor.description]
            return names, cursor.fetchall() if limit is None else cursor.fetchmany(limit)
    except psycopg.OperationalError as error:
        raise QueryError("Truy vấn quá thời gian cho phép" if isinstance(error, psycopg.errors.QueryCanceled) else "Không kết nối được cơ sở dữ liệu") from None
    except psycopg.Error as error:
        raise QueryError(str(error.diag.message_primary or error).splitlines()[0]) from None


if __name__ == "__main__":
    setup()
    print("Fleet data and the read-only role are ready.")
