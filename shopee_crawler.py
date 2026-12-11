
import asyncio
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from playwright.async_api import (
    async_playwright,
    TimeoutError as PlaywrightTimeoutError,
)

BASE_URL = "https://shopee.tw"
PROFILE_DIR = Path(__file__).resolve().parent / "shopee_profile"
TIMEOUT = 30000


def handle_response(response):
    if response.request.resource_type not in ("xhr", "fetch"):
        return

    parsed = urlsplit(response.url)

    if parsed.hostname != "shopee.tw":
        return

    print(f"[API] HTTP {response.status} | {parsed.path}")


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
        "安全性驗證", exact=True
    ).first.is_visible()


async def search(keyword):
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
            viewport={"width": 1280, "height": 900}
        )

        blocked = asyncio.Event()

        def monitor(response):
            handle_response(response)
            if (
                urlsplit(response.url).hostname == "shopee.tw"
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

                if response.status in (403, 429):
                    print("[WARNING] 存取受限")
                    return

            await select_language(page)

            if blocked.is_set():
                print("[WARNING] API 存取受限")
                return

            if await requires_verification(page):
                print("[WARNING] 偵測到登入或安全性驗證")
                print("[INFO] 請在瀏覽器內手動完成驗證")

                await asyncio.to_thread(
                    input,
                    "完成驗證後按 Enter："
                )

                if await requires_verification(page):
                    print("[ERROR] 驗證尚未完成")
                    return

                print("[INFO] 已離開驗證頁面")

            if blocked.is_set():
                print("[WARNING] API 存取受限")
                return

            print(f"[INFO] 網頁標題：{await page.title()}")
            print(f"[INFO] 目前頁面：{urlsplit(page.url).path}")
            print("[INFO] 請確認商品是否正常顯示")

            await asyncio.to_thread(
                input,
                "按 Enter 結束程式："
            )

        except PlaywrightTimeoutError:
            print("[ERROR] 網頁載入逾時")

        except Exception as error:
            print(f"[ERROR] {error}")

        finally:
            await context.close()
            print("[INFO] 瀏覽器工作階段已保存")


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
