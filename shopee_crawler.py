
import asyncio
import json
import re
import time

from pathlib import Path
from urllib.parse import urlencode, urlsplit, urljoin

from playwright.async_api import (
    async_playwright,
    TimeoutError as PlaywrightTimeoutError,
)

BASE_URL = "https://shopee.tw"
PROFILE_DIR = Path(__file__).resolve().parent / "shopee_profile"

TIMEOUT = 30000
TOP_N = 10

# 初步商品連結定位規則，需依實際 DOM 驗證
PRODUCT_SELECTOR = (
    'a[href*="-i."], '
    'a[href*="/product/"]'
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
    """解析畫面顯示的第一個價格。"""
    match = re.search(
        r"(?:NT\$|\$)\s*([\d,]+(?:\.\d+)?)",
        text
    )

    if not match:
        return None

    return float(match.group(1).replace(",", ""))


async def extract_products(page):
    """擷取目前頁面可見的商品資訊。"""
    try:
        await page.locator(
            PRODUCT_SELECTOR
        ).first.wait_for(
            state="visible",
            timeout=15000
        )

    except PlaywrightTimeoutError:
        print("[WARNING] 找不到商品元素")
        return []

    links = page.locator(PRODUCT_SELECTOR)
    count = await links.count()

    print(f"[INFO] 偵測到 {count} 個商品連結")

    products = []
    seen = set()

    for index in range(count):
        link = links.nth(index)

        try:
            if not await link.is_visible():
                continue

            href = await link.get_attribute("href")

            if not href:
                continue

            url = urljoin(BASE_URL, href)
            parsed = urlsplit(url)

            url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"

            if url in seen:
                continue

            text = await link.inner_text(timeout=3000)

            lines = [
                line.strip()
                for line in text.splitlines()
                if line.strip()
            ]

            price = parse_price(text)

            if price is None:
                continue

            # 初步名稱辨識：取較長的非價格文字
            candidates = [
                line for line in lines
                if "$" not in line
                and len(line) >= 5
                and not line.startswith("已售")
            ]

            if not candidates:
                continue

            name = max(candidates, key=len)

            seen.add(url)

            products.append({
                "platform": "Shopee",
                "name": name,
                "price": price,
                "url": url,
                "raw_text": text
            })

        except PlaywrightTimeoutError:
            continue

    return products


def display_products(products):
    """依照畫面顯示價格排序。"""
    ranked = sorted(
        products,
        key=lambda product: product["price"]
    )

    print("\n" + "=" * 60)
    print("蝦皮商品價格 TOP 10（初步結果）")
    print("=" * 60)

    for index, product in enumerate(
        ranked[:TOP_N], start=1
    ):
        print(f"\n排名：{index}")
        print(f"商品：{product['name']}")
        print(f"價格：NT$ {product['price']:,.2f}")
        print(f"網址：{product['url']}")

    return ranked


def save_products(products):
    output = Path(__file__).resolve().parent / "shopee_results.json"

    with output.open("w", encoding="utf-8") as file:
        json.dump(
            products,
            file,
            ensure_ascii=False,
            indent=4
        )

    print(f"\n[INFO] 資料已儲存：{output}")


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

            if (
                parsed.hostname == "shopee.tw"
                and response.status in (403, 429)
            ):
                blocked.set()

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
                timeout=TIMEOUT
            )

            if response:
                print(f"[INFO] HTTP {response.status}")

                if response.status in (401, 403, 429):
                    print("[WARNING] 存取受到限制")
                    return

            await select_language(page)

            if blocked.is_set():
                print("[WARNING] API 存取受到限制")
                return

            if await requires_verification(page):
                print("[WARNING] 請手動完成登入或安全驗證")

                await asyncio.to_thread(
                    input,
                    "完成後按 Enter："
                )

                if await requires_verification(page):
                    print("[ERROR] 驗證尚未完成")
                    return

            if blocked.is_set():
                print("[WARNING] API 存取受到限制")
                return

            print("[INFO] 正在擷取商品資料")

            products = await extract_products(page)

            if blocked.is_set() or await requires_verification(page):
                print("[WARNING] 存取受限，停止處理")
                return

            print(f"[INFO] 成功擷取：{len(products)} 件商品")

            if products:
                ranked = display_products(products)
                save_products(ranked)
            else:
                print("[WARNING] 未取得有效商品資料")
                print("[INFO] 請檢查商品 DOM 結構")

            elapsed = time.perf_counter() - start_time

            print(f"\n[INFO] 總耗時：{elapsed:.2f} 秒")

            await asyncio.to_thread(
                input,
                "\n按 Enter 關閉瀏覽器："
            )

        except PlaywrightTimeoutError:
            print("[ERROR] 網頁載入逾時")

        except Exception as error:
            print(f"[ERROR] {error}")

        finally:
            await context.close()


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
