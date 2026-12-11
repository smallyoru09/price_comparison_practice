
import asyncio
import json
import re
import time

from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit

import numpy as np
from fastembed import TextEmbedding

from playwright.async_api import (
    async_playwright,
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError,
)


# ==========================================
# 基本設定
# ==========================================

BASE_URL = "https://shopee.tw"
BASE_DIR = Path(__file__).resolve().parent

PROFILE_DIR = BASE_DIR / "shopee_profile"
OUTPUT_FILE = BASE_DIR / "shopee_results.json"

RENDER_TIMEOUT = 90
CHECK_INTERVAL = 1.5

TOP_N = 10

# 自動下滑設定
SCROLL_DISTANCE = 700
MAX_SCROLLS = 40
STABLE_ROUNDS = 5

# Embedding 設定
MODEL_NAME = "BAAI/bge-small-zh-v1.5"
SIMILARITY_THRESHOLD = 0.55
BATCH_SIZE = 32

RESULT_SELECTOR = ".shopee-search-item-result"

PRODUCT_SELECTOR = (
    f'{RESULT_SELECTOR} a[href*="-i."], '
    f'{RESULT_SELECTOR} a[href*="/product/"]'
)

PRICE_PATTERN = re.compile(
    r"(?:NT\$|\$|＄)\s*([\d,]+(?:\.\d+)?)"
)

embedding_model = None


# ==========================================
# Embedding 模型
# ==========================================

def get_embedding_model():
    global embedding_model

    if embedding_model is None:
        print("[EMBEDDING] 正在載入模型")

        embedding_model = TextEmbedding(
            model_name=MODEL_NAME
        )

        print("[EMBEDDING] 模型載入完成")

    return embedding_model


def filter_by_embedding(keyword, products):
    """使用語意相似度篩選商品。"""

    if not products:
        return []

    model = get_embedding_model()

    print(
        f"[EMBEDDING] 正在分析 "
        f"{len(products)} 件商品"
    )

    query_vector = np.asarray(
        list(model.query_embed(keyword))[0]
    )

    names = [
        product["name"]
        for product in products
    ]

    product_vectors = np.asarray(
        list(
            model.embed(
                names,
                batch_size=BATCH_SIZE
            )
        )
    )

    query_norm = np.linalg.norm(query_vector)

    product_norms = np.linalg.norm(
        product_vectors,
        axis=1
    )

    denominator = np.maximum(
        product_norms * query_norm,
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
                score, 4
            )

            filtered.append(item)

    print(
        f"[EMBEDDING] 符合條件："
        f"{len(filtered)} 件"
    )

    print(
        f"[EMBEDDING] 排除商品："
        f"{len(products) - len(filtered)} 件"
    )

    return filtered


# ==========================================
# 網頁狀態檢查
# ==========================================

async def select_language(page):
    try:
        await page.get_by_role(
            "button",
            name="繁體中文",
            exact=True
        ).click(timeout=3000)

        print("[INFO] 已選擇繁體中文")

    except PlaywrightTimeoutError:
        pass


async def requires_verification(page):
    path = urlsplit(page.url).path

    if "/verify/" in path or "/buyer/login" in path:
        return True

    return await page.get_by_text(
        "安全性驗證",
        exact=True
    ).first.is_visible()


# ==========================================
# 自動下滑
# ==========================================

async def get_scroll_state(page):
    return await page.evaluate("""
        () => ({
            position: window.scrollY,
            viewport: window.innerHeight,
            height: document.documentElement.scrollHeight,
            atBottom:
                window.scrollY + window.innerHeight >=
                document.documentElement.scrollHeight - 10
        })
    """)


async def auto_scroll(page):
    """向下捲動頁面，觸發正常 Lazy Loading。"""

    await page.evaluate(
        """
        distance => window.scrollBy(0, distance)
        """,
        SCROLL_DISTANCE
    )

    return await get_scroll_state(page)


# ==========================================
# 商品資料擷取
# ==========================================

def parse_price(text):
    match = PRICE_PATTERN.search(text)

    if not match:
        return None

    return float(
        match.group(1).replace(",", "")
    )


async def get_snapshot(page):
    return await page.locator(
        PRODUCT_SELECTOR
    ).evaluate_all("""
        elements => elements.map(el => {

            const hasBox = node => {
                const style = getComputedStyle(node);
                const rect = node.getBoundingClientRect();

                return (
                    style.visibility === "visible" &&
                    style.display !== "none" &&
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


def normalize_products(snapshot):
    products = {}

    for item in snapshot:

        if not item["visible"]:
            continue

        text = item["text"]
        href = item["href"]

        if not text or not href:
            continue

        price = parse_price(text)

        if price is None or price <= 0:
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

        products[url] = {
            "platform": "Shopee",
            "name": name,
            "price": price,
            "url": url
        }

    return products


# ==========================================
# 增量收集與自動下滑
# ==========================================

async def collect_products(page, blocked, cache):

    start = time.monotonic()

    scroll_count = 0
    stable_count = 0
    previous_signature = None

    print("[INFO] 開始收集商品")
    print("[INFO] 自動下滑功能已啟用")

    while time.monotonic() - start < RENDER_TIMEOUT:

        if blocked.is_set():
            return "blocked"

        if page.is_closed():
            return "closed"

        if await requires_verification(page):
            return "blocked"

        snapshot = await get_snapshot(page)

        if blocked.is_set():
            return "blocked"

        current_products = normalize_products(
            snapshot
        )

        old_count = len(cache)

        cache.update(current_products)

        new_count = len(cache) - old_count

        scroll_state = await get_scroll_state(page)

        at_bottom = scroll_state["atBottom"]

        signature = (
            tuple(sorted(
                (
                    url,
                    product["name"],
                    product["price"]
                )
                for url, product in cache.items()
            )),
            scroll_state["height"]
        )

        if (
            cache
            and signature == previous_signature
            and at_bottom
        ):
            stable_count += 1

        else:
            stable_count = 0

        elapsed = time.monotonic() - start

        print(
            f"[RENDER] {elapsed:.1f}s | "
            f"新增：{new_count} | "
            f"累積：{len(cache)} | "
            f"下滑：{scroll_count}/{MAX_SCROLLS} | "
            f"穩定：{stable_count}/{STABLE_ROUNDS}"
        )

        if stable_count >= STABLE_ROUNDS:
            print("[INFO] 已到達頁面底部")
            print("[INFO] 商品內容已達穩定條件")

            return "stable"

        previous_signature = signature

        # 等待商品開始出現後才下滑
        if cache and not at_bottom:

            if scroll_count >= MAX_SCROLLS:
                print("[WARNING] 已達最大下滑次數")
                return "scroll_limit"

            if blocked.is_set():
                return "blocked"

            if await requires_verification(page):
                return "blocked"

            state = await auto_scroll(page)

            scroll_count += 1

            print(
                f"[SCROLL] 目前位置："
                f"{state['position']:.0f}px"
            )

        await asyncio.sleep(CHECK_INTERVAL)

    return "timeout"


# ==========================================
# 價格排名
# ==========================================

def display_products(products):

    ranked = sorted(
        products,
        key=lambda product: (
            product["price"],
            -product["similarity"]
        )
    )

    print("\n" + "=" * 70)
    print("蝦皮相關商品最低價 TOP 10")
    print("=" * 70)

    for index, product in enumerate(
        ranked[:TOP_N],
        start=1
    ):
        print(f"\n排名：{index}")
        print(f"商品：{product['name']}")
        print(f"價格：NT$ {product['price']:,.2f}")

        print(
            f"語意相似度："
            f"{product['similarity']:.4f}"
        )

        print(f"網址：{product['url']}")

    return ranked


# ==========================================
# JSON 匯出
# ==========================================

def save_products(
    products,
    keyword,
    status,
    collected_count
):

    result = {
        "keyword": keyword,
        "platform": "Shopee",
        "collection_status": status,
        "collected_count": collected_count,
        "matched_count": len(products),
        "similarity_threshold": SIMILARITY_THRESHOLD,
        "top_10": products[:TOP_N],
        "products": products
    }

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=4
        )

    print(
        f"\n[INFO] 已匯出："
        f"{OUTPUT_FILE.name}"
    )


# ==========================================
# 主搜尋流程
# ==========================================

async def search(keyword):

    start_time = time.perf_counter()

    cache = {}
    blocked = asyncio.Event()

    status = "incomplete"

    search_url = (
        f"{BASE_URL}/search?"
        f"{urlencode({'keyword': keyword})}"
    )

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

        page = None

        def monitor(response):

            parsed = urlsplit(response.url)

            if parsed.hostname != "shopee.tw":
                return

            if response.status in (401, 403, 429):
                blocked.set()

            if "/api/v4/search/" in parsed.path:
                print(
                    f"[API] HTTP {response.status} "
                    f"| {parsed.path}"
                )

        try:

            page = (
                context.pages[0]
                if context.pages
                else await context.new_page()
            )

            page.on("response", monitor)

            print(f"[INFO] 搜尋商品：{keyword}")

            response = await page.goto(
                search_url,
                wait_until="domcontentloaded",
                timeout=30000
            )

            if response:

                print(
                    f"[INFO] HTTP {response.status}"
                )

                if response.status in (401, 403, 429):
                    blocked.set()

            if not blocked.is_set():

                await select_language(page)

                status = await collect_products(
                    page,
                    blocked,
                    cache
                )

            if blocked.is_set():
                status = "blocked"

        except PlaywrightTimeoutError:

            status = "timeout"

            print("[WARNING] 網頁等待逾時")

        except PlaywrightError as error:

            if page is not None and page.is_closed():

                status = "closed"

                print("[INFO] 瀏覽器已關閉")

            else:

                status = "error"

                print(f"[ERROR] {error}")

        finally:

            try:
                await context.close()

            except PlaywrightError:
                pass

    # ======================================
    # 資料後處理
    # ======================================

    if blocked.is_set() or status == "blocked":

        print("[WARNING] 存取受限，停止處理")

        return []

    products = list(cache.values())

    print("\n" + "=" * 70)
    print(f"[INFO] 收集狀態：{status}")
    print(f"[INFO] 累積商品：{len(products)} 件")

    if not products:

        print("[WARNING] 未取得有效商品")

        return []

    # 在背景執行緒進行 Embedding，
    # 避免阻塞 asyncio Event Loop
    try:

        filtered = await asyncio.to_thread(
            filter_by_embedding,
            keyword,
            products
        )

    except Exception as error:

        print(f"[ERROR] Embedding 執行失敗：{error}")

        return []

    if not filtered:

        print("[WARNING] 沒有符合語意門檻的商品")

        save_products(
            [],
            keyword,
            status,
            len(products)
        )

        return []

    ranked = display_products(filtered)

    save_products(
        ranked,
        keyword,
        status,
        len(products)
    )

    elapsed = time.perf_counter() - start_time

    print(f"\n[INFO] 原始商品：{len(products)} 件")
    print(f"[INFO] 相關商品：{len(filtered)} 件")
    print(f"[INFO] 總耗時：{elapsed:.2f} 秒")

    return ranked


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


if __name__ == "__main__":
    main()
