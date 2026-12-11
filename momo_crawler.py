import asyncio
import time
import math
import re
import unicodedata

import requests

URL = 'https://apisearch.momoshop.com.tw/momoSearchCloud/moec/textSearch'
HEADERS = {
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36 Edg/158.0.0.0"
    ),
    "Content-Type": "application/json",
    "referer": "https://www.momoshop.com.tw/",
    "Accept": "application/json",
}
PAYLOAD = {
    "host": "momoshop",
    "flag": "searchEngine",
    "data": {
        'NAM': 'N', 'authorNo': '', 'cateCode': '', 'cateLevel': '0', 'china': '', 'cod': 'N',
        'commentRate': '', 'cp': 'N', 'crossBorderYN': 'N', 'curPage': 1,
        'curRecommendedWordsCnt': 0, 'custNo': '', 'cycle': 'N', 'discount': 'N', 'ecTagNos': [],
        'fast58': 'N', 'first': 'N', 'flag': 0, 'freeze': 'N', 'isBrandPage': False,
        'isBrandSeriesPage': False, 'isFuzzy': '0', 'isShowAdShop': False, 'moCoinFeedback': 'N',
        'moExpressYN': 'N', 'platform': 15, 'prefere': 'N', 'priceE': '', 'priceS': '',
        'reduceKeyword': '', 'searchType': '1', 'searchValue': '', 'serviceCode': 'MT01',
        'showType': '', 'specialGoodsType': '', 'stockYN': 'Y', 'superstore': 'N',
        'superstoreFree': 'N', 'superstorePay': 'N', 'threeHours': 'N', 'tomorrow': 'N',
        'tvshop': 'N', 'vendorSYN': 'N', 'video': 'N',
    },
}

MODEL = "BAAI/bge-small-zh-v1.5"
MIN_SIMILARITY = 0.60
MAX_PAGES = 10
TOP_N = 10
CONCURRENCY = 3
EARLY_STOP = False
ACCESSORIES = (
    ("保護殼", "手機殼", "保護套", "手機套", "防摔殼", "收納包", "收納盒", "case"),
    ("保護貼", "玻璃貼", "螢幕貼", "保護膜", "screen protector"),
    ("充電線", "傳輸線", "線材", "charging cable"),
    ("充電器", "充電頭", "charger"),
    ("充電盒", "充電艙", "charging case"),
    ("錶帶", "表帶", "腕帶", "watch band"),
    ("替換芯", "濾芯", "濾網", "集塵袋", "耗材"),
    ("支架", "腳架"),
    ("轉接頭", "轉接器"),
    ("滑鼠墊", "鼠墊", "mouse pad", "mousepad"),
)
VARIANTS = r"pro\s*max|pro|plus|ultra|max|mini|lite|fe|se|xt|ti"
MODEL_CODE = re.compile(
    rf"\b([a-z]{{1,16}})[ -]?(\d[a-z0-9]*(?:-\d[a-z0-9]*)*)"
    rf"(?:[ -]+({VARIANTS})\b|(\+))?", re.ASCII
)
STORAGE = re.compile(r"(?<!\d)(\d+)\s*(gb|tb)\b", re.ASCII)
BUNDLE = re.compile(r"(?:\s+\+|\+(?!\s|$)|加贈|贈送|內附|隨附|[（(【](?:贈|含)|\s+(?:贈|含)).*$")


def search(keyword, page=1):
    data = dict(PAYLOAD["data"], searchValue=keyword, cateCode="", curPage=page)
    response = requests.post(URL, headers=HEADERS, json=dict(PAYLOAD, data=data), timeout=15)
    response.raise_for_status()
    return response.json(), response.status_code


async def collect_matches(keyword):
    seen, matches = set(), []
    valid_count = pages = 0
    model = None
    query_vector = None
    for start in range(1, MAX_PAGES + 1, CONCURRENCY):
        page_numbers = list(range(start, min(start + CONCURRENCY, MAX_PAGES + 1)))
        results = await asyncio.gather(
            *(asyncio.to_thread(search, keyword, page) for page in page_numbers),
            return_exceptions=True,
        )
        goods = []
        exhausted = False
        failed = False
        for page, response in zip(page_numbers, results):
            if isinstance(response, Exception):
                print(f"第 {page} 頁請求失敗：{response}")
                failed = True
                continue
            result, status = response
            pages += 1
            batch = result["rtnSearchData"].get("goodsInfoList", [])
            if page == 1:
                print(f"API 商品總數：{result.get('totalCnt', '未知')}")
            if not batch:
                exhausted = True
            added = 0
            for item in batch:
                key = str(item.get("goodsCode") or item.get("goodsUrl") or item.get("goodsName"))
                if key not in seen:
                    seen.add(key)
                    goods.append(item)
                    added += 1
            print(f"第 {page} 頁：新增 {added} 件（HTTP {status}）")
        products = clean_products(goods)
        valid_count += len(products)
        if products:
            if model is None:
                try:
                    from fastembed import TextEmbedding
                    model = await asyncio.to_thread(TextEmbedding, MODEL)
                    query_vector = await asyncio.to_thread(lambda: next(model.query_embed(normalize(keyword))))
                except Exception as error:
                    raise RuntimeError(f"Embedding 初始化失敗：{error}") from error
            matches.extend(await asyncio.to_thread(relevant_products, keyword, products, model, query_vector))
        print(f"累計有效商品：{valid_count}，符合條件：{len(matches)}")
        if failed:
            print("部分頁面請求失敗，停止後續請求；排名僅包含成功取得的商品。")
            break
        if EARLY_STOP and len(matches) >= TOP_N:
            print("已達排名數量，停止後續搜尋。")
            break
        if exhausted or not goods:
            break
        if page_numbers[-1] < MAX_PAGES:
            await asyncio.sleep(0.4)
    return matches, valid_count, pages


def clean_products(goods):
    products = []
    sold_out = unknown_stock = 0
    for item in goods:
        try:
            stock = int(str(item.get("goodsStock")).strip())
        except ValueError:
            unknown_stock += 1
            continue
        if stock <= 0:
            sold_out += 1
            continue

        name = str(item.get("goodsName") or "").strip()
        price = str(item.get("goodsPrice", "")).replace("$", "").replace(",", "").strip()
        if not name or not price.isdecimal() or int(price) <= 0:
            continue

        code = item.get("goodsCode", "")
        url = str(item.get("goodsUrl") or "").strip()
        if not url and str(code).isdigit():
            url = f"https://www.momoshop.com.tw/goods/GoodsDetail.jsp?i_code={code}"
        products.append(dict(name=name, price=int(price), stock=stock, code=code, url=url))

    print(f"排除無庫存商品：{sold_out}\n排除庫存不明商品：{unknown_stock}")
    return products


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def model_ids(text):
    text = re.sub(rf"(?<=\d)({VARIANTS})\b", r" \1", STORAGE.sub("", text), flags=re.ASCII)
    return {
        (prefix + code.replace("-", ""), re.sub(r"\s", "", variant) or ("plus" if plus else ""))
        for prefix, code, variant, plus in MODEL_CODE.findall(text)
    }


def relevant_products(keyword, products, model, query_vector):
    query = normalize(keyword)
    storage = set(STORAGE.findall(query))
    models = model_ids(query)
    allowed_groups = {
        i for i, group in enumerate(ACCESSORIES) if any(term in query for term in group)
    }
    candidates = []
    for product in products:
        title = normalize(product["name"])
        # 先忽略贈品文字，避免贈送保護貼或不同容量的商品被誤判。
        title = BUNDLE.sub("", title)
        if models and not models.issubset(model_ids(title)):
            continue
        if storage and not storage.issubset(STORAGE.findall(title)):
            continue
        if any(
            i not in allowed_groups and any(term in title for term in group)
            for i, group in enumerate(ACCESSORIES)
        ):
            continue
        candidates.append((product, title))

    if not candidates:
        return []

    try:
        vectors = model.embed([title for _, title in candidates])
        matches = []
        scores = []
        for (product, title), vector in zip(candidates, vectors):
            denominator = float((query_vector @ query_vector) ** 0.5 * (vector @ vector) ** 0.5)
            score = float(query_vector @ vector) / denominator if denominator else 0.0
            if not math.isfinite(score):
                continue
            scores.append((score, product["name"]))
            if score >= MIN_SIMILARITY or query == title:
                matches.append(dict(product, similarity=score))
        if not matches and scores:
            print("最高相似度候選（未達門檻，不列入排名）：")
            for score, name in sorted(scores, reverse=True)[:3]:
                print(f"  {score:.3f} | {name}")
        return matches
    except Exception as error:
        raise RuntimeError(f"無法執行 embedding，確認已安裝 fastembed 並下載模型（{error}）") from error


def main():
    keyword = input("請輸入商品名稱：").strip()
    if not keyword:
        print("請輸入有效關鍵字")
        return

    try:
        started = time.perf_counter()
        matches, valid_count, pages = asyncio.run(collect_matches(keyword))
        matches.sort(key=lambda item: (item["price"], -item["similarity"]))
        print(f"有效商品：{valid_count}，符合搜尋條件：{len(matches)}")
        print(f"搜尋完成：成功取得 {pages} 頁，耗時 {time.perf_counter() - started:.2f} 秒")
        print(f"\n已搜尋範圍內最低價 TOP {TOP_N}（非全站最低價保證）")
        for index, item in enumerate(matches[:TOP_N], 1):
            print(f"\n排名：{index}\n商品：{item['name']}\n價格：NT${item['price']:,}"
                  f"\n語意相似度：{item['similarity']:.3f}\n商品庫存：{item['stock']}"
                  f"\n商品編號：{item['code']}\n商品網址：{item['url'] or '未提供'}\n" + "-" * 50)
        if not matches:
            print("沒有符合條件的有效商品，請嘗試更精確的商品名稱或檢查相似度門檻。")
        elif len(matches) < TOP_N:
            print(f"僅有 {len(matches)} 件符合條件，不以低相關商品補足排名。")
    except requests.exceptions.JSONDecodeError:
        print("JSON 解析失敗")
    except requests.RequestException as error:
        print("請求失敗：", error)
    except RuntimeError as error:
        print(error)
    except (KeyError, TypeError, ValueError) as error:
        print("資料處理失敗：", error)


if __name__ == "__main__":
    main()