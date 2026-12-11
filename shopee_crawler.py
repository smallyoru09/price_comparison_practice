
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

PROFILE_DIR = (
    Path(__file__).resolve().parent / "shopee_profile"
)

OUTPUT_FILE = (
    Path(__file__).resolve().parent / "shopee_results.json"
)

RENDER_TIMEOUT = 90
CHECK_INTERVAL = 2
STABLE_ROUNDS = 3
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
    """批次讀取商品連結及其子元素。"""

    return await page.locator(
        PRODUCT_SELECTOR
    ).evaluate_all("""
        elements => elements.map(el => {

            const children = Array.from(
                el.querySelectorAll("*")
            );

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

            const parentVisible = hasBox(el);

            const childVisible = children.some(hasBox);

            const visible = parentVisible || childVisible;

            return {
                href: el.getAttribute("href"),
                display: getComputedStyle(el).display,
                parent_visible: parentVisible,
                child_visible: childVisible,
                visible: visible,
                text: visible ? el.innerText.trim() : ""
            };
        })
    """)


def normalize_products(snapshot):
    products = []
    seen = set()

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

        if url in seen:
            continue

        seen.add(url)

        products.append({
            "platform": "Shopee",
            "name": name,
            "price": price,
            "url": url
        })

    return products


async def wait_for_products(page, blocked):
    start = time.monotonic()

    previous_signature = None
    stable_count = 0

    print("[INFO] 等待商品搜尋結果渲染")

    while time.monotonic() - start < RENDER_TIMEOUT:

        if page.is_closed():
            print("[INFO] 瀏覽器已關閉")
            return []

        if blocked.is_set():
            print("[WARNING] 存取受到限制")
            return []

        if await requires_verification(page):
            print("[WARNING] 網站要求登入或驗證")
            return []

        container_count = await page.locator(
            RESULT_SELECTOR
        ).count()

        snapshot = await get_snapshot(page)

        parent_count = sum(
            item["parent_visible"]
            for item in snapshot
        )

        child_count = sum(
            item["child_visible"]
            for item in snapshot
        )

        text_count = sum(
            bool(item["text"])
            for item in snapshot
        )

        price_count = sum(
            parse_price(item["text"]) is not None
            for item in snapshot
        )

        products = normalize_products(snapshot)

        signature = tuple(sorted(
            (
                product["url"],
                product["name"],
                product["price"]
            )
            for product in products
        ))

        if products and signature == previous_signature:
            stable_count += 1
        else:
            stable_count = 0

        elapsed = time.monotonic() - start

        print(
            f"[DOM] {elapsed:.1f}s | "
            f"容器：{container_count} | "
            f"商品連結：{len(snapshot)} | "
            f"可見父元素：{parent_count} | "
            f"可見子元素：{child_count} | "
            f"有效文字：{text_count} | "
            f"有效價格：{price_count} | "
            f"有效商品：{len(products)} | "
            f"穩定：{stable_count}/{STABLE_ROUNDS}"
        )

        if stable_count >= STABLE_ROUNDS:
            print("[INFO] 商品內容已達穩定條件")
            return products

        previous_signature = signature

        await asyncio.sleep(CHECK_INTERVAL)

    print("[WARNING] 商品渲染等待逾時")
    return []


def display_products(products):
    ranked = sorted(
        products,
        key=lambda item: item["price"]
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


def save_products(products):
    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            products,
            file,
            ensure_ascii=False,
            indent=4
        )

    print(f"\n[INFO] 已匯出：{OUTPUT_FILE.name}")


async def search(keyword):
    start_time = time.perf_counter()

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

        blocked = asyncio.Event()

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

        page = None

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

            if blocked.is_set():
                print("[WARNING] 存取受到限制")
                return

            await select_language(page)

            products = await wait_for_products(
                page,
                blocked
            )

            if blocked.is_set() or page.is_closed():
                return

            if await requires_verification(page):
                return

            print(
                f"\n[INFO] 成功擷取："
                f"{len(products)} 件商品"
            )

            if products:
                ranked = display_products(products)
                save_products(ranked)

            else:
                print("[WARNING] 未取得有效商品資料")

            elapsed = time.perf_counter() - start_time

            print(f"[INFO] 總耗時：{elapsed:.2f} 秒")

            if not page.is_closed():
                await asyncio.to_thread(
                    input,
                    "\n按 Enter 關閉瀏覽器："
                )

        except PlaywrightTimeoutError:
            print("[ERROR] 網頁載入逾時")

        except PlaywrightError as error:
            if page is not None and page.is_closed():
                print("[INFO] 瀏覽器已關閉")
            else:
                print(f"[ERROR] {error}")

        finally:
            try:
                await context.close()
            except PlaywrightError:
                pass


def main():
    keyword = input("請輸入商品名稱：").strip()

    if not keyword:
        print("[ERROR] 商品名稱不得為空")
        return

    try:
        asyncio.run(search(keyword))

    except KeyboardInterrupt:
        print("\n[INFO] 使用者終止程式")


if __name__ == "__main__":
    main()
