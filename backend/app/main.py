import os
import asyncio
from contextlib import asynccontextmanager

import asyncpg
import httpx
from fastapi import FastAPI
from pydantic import BaseModel

DATABASE_URL = os.getenv("DATABASE_URL")
MEILI_URL    = os.getenv("MEILI_URL", "http://meilisearch:7700")
MEILI_KEY    = os.getenv("MEILI_MASTER_KEY", "masterKey123")

pool: asyncpg.Pool | None = None
meili: httpx.AsyncClient | None = None


# ---------- Pydantic-модель для входящих данных ----------
class ProductIn(BaseModel):
    name: str
    description: str = ""
    price: float


# ---------- Жизненный цикл приложения ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool, meili

    # 1. Подключаемся к Postgres
    pool = await asyncpg.create_pool(DATABASE_URL)

    # 2. Подключаемся к Meilisearch (с retry)
    meili = httpx.AsyncClient(
        base_url=MEILI_URL,
        headers={"Authorization": f"Bearer {MEILI_KEY}"},
        timeout=10.0,
    )
    for attempt in range(30):
        try:
            r = await meili.get("/health")
            if r.status_code == 200:
                print(f"[startup] Meilisearch готов (попытка {attempt + 1})")
                break
        except Exception:
            pass
        await asyncio.sleep(2)

    # 3. Создаём индекс, если его нет
    r = await meili.get("/indexes/products")
    if r.status_code == 404:
        await meili.post("/indexes", json={"uid": "products", "primaryKey": "id"})
        print("[startup] Индекс 'products' создан")

    # 4. Синхронизируем товары из Postgres в Meilisearch
    await sync_products_to_meili()

    yield

    await meili.aclose()
    await pool.close()


async def sync_products_to_meili():
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, name, description, price::float AS price FROM products"
        )
    docs = [dict(r) for r in rows]
    if docs:
        r = await meili.post("/indexes/products/documents", json=docs)
        r.raise_for_status()
        print(f"[startup] Синхронизировано товаров: {len(docs)}")


app = FastAPI(title="Mini Shop API", lifespan=lifespan)


# ---------- Эндпоинты ----------
@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/products")
async def list_products():
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, name, description, price::float AS price "
            "FROM products ORDER BY id"
        )
    return [dict(r) for r in rows]


@app.post("/api/products")
async def create_product(p: ProductIn):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "INSERT INTO products (name, description, price) "
            "VALUES ($1, $2, $3) "
            "RETURNING id, name, description, price::float AS price",
            p.name, p.description, p.price,
        )
    doc = dict(row)
    # Индексируем в Meilisearch, чтобы новый товар сразу искался
    await meili.post("/indexes/products/documents", json=[doc])
    return doc


@app.get("/api/search")
async def search(q: str = ""):
    if not q.strip():
        return await list_products()
    r = await meili.get("/indexes/products/search", params={"q": q})
    r.raise_for_status()
    return r.json().get("hits", [])