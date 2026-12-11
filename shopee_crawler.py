
import asyncio
import json
import re
import time

from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit, parse_qs

import numpy as np

from fastembed import TextEmbedding
from playwright.async_api import (
    async_playwright,
    Error as PlaywrightError,
)


# ==========================================
# 基本設定
# ==========================================

BASE_URL = "https://shopee.tw"
SEARCH_URL = f"{BASE_URL}/search"

BASE_DIR = Path(__file__).resolve().parent
PROFILE_DIR = BASE_DIR / "shopee_profile"
OUTPUT_FILE = BASE_DIR / "shopee_results.json"

MAX_PAGES = 8
MAX_CONCURRENT_PAGES = 4

PAGE_TIMEOUT = 10
CHECK_INTERVAL = 0.5
SCROLL_DISTANCE = 1500
STABLE_ROUNDS = 3

TOP_N = 10

MODEL_NAME = "BAAI/bge-small-zh-v1.5"
SIMILARITY_THRESHOLD = 0.60
BATCH_SIZE = 32

RESULT_SELECTOR = ".shopee-search-item-result"

PRODUCT_SELECTOR = (
    f'{RESULT_SELECTOR} a[href*="-i."], '
    f'{RESULT_SELECTOR} a[href*="/product/"]'
)

PRICE_PATTERN = re.compile(
    r"(?:NT\$|\$|＄)\s*([\d,]+(?:\.\d+)?)"
)


# ==========================================
# 建立搜尋網址
# ==========================================

def build_page_url(keyword, page_index):

    params = {
        "keyword": keyword,
        "page": page_index
    }

    query_string = urlencode(params)

    return f"{SEARCH_URL}?{query_string}"


# ==========================================
# 檢查網頁存取狀態
# ==========================================

async def check_access(page, blocked):

    if page.is_closed():
        return False

    if blocked.is_set():
        return False

    path = urlsplit(page.url).path

    if "/verify/" in path or "/buyer/login" in path:

        blocked.set()

        print("[WARNING] 網站要求登入或驗證")

        return False

    verification = page.get_by_text(
        "安全性驗證",
        exact=True
    ).first

    if await verification.is_visible():

        blocked.set()

        print("[WARNING] 偵測到安全性驗證")

        return False

    return True


# ==========================================
# DOM 商品資料擷取
# ==========================================

async def get_snapshot(page):

    return await page.locator(
        PRODUCT_SELECTOR
    ).evaluate_all("""
        elements => elements.map(el => {

            const hasBox = node => {

                const style = getComputedStyle(node);
                const rect = node.getBoundingClientRect();

                return (
                    style.display !== "none" &&
                    style.visibility === "visible" &&
                    rect.width > 0 &&
                    rect.height > 0
                );
            };

            const visible =
                hasBox(el) ||
                Array.from(
                    el.querySelectorAll("*")
                ).some(hasBox);

            return {
                href: el.getAttribute("href"),
                visible: visible,
                text: visible
                    ? el.innerText.trim()
                    : ""
            };
        })
    """)


# ==========================================
# 商品資料正規化
# ==========================================

def normalize_products(snapshot):

    products = {}

    for item in snapshot:

        if not item["visible"]:
            continue

        text = item["text"]
        href = item["href"]

        if not text or not href:
            continue

        match = PRICE_PATTERN.search(text)

        if not match:
            continue

        price = float(
            match.group(1).replace(",", "")
        )

        if price <= 0:
            continue

        lines = [
            line.strip()
            for line in text.splitlines()
            if line.strip()
        ]

        candidates = [
            line
            for line in lines
            if len(line) >= 5
            and "$" not in line
            and "＄" not in line
            and not line.startswith("已售")
            and not line.startswith("已賣出")
        ]

        if not candidates:
            continue

        name = max(candidates, key=len)

        parsed = urlsplit(
            urljoin(BASE_URL, href)
        )

        if parsed.hostname != "shopee.tw":
            continue

        url = (
            f"{parsed.scheme}://"
            f"{parsed.netloc}{parsed.path}"
        )

        product_id = re.search(
            r"-i\.(\d+)\.(\d+)",
            parsed.path
        )

        if product_id is None:

            product_id = re.search(
                r"/product/(\d+)/(\d+)",
                parsed.path
            )

        if product_id:

            key = (
                f"{product_id.group(1)}:"
                f"{product_id.group(2)}"
            )

        else:

            key = url

        products[key] = {
            "platform": "Shopee",
            "name": name,
            "price": price,
            "price_ambiguous": bool(re.search(r"\$\s*[\d,.]+\s*[-~～–]\s*\$?\s*\d", text)),
            "url": url
        }

    return products


# ==========================================
# 檢查下滑狀態
# ==========================================

async def get_scroll_state(page):

    return await page.evaluate("""
        () => {

            const root = document.scrollingElement
                || document.documentElement;

            return {
                position: root.scrollTop,
                height: root.scrollHeight,
                viewport: window.innerHeight,

                atBottom:
                    root.scrollTop + window.innerHeight
                    >= root.scrollHeight - 10
            };
        }
    """)


# ==========================================
# 自動下滑
# ==========================================

async def auto_scroll(page):

    await page.evaluate(
        """
        distance => window.scrollBy(0, distance)
        """,
        SCROLL_DISTANCE
    )


# ==========================================
# 單頁非同步擷取
# ==========================================

async def collect_page(
    context,
    semaphore,
    blocked,
    keyword,
    page_index
):

    cache = {}
    page_number = page_index + 1

    async with semaphore:

        if blocked.is_set():
            return cache, "blocked"

        page = await context.new_page()

        start = time.monotonic()
        status = "incomplete"

        def monitor(response):

            parsed = urlsplit(response.url)

            if parsed.hostname != "shopee.tw":
                return

            if response.status in (401, 403, 429):

                blocked.set()

                print(
                    f"[PAGE {page_number}] "
                    f"HTTP {response.status}"
                )

        page.on("response", monitor)

        async def run_collection():

            url = build_page_url(
                keyword,
                page_index
            )

            print(
                f"[PAGE {page_number}] "
                f"開始擷取：{url}"
            )

            response = await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=PAGE_TIMEOUT * 1000
            )

            if response:

                print(
                    f"[PAGE {page_number}] "
                    f"HTTP {response.status}"
                )

                if response.status in (401, 403, 429):

                    blocked.set()

                    return "blocked"

                if response.status >= 400:
                    return "http_error"

            stable_count = 0
            previous_signature = None

            while not blocked.is_set():

                if not await check_access(page, blocked):
                    return "blocked" if blocked.is_set() else "closed"

                parsed = urlsplit(page.url)
                params = parse_qs(parsed.query)

                if (
                    parsed.hostname != "shopee.tw"
                    or parsed.path.rstrip("/") != "/search"
                    or params.get("keyword", [""])[0] != keyword
                    or params.get("page", ["0"])[0] != str(page_index)
                    or params.get("type", [""])[0]
                    in ("shop", "user", "seller")
                ):

                    print(
                        f"[PAGE {page_number}] "
                        "非預期搜尋頁面"
                    )

                    return "unexpected_page"

                snapshot = await get_snapshot(page)

                products = normalize_products(
                    snapshot
                )

                old_count = len(cache)

                cache.update(products)

                state = await get_scroll_state(page)

                signature = (
                    tuple(sorted(
                        (
                            key,
                            item["name"],
                            item["price"]
                        )
                        for key, item in cache.items()
                    )),
                    state["height"]
                )

                if (
                    cache
                    and state["atBottom"]
                    and signature == previous_signature
                ):

                    stable_count += 1

                else:

                    stable_count = 0

                elapsed = time.monotonic() - start

                print(
                    f"[PAGE {page_number}] "
                    f"耗時：{elapsed:.1f}s | "
                    f"新增：{len(cache) - old_count} | "
                    f"累積：{len(cache)} | "
                    f"底部：{state['atBottom']} | "
                    f"穩定：{stable_count}/{STABLE_ROUNDS}"
                )

                if stable_count >= STABLE_ROUNDS:

                    return "completed"

                previous_signature = signature

                if cache and not state["atBottom"]:

                    if not await check_access(page, blocked):
                        return "blocked" if blocked.is_set() else "closed"

                    await auto_scroll(page)

                await asyncio.sleep(CHECK_INTERVAL)

            return "blocked"

        task = asyncio.create_task(
            run_collection()
        )

        stop_task = asyncio.create_task(
            blocked.wait()
        )

        try:

            done, pending = await asyncio.wait(
                {task, stop_task},
                timeout=PAGE_TIMEOUT,
                return_when=asyncio.FIRST_COMPLETED
            )

            if blocked.is_set():

                status = "blocked"

            elif task in done:

                status = await task

            else:

                status = "timeout"

                print(
                    f"[PAGE {page_number}] "
                    "已達 10 秒擷取上限"
                )

        except PlaywrightError as error:

            status = "error"

            print(
                f"[PAGE {page_number}] "
                f"ERROR: {error}"
            )

        finally:

            for pending_task in (task, stop_task):

                if not pending_task.done():
                    pending_task.cancel()

            await asyncio.gather(
                task,
                stop_task,
                return_exceptions=True
            )

            if not page.is_closed():

                try:
                    await page.close()
                except PlaywrightError:
                    pass

        print(
            f"[PAGE {page_number}] "
            f"結束 | 狀態：{status} | "
            f"商品：{len(cache)} 件"
        )

    return cache, status


# ==========================================
# 多頁非同步擷取
# ==========================================

async def collect_all_pages(
    context,
    blocked,
    keyword
):

    semaphore = asyncio.Semaphore(
        MAX_CONCURRENT_PAGES
    )

    tasks = [
        collect_page(
            context,
            semaphore,
            blocked,
            keyword,
            page_index
        )
        for page_index in range(MAX_PAGES)
    ]

    results = await asyncio.gather(
        *tasks,
        return_exceptions=True
    )

    if blocked.is_set():

        print("[WARNING] 網站限制存取，停止所有任務")

        return [], []

    cache = {}
    page_statuses = []

    for index, result in enumerate(results):

        if isinstance(result, Exception):

            print(f"[ERROR] {result}")

            page_statuses.append({
                "page": index + 1,
                "status": "error",
                "count": 0
            })

            continue

        products, status = result

        cache.update(products)

        page_statuses.append({
            "page": index + 1,
            "status": status,
            "count": len(products)
        })

    print(
        f"\n[INFO] 跨頁去重後："
        f"{len(cache)} 件商品"
    )

    return list(cache.values()), page_statuses


# ==========================================
# FastEmbed 語意篩選
# ==========================================

def filter_by_embedding(keyword, products):

    if not products:
        return []

    print("[EMBEDDING] 正在載入模型")

    model = TextEmbedding(
        model_name=MODEL_NAME
    )

    print(
        f"[EMBEDDING] 正在分析 "
        f"{len(products)} 件商品"
    )

    query_vector = np.asarray(
        list(model.query_embed(keyword))[0]
    )

    product_vectors = np.asarray(
        list(
            model.embed(
                [item["name"] for item in products],
                batch_size=BATCH_SIZE
            )
        )
    )

    denominator = np.maximum(
        np.linalg.norm(product_vectors, axis=1)
        * np.linalg.norm(query_vector),
        1e-12
    )

    similarities = (
        product_vectors @ query_vector
    ) / denominator

    filtered = []

    for product, score in zip(
        products,
        similarities
    ):

        score = float(score)

        if score >= SIMILARITY_THRESHOLD:

            item = product.copy()

            item["similarity"] = round(
                score,
                4
            )

            filtered.append(item)

    print(
        f"[EMBEDDING] 符合條件："
        f"{len(filtered)} 件"
    )

    return filtered


# ==========================================
# 最低價排名
# ==========================================

def rank_products(products):

    ranked = sorted(
        products,
        key=lambda item: (
            item["price"],
            -item["similarity"]
        )
    )

    print("\n" + "=" * 70)
    print("蝦皮相關商品最低價 TOP 10")
    print("=" * 70)

    if not ranked:

        print("[INFO] 沒有符合條件的商品")

        return ranked

    for index, item in enumerate(
        ranked[:TOP_N],
        start=1
    ):

        print(f"\n排名：{index}")
        print(f"商品：{item['name']}")
        print(f"價格：NT$ {item['price']:,.2f}")
        print(f"相似度：{item['similarity']:.4f}")
        print(f"網址：{item['url']}")

    return ranked


# ==========================================
# JSON 匯出
# ==========================================

def save_products(
    keyword,
    products,
    collected_count,
    page_statuses
):

    result = {
        "platform": "Shopee",
        "keyword": keyword,
        "collected_count": collected_count,
        "matched_count": len(products),
        "page_timeout": PAGE_TIMEOUT,
        "concurrency": MAX_CONCURRENT_PAGES,
        "similarity_threshold": SIMILARITY_THRESHOLD,
        "page_statuses": page_statuses,
        "top_10": products[:TOP_N],
        "products": products
    }

    OUTPUT_FILE.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    print(
        f"\n[INFO] 已匯出：{OUTPUT_FILE}"
    )


# ==========================================
# 主搜尋流程
# ==========================================

async def search(keyword):

    start_time = time.perf_counter()

    blocked = asyncio.Event()

    print(f"[INFO] 搜尋商品：{keyword}")
    print(f"[INFO] 最大頁數：{MAX_PAGES}")
    print(f"[INFO] 並行數量：{MAX_CONCURRENT_PAGES}")
    print(f"[INFO] 單頁上限：{PAGE_TIMEOUT} 秒")

    async with async_playwright() as p:

        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            locale="zh-TW",
            timezone_id="Asia/Taipei",
            viewport={
                "width": 1440,
                "height": 900
            }
        )

        try:

            products, page_statuses = await collect_all_pages(
                context,
                blocked,
                keyword
            )

        finally:

            try:

                await context.close()

            except PlaywrightError:
                pass

            print("[INFO] 瀏覽器已關閉")

    if blocked.is_set():

        print("[WARNING] 存取受限，搜尋已停止")

        return []

    crawl_time = time.perf_counter() - start_time

    print(
        f"[INFO] 網頁擷取耗時："
        f"{crawl_time:.2f} 秒"
    )

    if not products:

        print("[WARNING] 未取得有效商品")

        return []

    try:

        filtered = await asyncio.to_thread(
            filter_by_embedding,
            keyword,
            products
        )

    except Exception as error:

        print(
            f"[ERROR] Embedding 執行失敗："
            f"{error}"
        )

        return []

    ranked = rank_products(filtered)

    save_products(
        keyword,
        ranked,
        len(products),
        page_statuses
    )

    total_time = time.perf_counter() - start_time

    print(
        f"\n[INFO] 總執行時間："
        f"{total_time:.2f} 秒"
    )

    return ranked


# ==========================================
# 程式進入點
# ==========================================

def main():

    keyword = input(
        "請輸入商品名稱："
    ).strip()

    if not keyword:

        print("[ERROR] 商品名稱不得為空")

        return

    try:

        asyncio.run(search(keyword))

    except KeyboardInterrupt:

        print("\n[INFO] 使用者終止程式")

    except Exception as error:

        print(f"[ERROR] {error}")


if __name__ == "__main__":
    main()
