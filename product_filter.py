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

HEADPHONE_WORD = re.compile(r"耳機|耳麦|耳麥|\b(?:earbuds?|earphones?|headphones?|headsets?)\b")
HEADPHONE_FAMILY = (
    r"air\s*pods|galaxy\s*buds|pixel\s*buds|quiet\s*comfort|qc(?=[\s-]*\d)|"
    r"free\s*buds|link\s*buds|liberty|momentum|jbl\s*tune|jbl\s*live|"
    r"beats\s*(?:studio\s*buds|studio|fit|solo)|jabra\s*elite|earfun\s*air"
)
EDITION = r"pro|ultra|max|plus|lite|mini|fe|se|live|core|active|anc|nc|s"
FAMILY_MODEL = re.compile(
    rf"(?<![a-z0-9])(?P<family>{HEADPHONE_FAMILY})(?![a-z])"
    rf"(?:[\s-]*(?P<before>{EDITION})(?![a-z]))?"
    r"(?:[\s-]*(?P<generation>\d{1,4}))?"
    rf"(?:[\s-]*(?P<after>{EDITION})(?![a-z0-9]))?"
    r"(?![a-z0-9])"
)
CODE_MODEL = re.compile(
    r"(?<![a-z0-9])(?:wh[\s-]*ch|wh|wf|mdr|hd|ie|ath[\s-]*m)"
    r"[\s-]*[a-z]?\d+[a-z0-9]*(?![a-z0-9])"
)
GENERATION = re.compile(r"第?\s*([一二三四五六七八九]|\d+)\s*代")
GENERATION_DIGITS = str.maketrans("一二三四五六七八九", "123456789")
MODEL_LIST = re.compile(r"\s*[/、~～]\s*(?:(?:pro|max|ultra)\s*)?\d+(?!\d)")
HEADPHONE_ACCESSORIES = {
    "case": r"保護[殼套]|耳機[殼套]|耳機收納|防摔[殼套]|收納[包盒袋]|矽膠[殼套]|透明[殼套]|\b(?:protective|carrying|silicone|hard) case\b|\bcase cover\b",
    "tips": r"耳套|耳帽|耳塞(?!式)|耳墊|記憶棉耳|\b(?:ear ?tips?|ear ?pads?)\b",
    "strap": r"防丟繩|掛繩|吊繩|掛[勾鉤](?!式)|耳掛(?!式)|防丟[掛扣]|\b(?:lanyard|ear ?hooks?)\b",
    "plug": r"防塵[塞貼網]|網罩|充電孔塞|\bdust (?:plug|cover)\b",
    "charging": r"充電盒|充電艙|充電倉|充電座|充電線|\bcharging (?:case|dock|cable)\b",
    "parts": r"單[耳隻邊](?!模式|使用|播放|通話|可用)|左耳單品|右耳單品|補單|零件|替換件|空盒|原廠外盒",
    "stand": r"支架|掛架|耳機架|\bheadphone stand\b",
}
HEADPHONE_ACCESSORIES = {key: re.compile(pattern) for key, pattern in HEADPHONE_ACCESSORIES.items()}
INCLUDED_CASE = re.compile(
    r"(?<![不無无])(?:含|內附|隨附|附有|附|配備|標配|搭配|with)\s*"
    r"(?:(?:[a-z0-9-]+|原廠|無線|磁吸|有線|快充)\s*){0,6}"
    r"(?:充電盒|充電艙|充電倉|charging case)"
)
HEADPHONE_LABEL = re.compile(
    r"\b(?:apple|sony|bose|samsung|google|huawei|anker|soundcore|sennheiser|"
    r"jabra|jbl|beats|wireless|bluetooth|tws|earbuds?|earphones?|headphones?|headsets?)\b|"
    r"蘋果|索尼|三星|原廠|藍牙|無線|真無線|入耳式|頭戴式|耳罩式|耳機"
)

PHONE_WORD = re.compile(r"手機|智慧型手機|\b(?:smartphone|cell ?phone)\b")
IPHONE_TYPO = re.compile(r"(?<![a-z0-9])(?:ipone|iphome)(?=\s*\d)", re.IGNORECASE)
PHONE_FAMILY = (
    r"iphone|galaxy\s*(?:z\s*(?:fold|flip)|note|[samf])|pixel|xiaomi|小米|"
    r"redmi(?:\s*note)?|紅米(?:\s*note)?|poco\s*[fmxc]|reno|find\s*[xn]|"
    r"vivo\s*[xvys]|iqoo(?:\s*neo)?|realme|oneplus|xperia|zenfone|rog\s*phone|"
    r"moto\s*(?:edge|g)|motorola\s*edge"
)
PHONE_EDITION = r"pro[\s-]*max|pro[\s-]*plus|pro\+|ultra|plus|mini|lite|edge|max|prime|pro|fe|air|viii|vii|vi|iv|iii|ii|v|i|t|a|e|s|\+"
PHONE_MODEL = re.compile(
    rf"(?<![a-z0-9])(?P<family>{PHONE_FAMILY})[\s-]*"
    r"(?P<number>\d{1,3}|xs|xr|x|se)"
    rf"(?:[\s-]*(?P<edition>{PHONE_EDITION}))?"
    r"(?![a-z0-9])"
)
PHONE_STORAGE = re.compile(r"(?<!\d)(\d+)\s*(gb|tb)(?![a-z])")
PHONE_MODEL_LIST = re.compile(
    rf"\s*[/、~～]\s*(?:\d{{1,2}}(?!\d|\s*(?:gb|tb))|{PHONE_EDITION}(?![a-z0-9]))"
)
PHONE_USED = re.compile(r"二手|中古|福利品|整新機|翻新機|展示機|\b(?:used|pre-owned|refurbished)\b")
PHONE_NON_BODY = re.compile(
    r"手機[殼套膜]|保護[殼套貼膜]|防摔[殼套]|皮套|矽膠套|空壓殼|背蓋|外殼|"
    r"鏡頭[貼膜蓋]|鏡頭保護|玻璃[貼膜]|鋼化[貼膜]|螢幕[貼膜]|滿版玻璃|"
    r"轉接[線頭環器座]|濾鏡轉接|音源[線轉]|充電[器線頭座]|快充頭|傳輸線|"
    r"行動電源|手機支架|車用支架|磁吸支架|自拍棒|掛繩|防塵塞|散熱器|手機配件|"
    r"替換電池|電池更換|螢幕總成|零件機|拆機件|模型機|展示模型|空盒|原廠外盒|"
    r"僅盒裝|維修服務|手機收購|收購手機|高價收購|代購服務|訂金|押金|月租方案|"
    r"\b(?:screen protector|lens protector|phone case|charging cable|power bank|adapter)\b"
)
PHONE_COMPATIBILITY = re.compile(
    rf"(?:適用(?:於)?|相容|兼容|適配|\bcompatible with\b|\bfor\b)\s*"
    rf"(?:(?:apple|蘋果|samsung|三星|google|sony)\s*)?(?:{PHONE_FAMILY})"
)


def correct_phone_spelling(text):
    return IPHONE_TYPO.sub("iPhone", text)


def phone_text(text):
    text = correct_phone_spelling(text).casefold()
    text = re.sub(r"(?<![a-z0-9])(?:samsung|三星)\s*(?=[samf]\s*\d)", "galaxy ", text)
    return re.sub(r"(?<=[a-z])(?=\d+\s*(?:gb|tb)(?![a-z]))", " ", text)


def phone_models(text):
    models = set()
    for match in PHONE_MODEL.finditer(text):
        family = re.sub(r"\s+", "", match["family"])
        family = {"小米": "xiaomi", "紅米": "redmi", "紅米note": "redminote",
                  "motorolaedge": "motoedge"}.get(family, family)
        edition = re.sub(r"[\s-]+", "", match["edition"] or "")
        edition = {"+": "plus", "pro+": "proplus"}.get(edition, edition)
        models.add((family, match["number"], edition))
    return models


def phone_match(query, title):
    query, title = phone_text(query), phone_text(title)
    requested = phone_models(query)
    if not requested and not PHONE_WORD.search(query):
        return None

    # 明確搜尋零件、配件或耳機時，交還原本的商品類型篩選。
    if PHONE_NON_BODY.search(query) or HEADPHONE_WORD.search(query):
        return None

    # 已明確標成隨機附帶的物品，不用來判斷主商品。
    title = re.split(r"\s*(?:[（(【]|\s)(?:含|附|搭贈)\s*", title, maxsplit=1)[0]
    if PHONE_NON_BODY.search(title) or PHONE_COMPATIBILITY.search(title) or HEADPHONE_WORD.search(title):
        return False

    found = phone_models(title)
    if requested:
        if found != requested:
            return False
        if any(PHONE_MODEL_LIST.match(title, match.end()) for match in PHONE_MODEL.finditer(title)):
            return False
    elif not found and not PHONE_WORD.search(title):
        return False

    requested_storage = set(PHONE_STORAGE.findall(query))
    if requested_storage:
        title_storage = set(PHONE_STORAGE.findall(title))
        if any(unit == "tb" or int(size) >= 64 for size, unit in requested_storage):
            # 手機標題常同時顯示 RAM 和儲存容量，例如 12GB + 256GB。
            title_storage = {
                (size, unit) for size, unit in title_storage
                if unit == "tb" or int(size) >= 64 or (size, unit) in requested_storage
            }
        if title_storage != requested_storage:
            return False
    if PHONE_USED.search(query) and not PHONE_USED.search(title):
        return False

    if requested:
        remaining = PHONE_MODEL.sub("", query)
        remaining = PHONE_STORAGE.sub("", remaining)
        remaining = PHONE_USED.sub("", remaining)
        remaining = PHONE_WORD.sub("", remaining)
        remaining = re.sub(r"\b(?:apple|samsung|google|sony|oppo|asus)\b|蘋果|三星|索尼|華碩", "", remaining)
        if not re.search(r"[a-z0-9\u3400-\u9fff]", remaining):
            return True
    return None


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


def headphone_text(text):
    text = GENERATION.sub(lambda match: f" {match[1].translate(GENERATION_DIGITS)} ", text)
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\s*(?:gen(?:eration)?\b)?", r"\1", text)
    roman = {"ii": "2", "iii": "3", "iv": "4"}
    return re.sub(r"\b(?:iii|ii|iv)\b", lambda match: roman[match[0]], text)


def headphone_models(text):
    models = []
    for match in FAMILY_MODEL.finditer(text):
        family = re.sub(r"\s+", "", match["family"])
        if family == "qc":
            family = "quietcomfort"
        edition = tuple(part for part in (match["before"], match["after"]) if part)
        models.append((family, match["generation"] or "", edition))
    for match in CODE_MODEL.finditer(text):
        models.append(("code", re.sub(r"[\s-]+", "", match[0]), ()))
    return set(models)


def headphone_match(query, title, exclude):
    query = headphone_text(query)
    title = headphone_text(title)
    requested = headphone_models(query)
    if not HEADPHONE_WORD.search(query) and not any(
        generation or edition or family not in {"liberty", "momentum"}
        for family, generation, edition in requested
    ):
        return None

    found = headphone_models(title)
    if not found and not HEADPHONE_WORD.search(title):
        return False

    # 同一個標題列出數代相容型號時，不能當作單一型號的耳機本體。
    if requested:
        for family, generation, edition in requested:
            if not any(
                candidate_family == family
                and (not generation or candidate_generation == generation)
                and (not (generation or edition) or candidate_edition == edition)
                for candidate_family, candidate_generation, candidate_edition in found
            ):
                return False

    title_without_included_case = INCLUDED_CASE.sub("", title)
    wanted_parts = {key for key, pattern in HEADPHONE_ACCESSORIES.items() if pattern.search(query)}
    listed_parts = {
        key for key, pattern in HEADPHONE_ACCESSORIES.items()
        if pattern.search(title_without_included_case)
    }
    if wanted_parts:
        if not wanted_parts.issubset(listed_parts):
            return False
    elif exclude:
        if listed_parts or len(found) > 1 or any(
            MODEL_LIST.match(title, match.end()) for match in FAMILY_MODEL.finditer(title)
        ):
            return False

    # 只在查詢明確指定型號且沒有額外規格時，將不同寫法視為精確命中。
    rest = CODE_MODEL.sub("", FAMILY_MODEL.sub("", query))
    for part in wanted_parts:
        rest = HEADPHONE_ACCESSORIES[part].sub("", rest)
    rest = HEADPHONE_LABEL.sub("", rest)
    has_specific_model = any(generation or edition for _, generation, edition in requested)
    if has_specific_model and not re.search(r"[a-z0-9\u3400-\u9fff]", rest):
        return True
    return None


def match_product(keyword, name, score, mode="auto", exclude=True, threshold=0.60):
    q, title = normalize(correct_phone_spelling(keyword)), normalize(name)
    main = re.split(r"加贈|附贈|贈送|隨附|\s+送(?=[\u3400-\u9fff])", title, maxsplit=1)[0]
    qt, tt = tokens(q), set(tokens(main))
    if not qt:
        return False

    # 商品型態優先於字面命中及語意分數，廣泛模式也保留此限制。
    kind = milk_kind(q)
    if kind and milk_kind(main) != kind:
        return False

    phone = phone_match(q, main)
    if phone is False:
        return False

    headphone = headphone_match(q, main, exclude) if phone is None else None
    if headphone is False:
        return False

    compact = lambda s: re.sub(r"[^a-z0-9\u3400-\u9fff]", "", s)
    exact = phone is True or headphone is True or compact(q) in compact(main) or (kind == "liquid" and q in {"牛奶", "牛乳", "milk"})
    coverage = sum(t in tt if t.isascii() else t in main for t in qt) / len(qt)
    # 型號、容量與版本不可只靠語意相似度。
    required = [t for t in qt if any(c.isdigit() for c in t) or t in {"pro", "max", "ultra", "plus", "mini", "lite", "ti", "xt"}]
    if required and not exact and (not all(t in tt for t in required) or coverage < 1):
        return False
    accessories = ("鼠貼", "防滑貼", "保護殼", "保護貼", "收納包", "替換芯", "濾芯", "滑鼠墊", "充電線", "空瓶", "造型水壺", "screen protector", "mouse skates", "grip tape")
    if phone is not True and exclude and any(t in main and t not in q for t in accessories):
        return False
    if mode == "exact":
        return exact or coverage == 1
    if mode == "broad":
        return exact or score >= threshold
    return exact or (coverage == 1 and score >= threshold - 0.15) or (not required and score >= max(threshold, 0.75))