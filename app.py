import asyncio
from typing import Literal
from product_filter import correct_phone_spelling, match_product, MIN_SIMILARITY
from price_normalizer import attributes
import math
import threading
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import momo_crawler as momo
import pchome_crawler as pchome
import shopee_crawler as shopee

app = FastAPI(title='智慧比價')
ROOT = Path(__file__).resolve().parent
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
lock = threading.Lock()

class Search(BaseModel):
    keyword: str = Field(min_length=1, max_length=150)
    mode: Literal['auto','exact','broad'] = 'auto'
    min_similarity: float = Field(default=0.60, ge=0.60, le=1)
    min_price: float = Field(default=0, ge=0)
    max_price: float | None = Field(default=None, ge=0)
    exclude_accessories: bool = True
    platforms: list[str] = Field(default_factory=lambda: ['MOMO','PChome','Shopee'])

@app.get('/')
def index():
    return FileResponse(ROOT / 'static/index.html')

def pchome_matches(keyword):
    from fastembed import TextEmbedding
    products = pchome.collect_products(keyword) or []
    if not products:
        return []
    model = TextEmbedding(momo.MODEL)
    vector = next(model.query_embed(momo.normalize(keyword)))
    return momo.relevant_products(keyword, products, model, vector)

async def run_platform(platform, keyword, body):
    keyword = correct_phone_spelling(keyword)
    if platform == 'MOMO':
        rows, _, _ = await momo.collect_matches(keyword)
    elif platform == 'PChome':
        rows = await asyncio.to_thread(pchome_matches, keyword)
    else:
        rows = await shopee.search(keyword)
    result = []
    for row in rows or []:
        price = float(row['price'])
        if not math.isfinite(price) or price <= 0:
            continue
        base = {'MOMO':'https://www.momoshop.com.tw/', 'PChome':'https://24h.pchome.com.tw/', 'Shopee':'https://shopee.tw/'}[platform]
        url = urljoin(base, str(row.get('url') or '')) if row.get('url') else ''
        if urlsplit(url).scheme != 'https' or urlsplit(url).hostname != urlsplit(base).hostname:
            url = ''
        name = str(row['name'])
        score = float(row['similarity'])
        if not math.isfinite(score) or not match_product(keyword, name, score, body.mode, body.exclude_accessories, body.min_similarity):
            continue
        if price < body.min_price or (body.max_price is not None and price > body.max_price):
            continue
        spec = attributes(name, price)
        if row.get('price_ambiguous'):
            spec['unit_price'] = None
        result.append(dict(platform=platform, name=name, price=price, similarity=score, url=url, **spec))
    return result

@app.post('/api/search')
def search(body: Search):
    keyword = body.keyword.strip()
    platforms = list(dict.fromkeys(body.platforms))
    if not keyword or not platforms or any(p not in ('MOMO','PChome','Shopee') for p in platforms):
        raise HTTPException(400, '請輸入商品並選擇平台')
    if body.max_price is not None and body.max_price < body.min_price:
        raise HTTPException(400, "最高價格不得低於最低價格")
    if not lock.acquire(blocking=False):
        raise HTTPException(409, '已有搜尋進行中')
    async def run():
        results = await asyncio.gather(*(run_platform(p, keyword, body) for p in platforms), return_exceptions=True)
        rows, statuses = [], []
        for p, r in zip(platforms, results):
            if isinstance(r, BaseException):
                print(p, repr(r))
                statuses.append(dict(platform=p, status='搜尋失敗，請查看終端機', count=0))
            else:
                rows.extend(r)
                statuses.append(dict(platform=p, status='取得結果（可能不完整）' if r else '無結果或存取受限，請查看終端機', count=len(r)))
        rows.sort(key=lambda x: (x['price'], -x['similarity']))
        return dict(keyword=keyword, products=rows, statuses=statuses)
    try:
        return asyncio.run(run())
    finally:
        lock.release()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)