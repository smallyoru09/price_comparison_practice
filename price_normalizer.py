import re
from product_filter import normalize

MEASURE = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(毫升|公升|ml|kg|公斤|公克|克|cc|l|g)(?![a-z])')
PACK = re.compile(r'(\d+)\s*(?:入|瓶|罐|盒|包|件|袋)')
MULT = re.compile(r'^\s*(?:[x×*]\s*(\d+)|[（(]?\s*(\d+)\s*(?:入|瓶|罐|盒|包|件|袋))')

def attributes(name, price):
    text = normalize(name)
    empty = dict(size=None, quantity=None, unit=None, unit_price=None)
    measures = list(MEASURE.finditer(text))
    # 多規格、價格區間或贈品資訊無法安全換算。
    if len(measures) != 1 or re.search(r'任選|混搭|多規格|口味可選|起售|加購|贈|\d\s*[-~～]\s*\d', text):
        return empty
    m = measures[0]
    value, suffix = float(m[1]), m[2]
    unit = 'L' if suffix in ('毫升','公升','ml','cc','l') else 'kg'
    size = value / 1000 if suffix in ('毫升','ml','cc','公克','克','g') else value
    counts = {int(x) for x in PACK.findall(text)}
    mult = MULT.match(text[m.end():])
    if mult:
        counts.add(int(mult[1] or mult[2]))
    if len(counts) > 1 or (not counts and re.search(r'整箱|箱購|組合|多入', text)):
        return empty
    quantity = next(iter(counts), 1)
    if size <= 0 or quantity <= 0:
        return empty
    return dict(size=size, quantity=quantity, unit=unit, unit_price=round(price/(size*quantity), 4))
