
import asyncio
import json
import re
import time

from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit

from playwright.async_api import (
    async_playwright,
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError,
)

BASE_URL = "https://shopee.tw"
BASE_DIR = Path(__file__).resolve().parent

PROFILE_DIR = BASE_DIR / "shopee_profile"
OUTPUT_FILE = BASE_DIR / "shopee_results.json"

RENDER_TIMEOUT = 90
CHECK_INTERVAL = 1
STABLE_ROUNDS = 5
TOP_N = 10

RESULT_SELECTOR = ".shopee-search-item-result"

PRODUCT_SELECTOR = (
    f'{RESULT_SELECTOR} a[href*="-i."], '
    f'{RESULT_SELECTOR} a[href*="/product/"]'
)

PRICE_PATTERN = re.compile(
    r"(?:NT\$|\$|＄)\s*([\d,]+(?:\.\d+)?)"
)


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

        if price is None:
            continue

        lines = [
            line.strip()
            for line in text.splitlines()
            if line.strip()
        ]

        candidates = [
            line for line in lines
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


async def collect_products(page, blocked, cache):
    start = time.monotonic()

    previous_signature = None
    stable_count = 0

    print("[INFO] 開始增量收集商品")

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

        # 更新已取得的商品資料
        cache.update(current_products)

        new_count = len(cache) - old_count

        signature = tuple(sorted(
            (
                url,
                product["name"],
                product["price"]
            )
            for url, product
            in current_products.items()
        ))

        if (
            current_products
            and signature == previous_signature
            and new_count == 0
        ):
            stable_count += 1
        else:
            stable_count = 0

        elapsed = time.monotonic() - start

        print(
            f"[RENDER] {elapsed:.1f}s | "
            f"目前商品：{len(current_products)} | "
            f"新增商品：{new_count} | "
            f"累積商品：{len(cache)} | "
            f"穩定：{stable_count}/{STABLE_ROUNDS}"
        )

        if stable_count >= STABLE_ROUNDS:
            return "stable"

        previous_signature = signature

        await asyncio.sleep(CHECK_INTERVAL)

    return "timeout"


def display_products(products):
    ranked = sorted(
        products,
        key=lambda product: product["price"]
    )

    print("\n" + "=" * 70)
    print("蝦皮商品最低顯示價格 TOP 10")
    print("=" * 70)

    for index, product in enumerate(
        ranked[:TOP_N],
        start=1
    ):
        print(f"\n排名：{index}")
        print(f"商品：{product['name']}")
        print(f"價格：NT$ {product['price']:,.2f}")
        print(f"網址：{product['url']}")

    return ranked


def save_products(products, keyword, status):
    result = {
        "keyword": keyword,
        "platform": "Shopee",
        "collection_status": status,
        "total": len(products),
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

    print(f"\n[INFO] 已匯出：{OUTPUT_FILE.name}")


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
                print(f"[INFO] HTTP {response.status}")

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

    # 瀏覽器關閉後仍可處理已取得的資料
    if blocked.is_set() or status == "blocked":
        print("[WARNING] 存取受限，停止處理")
        return []

    if status == "stable":
        print("[INFO] 商品內容已達穩定條件")

    elif status == "closed":
        print("[INFO] 使用已收集的商品資料")

    elif status == "timeout":
        print("[WARNING] 等待逾時，輸出部分結果")

    print(f"[INFO] 累積有效商品：{len(cache)} 件")

    if not cache:
        print("[WARNING] 未取得有效商品")
        return []

    ranked = display_products(
        list(cache.values())
    )

    save_products(
        ranked,
        keyword,
        status
    )

    elapsed = time.perf_counter() - start_time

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
