import datetime as dt
from decimal import Decimal
import json
import time
import psycopg
from psycopg import sql
from dbctl import ROOT, config

TABLES = {'customers','products','orders','order_items'}


def connect(admin=False, database=None):
    c=config()
    return psycopg.connect(host=c['host'],port=c['port'],dbname=database or c['dbname'],
        user=c['admin_user' if admin else 'reader_user'],password=c['admin_password' if admin else 'reader_password'],connect_timeout=3)


def fixture():
    customers=[(i,f'Customer {i:02d}', ['North','Central','South'][(i-1)%3]) for i in range(1,21)]
    products=[(i,f'Product {i:02d}', ['Office','Home','Electronics'][(i-1)%3],Decimal(i*12+5)) for i in range(1,11)]
    orders=[]; items=[]
    for i in range(1,121):
        date=dt.date(2024+(i-1)//60,1+(i-1)%12,1+(i*3)%25)
        status=['paid','paid','pending','paid','cancelled','refunded'][i%6]
        orders.append((i,1+(i*7)%20,date,status))
        for j in range(2):
            product=1+(i*3+j)%10
            items.append((i,product,1+(i+j)%4,products[product-1][3]))
    return customers,products,orders,items


def setup():
    c=config()
    with connect(True,'postgres') as conn:
        conn.autocommit=True
        if not conn.execute('SELECT 1 FROM pg_database WHERE datname=%s',(c['dbname'],)).fetchone():
            conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(c['dbname'])))
        if not conn.execute('SELECT 1 FROM pg_roles WHERE rolname=%s',(c['reader_user'],)).fetchone():
            conn.execute(sql.SQL('CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION PASSWORD {}').format(sql.Identifier(c['reader_user']),sql.Literal(c['reader_password'])))
    with connect(True) as conn:
        conn.execute(sql.SQL('REVOKE ALL ON DATABASE {} FROM PUBLIC').format(sql.Identifier(c['dbname'])))
        conn.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(sql.Identifier(c['dbname']),sql.Identifier(c['reader_user'])))
        conn.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
        conn.execute('CREATE SCHEMA IF NOT EXISTS sales')
        conn.execute('CREATE TABLE IF NOT EXISTS sales.customers (id integer PRIMARY KEY,name text NOT NULL,region text NOT NULL)')
        conn.execute('CREATE TABLE IF NOT EXISTS sales.products (id integer PRIMARY KEY,name text NOT NULL,category text NOT NULL,price numeric(12,2) NOT NULL)')
        conn.execute("CREATE TABLE IF NOT EXISTS sales.orders (id integer PRIMARY KEY,customer_id integer REFERENCES sales.customers,ordered_at date NOT NULL,status text CHECK(status IN ('paid','pending','cancelled','refunded')))")
        conn.execute('CREATE TABLE IF NOT EXISTS sales.order_items (order_id integer REFERENCES sales.orders,product_id integer REFERENCES sales.products,quantity integer NOT NULL,unit_price numeric(12,2) NOT NULL,PRIMARY KEY(order_id,product_id))')
        conn.execute('CREATE TABLE IF NOT EXISTS sales.private_notes (note text)')
        if not conn.execute('SELECT COUNT(*) FROM sales.customers').fetchone()[0]:
            cs,ps,orders,items=fixture()
            with conn.cursor() as cur:
                cur.executemany('INSERT INTO sales.customers VALUES(%s,%s,%s)',cs)
                cur.executemany('INSERT INTO sales.products VALUES(%s,%s,%s,%s)',ps)
                cur.executemany('INSERT INTO sales.orders VALUES(%s,%s,%s,%s)',orders)
                cur.executemany('INSERT INTO sales.order_items VALUES(%s,%s,%s,%s)',items)
        conn.execute(sql.SQL('GRANT USAGE ON SCHEMA sales TO {}').format(sql.Identifier(c['reader_user'])))
        for table in sorted(TABLES):
            conn.execute(sql.SQL('GRANT SELECT ON sales.{} TO {}').format(sql.Identifier(table),sql.Identifier(c['reader_user'])))
        role=sql.Identifier(c['reader_user'])
        for name,value in [('default_transaction_read_only','on'),('statement_timeout','750ms'),('lock_timeout','200ms'),('idle_in_transaction_session_timeout','5s')]:
            conn.execute(sql.SQL('ALTER ROLE {} SET {} = {}').format(role,sql.Identifier(name),sql.Literal(value)))
    print('Seeded fictional sales data and restricted PostgreSQL reader role; no credentials printed.',flush=True)


def clean(value):
    if isinstance(value,(Decimal,dt.date,dt.datetime)):
        return str(value)
    return value


def schema():
    with connect() as conn:
        rows=conn.execute("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='sales' ORDER BY table_name,ordinal_position").fetchall()
    return {t:[{'column':c,'type':d} for table,c,d in rows if table==t] for t in sorted(TABLES)}


def execute(query,limit=50):
    from guard import validate
    canonical=validate(query)
    if not 1<=limit<=100:
        raise ValueError('Row limit must be 1–100')
    started=time.perf_counter()
    with connect() as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        conn.execute("SET LOCAL statement_timeout='750ms'")
        with conn.cursor() as cur:
            cur.execute(sql.SQL('SELECT * FROM ({}) AS bounded_result LIMIT %s').format(sql.SQL(canonical)),(limit+1,))
            values=cur.fetchmany(limit+1)
            names=[d.name for d in cur.description]
            if len(names)!=len(set(names)):
                raise ValueError('Result columns must have unique names')
            rows=[{k:clean(v) for k,v in zip(names,row)} for row in values[:limit]]
    return {'sql':canonical,'rows':rows,'columns':names,'row_count':len(rows),'truncated':len(values)>limit,'row_limit':limit,
        'seconds':time.perf_counter()-started,'database_role':'schemapilot_reader','transaction':'READ ONLY','currency':'fictional units; no FX/tax/discount model'}


if __name__=='__main__':
    setup()
