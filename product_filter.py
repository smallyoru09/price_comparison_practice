import re
import unicodedata

MIN_SIMILARITY = 0.60

def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

def tokens(text):
    return re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", normalize(text))

def match_product(keyword, name, score, mode="auto", exclude=True, threshold=0.60):
    q, title = normalize(keyword), normalize(name)
    main = re.split(r"加贈|贈送|隨附", title, maxsplit=1)[0]
    qt, tt = tokens(q), set(tokens(main))
    if not qt:
        return False
    compact = lambda s: re.sub(r"[^a-z0-9\u3400-\u9fff]", "", s)
    exact = compact(q) in compact(main)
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
