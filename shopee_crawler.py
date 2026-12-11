import asyncio
from urllib.parse import urlencode
from playwright.async_api import async_playwright


async def search(keyword):
    params = urlencode({"keyword": keyword})
    url = f"https://shopee.tw/search?{params}"

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False
        )

        try:
            page = await browser.new_page()

            response = await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=30000
            )

            print("HTTP 狀態碼：",
                  response.status if response else None)
            print("網頁標題：", await page.title())
            print("目前網址：", page.url)

            await asyncio.to_thread(
                input, "按 Enter 關閉瀏覽器："
            )

        finally:
            await browser.close()


if __name__ == "__main__":
    keyword = input("請輸入商品名稱：").strip()

    if keyword:
        asyncio.run(search(keyword))