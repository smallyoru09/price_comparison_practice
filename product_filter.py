import re
import unicodedata

MIN_SIMILARITY = 0.60

def normalize(text):
    return unicodedata.normalize('NFKC', text).casefold()

MILK = ('牛奶', '牛乳', '鮮乳', '保久乳', '純乳', 'milk')
FLAVORS = ('調味乳', '巧克力', '香蕉', '草莓', '咖啡', '奶茶', '麥芽', '果汁', '蘋果', '可可', '紅茶', '焙茶', '芒果', '美祿')
OTHER = ('沐浴乳', '乳液', '奶粉', '燕麥奶', '豆奶', '杏仁奶', '奶精', '奶瓶', '造型', '水壺', '空瓶', '優酪乳')

def milk_query(keyword):
    q = normalize(keyword)
    return any(t in q for t in MILK) and not any(t in q for t in OTHER)

def matches_attributes(keyword, name, kind='auto'):
    q, title = normalize(keyword), normalize(name)
    if milk_query(q):
        if not any(t in title for t in MILK):
            return False
        if any(t in title and t not in q for t in OTHER):
            return False
        flavored = any(t in title for t in FLAVORS)
        if kind == 'flavored' and not flavored:
            return False
        if kind in ('fresh', 'long') or (kind == 'auto' and not any(t in q for t in FLAVORS)):
            if flavored:
                return False
        if (kind == 'fresh' or '鮮乳' in q) and ('鮮乳' not in title or '保久乳' in title):
            return False
        if (kind == 'long' or '保久乳' in q) and ('保久乳' not in title or '鮮乳' in title):
            return False
    return True
