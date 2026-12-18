import re
import unicodedata

MIN_SIMILARITY = 0.60

MILK = re.compile(r"牛奶|牛乳|鮮奶|鮮乳|鲜奶|鲜乳|保久乳|保久奶|生乳|\bmilk\b")
MILK_POWDER = re.compile(r"奶粉|乳粉|粉狀牛奶|粉末牛奶|\b(?:milk powder|powdered milk)\b")
MILK_CANDY = re.compile(
    r"(?:牛奶|牛乳|鮮奶|鮮乳|生乳|奶)\s*(?:軟糖|硬糖|糖果|糖片|糖)|\bmilk (?:candy|toffee)\b"
)
OTHER_MILK_PRODUCTS = re.compile(
    r"糖果|軟糖|硬糖|餅乾|蛋糕|麵包|饅頭|生乳捲|奶酪|乳酪|布丁|冰淇淋|冰棒|牛奶片|牛乳片|"
    r"牛奶巧克力|牛奶風味|牛奶口味|鮮奶風味|牛奶鍋|奶茶|拿鐵|奶昔|"
    r"調製乳|調味乳|乳飲品|固體飲料|燕麥奶|豆奶|豆乳|羊奶|羊乳|植物奶|"
    r"優酪乳|優格|優乳|鮮奶油|牛奶香皂|沐浴乳|洗髮|牛奶浴|奶瓶|"
    r"\b(?:plant milk|oat milk|soy milk|almond milk|goat milk|milk tea|milk chocolate)\b"
)
NO_MILK_POWDER = re.compile(r"(?:不含|未添加|無添加|零添加)\s*(?:奶粉|乳粉)")

def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

def tokens(text):
    return re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", normalize(text))


def milk_kind(text):
    text = NO_MILK_POWDER.sub("", text)
    if MILK_CANDY.search(text):
        return "candy"
    if MILK_POWDER.search(text):
        return "powder"
    if MILK.search(text) and not OTHER_MILK_PRODUCTS.search(text):
        return "liquid"
    return None


def match_product(keyword, name, score, mode="auto", exclude=True, threshold=0.60):
    q, title = normalize(keyword), normalize(name)
    main = re.split(r"加贈|贈送|隨附", title, maxsplit=1)[0]
    qt, tt = tokens(q), set(tokens(main))
    if not qt:
        return False

    # 商品型態優先於字面命中及語意分數，廣泛模式也保留此限制。
    kind = milk_kind(q)
    if kind and milk_kind(main) != kind:
        return False

    compact = lambda s: re.sub(r"[^a-z0-9\u3400-\u9fff]", "", s)
    exact = compact(q) in compact(main) or (kind == "liquid" and q in {"牛奶", "牛乳", "milk"})
    coverage = sum(t in tt if t.isascii() else t in main for t in qt) / len(qt)
    # 型號、容量與版本不可只靠語意相似度。
    required = [t for t in qt if any(c.isdigit() for c in t) or t in {"pro", "max", "ultra", "plus", "mini", "lite", "ti", "xt"}]
    if required and not exact and (not all(t in tt for t in required) or coverage < 1):
        return False
    accessories = ("鼠貼", "防滑貼", "保護殼", "保護貼", "收納包", "替換芯", "濾芯", "滑鼠墊", "充電線", "空瓶", "造型水壺", "screen protector", "mouse skates", "grip tape")
    if exclude and any(t in main and t not in q for t in accessories):
        return False
    if mode == "exact":
        return exact or coverage == 1
    if mode == "broad":
        return exact or score >= threshold
    return exact or (coverage == 1 and score >= threshold - 0.15) or (not required and score >= max(threshold, 0.75))