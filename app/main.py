import os
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Query
from prometheus_fastapi_instrumentator import Instrumentator
import psycopg2
from psycopg2.extras import RealDictCursor

DB_HOST = os.getenv("DB_HOST", "postgres")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "orders_db")
DB_USER = os.getenv("DB_USER", "app_user")
DB_PASS = os.getenv("DB_PASS", "app_pass")
SLOW_MODE = os.getenv("SLOW_MODE", "false").lower() == "true"


def get_conn():
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASS,
        cursor_factory=RealDictCursor,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    for _ in range(15):
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    id SERIAL PRIMARY KEY,
                    customer_id INT NOT NULL,
                    amount NUMERIC(10, 2) NOT NULL,
                    status VARCHAR(20) NOT NULL
                );
            """)
            cur.execute("SELECT COUNT(*) AS cnt FROM orders;")
            if cur.fetchone()["cnt"] == 0:
                cur.execute("""
                    INSERT INTO orders (customer_id, amount, status)
                    SELECT
                        (g % 2000) + 1,
                        ROUND(((g % 300) + 15.00)::numeric, 2),
                        CASE WHEN g % 4 = 0 THEN 'PENDING' ELSE 'PAID' END
                    FROM generate_series(1, 50000) AS g;
                """)
            conn.commit()
            cur.close()
            conn.close()
            break
        except Exception:
            time.sleep(2)
    yield


app = FastAPI(title="Orders Demo API", lifespan=lifespan)
Instrumentator().instrument(app).expose(app)


@app.get("/health")
def health():
    return {"status": "running", "slow_mode": SLOW_MODE}


@app.get("/orders")
def get_orders(customer_id: int = Query(1, ge=1)):
    start = time.time()
    conn = get_conn()
    cur = conn.cursor()
    if SLOW_MODE:
        cur.execute(
            "SELECT id, customer_id, amount, status FROM orders WHERE customer_id = %s AND status = 'PAID' LIMIT 20;",
            (customer_id,),
        )
        time.sleep(0.35)
    else:
        cur.execute(
            "SELECT id, customer_id, amount, status FROM orders WHERE customer_id = %s LIMIT 20;",
            (customer_id,),
        )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return {
        "latency_ms": round((time.time() - start) * 1000, 2),
        "orders_found": len(rows),
        "sample_rows": rows[:3],
    }