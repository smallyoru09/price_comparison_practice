import json
import time
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup


def find_key(data, target_key):
    if isinstance(data, dict):
        if target_key in data:
            return data[target_key]
        children = data.values()
    elif isinstance(data, list):
        children = data
    else:
        return None

    for child in children:
        result = find_key(child, target_key)
        if result is not None:
            return result
    return None


def parse_goods(html):
    soup = BeautifulSoup(html, "html.parser")
    marker = "self.__next_f.push("
    decoder = json.JSONDecoder()
    chunks = []

    for script in soup.find_all("script"):
        content = script.get_text()
        position = 0
        while True:
            start = content.find(marker, position)
            if start == -1:
                break
            position = start + len(marker)
            try:
                # raw_decode 只讀 JSON 參數，略過後續 JavaScript。
                data, position = decoder.raw_decode(content, position)
            except json.JSONDecodeError:
                continue
            if (isinstance(data, list) and len(data) == 2
                    and data[0] == 1 and isinstance(data[1], str)):
                chunks.append(data[1])

    # 同一筆 Flight 紀錄可能跨片段，先合併再逐行解析。
    records = []
    for line in "".join(chunks).splitlines():
        _, separator, payload = line.partition(":")
        if separator:
            try:
                records.append(json.loads(payload))
            except json.JSONDecodeError:
                continue

    print("資料片段數量：", len(chunks))
    print("成功解析紀錄數量：", len(records))
    goods = find_key(records, "initProdListsResponse")
    return goods if isinstance(goods, list) else []


def main():
    keyword = input("請輸入商品名稱：").strip()
    if not keyword:
        print("請輸入有效關鍵字")
        return

    url = f"https://24h.pchome.com.tw/search/{quote(keyword, safe='')}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36 Edg/158.0.0.0"
        ),
        "Referer": "https://24h.pchome.com.tw/",
        "accept-language": "zh-TW,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
        "accept": "*/*",
    }
    max_pages = 200
    goods = {}
    print("搜尋關鍵字：", keyword)

    with requests.Session() as session:
        for page in range(1, max_pages + 1):
            params = {"page": page} if page > 1 else None
            print(f"\n正在擷取第 {page} 頁")
            try:
                res = session.get(url, params=params, headers=headers, timeout=20)
                print("網址：", res.url)
                print("HTTP 狀態碼：", res.status_code)
                res.raise_for_status()
            except requests.RequestException as error:
                print("請求失敗，保留已取得商品：", error)
                break

            page_goods = parse_goods(res.content)
            if not page_goods:
                #print("沒有可解析商品，停止；未確認是否已到最後一頁。")
                break

            previous_count = len(goods)
            # 同一商品編號保留第一次出現的資料。
            for item in page_goods:
                if isinstance(item, dict):
                    product_id = item.get("id")
                    if isinstance(product_id, str) and product_id:
                        goods.setdefault(product_id, item)

            new_count = len(goods) - previous_count
            print(f"第 {page} 頁：新增 {new_count} 筆，累計 {len(goods)} 筆")
            if not new_count:
                #print("沒有新增商品，可能已到末頁或 page 參數未生效；完整性未確認。")
                break
            if page == max_pages:
                #print("達到安全頁數上限，完整性未確認。")
                break
            time.sleep(1)

    print("累計取得商品數量：", len(goods))
    if not goods:
        print("找不到商品列表。")
        return

    products = []
    for product_id, item in goods.items():
        name = item.get("name")
        price = item.get("price")
        # 使用原始 price 欄位，且布林值不能當作價格。
        if type(price) in (int, float) and price > 0 and isinstance(name, str) and name:
            products.append({"name": name, "price": price, "id": product_id})

    print("有效商品數量：", len(products))
    products.sort(key=lambda item: item["price"])
    for index, item in enumerate(products[:10], start=1):
        print("排名：", index)
        print("商品名稱：", item["name"])
        print("商品價格：NT$", item["price"])
        print("商品編號：", item["id"])
        print("商品網址：", f"https://24h.pchome.com.tw/prod/{item['id']}")
        print("-" * 50)

    if products:
        print("本次取得的最低價商品：", products[0]["name"])
        print("最低價格：", products[0]["price"])
    else:
        print("沒有有效商品")


if __name__ == "__main__":
    main()