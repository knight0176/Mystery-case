"""Roll a design seed for a mystery case.

Avoids values used in the most recent cases recorded in records.txt,
so consecutive cases do not drift back to the same setting/motive.

Usage (use `python` or `py` instead of `python3` on Windows if needed):
    python3 roll.py                                 # roll everything
    python3 roll.py --fix 時代=1920年代 --fix 國家=美國   # fix values for this case
    python3 roll.py --only 地區=歐洲,北美 --only 世界觀=寫實  # restrict choices (player preferences)
    python3 roll.py --recent 3 --records path/to/records.txt
"""
import argparse
import os
import random
import re
import sys

rng = random.SystemRandom()

# Tables were compiled from mystery films, series, games and SFF whodunnit lists
# (e.g. ship-bound, monastery, submarine, island-resort, space-mission and
# fantasy-noir settings). Only settings/atmosphere are taken, never plots.
TABLES = {
    "時代": [
        "都鐸時代（1500年代）", "1700年代", "1800年代前期", "1890年代", "1900–1910年代", "1920年代", "1930年代", "1940年代",
        "1950年代", "1960年代", "1970年代", "1980年代", "1990年代", "2000年後",
    ],
    "場景": [
        "鄉間宅邸", "城市公寓大樓", "書店或古董店", "火車", "郵輪或渡輪",
        "劇院或歌劇院", "酒莊", "滑雪山屋", "天文台或研究站", "醫院或療養院",
        "報社", "馬戲團或巡迴劇團", "修道院", "電影片場", "拍賣行", "大學學院",
        "飯店", "博物館", "燈塔或小島", "礦區小鎮", "賽馬場", "大使館",
        "錄音室", "遊艇", "植物園或溫室", "寄宿學校", "潛艇", "熱帶度假島",
        "帆船或捕鯨船", "衰敗的港口城市", "宗教團體的封閉聚落", "極地科考站",
    ],
    "動機": [
        "錢或貪婪", "復仇", "愛情或嫉妒", "保護某人", "掩蓋過去的罪", "繼承",
        "信念或理想", "被勒索", "出於憐憫", "守住身分秘密", "野心或名聲", "恐懼與自保",
    ],
    "死法": [
        "毒", "墜落", "溺水", "勒斃或窒息", "鈍器", "刀", "槍", "過敏或藥物",
        "低溫或高溫", "電擊", "一氧化碳",
    ],
    "兇手位置": [
        "報案人或發現屍體的人", "死者最信任的人", "死者的家人",
        "看起來最不可能的人", "外來訪客", "僕人或員工",
        "協助調查的人（醫生、警察、律師）", "跟死者公開衝突的人（最先被懷疑者）",
        "受死者照顧或資助的人", "生意夥伴",
    ],
}

# Countries grouped by region: a region is rolled first, then a country in it,
# so the result is not dominated by whichever region has the most entries.
REGIONS = {
    "歐洲": [
        "英國", "愛爾蘭", "法國", "義大利", "德國", "奧地利", "瑞士", "北歐",
        "荷蘭或比利時", "西班牙或葡萄牙", "希臘", "東歐", "俄羅斯",
    ],
    "北美": ["美國", "加拿大"],
    "大洋洲": ["澳洲", "紐西蘭"],
    "拉丁美洲": ["墨西哥", "阿根廷", "巴西", "古巴"],
    "東亞": ["日本", "中國", "韓國", "台灣", "香港"],
    "東南亞": ["泰國", "越南", "新加坡或馬來西亞"],
    "南亞": ["印度"],
    "中東與北非": ["埃及", "土耳其", "摩洛哥", "伊朗"],
    "非洲": ["南非", "肯亞"],
}

# Non-realistic worlds. When one is rolled, 時代/國家 are replaced by it.
FANTASY_WORLDS = [
    "蒸汽龐克城市", "太空站或星際飛船", "近未來科技公司園區", "魔法學院",
    "平行歷史（某段歷史走向不同）", "深海研究基地", "有超自然規則的古堡",
    "浮空城市", "末日後的避難所", "時間迴圈小鎮", "童話王國", "賽博龐克都市",
    "帶奇幻元素的西部小鎮", "神話眾神的宴會", "夢境或虛擬實境世界",
    "世代飛船", "1940年代風格的太空郵輪", "魔法黑色都市（腐敗警察與幫派）",
    "返航中的火星任務", "異界小島上的永恆樂園",
]
FANTASY_CHANCE = 0.4

# Genre keyword the designer uses to search films, series and games for atmosphere.
GENRES = [
    "黑色電影", "哥德恐怖", "溫馨推理", "硬科幻", "蒸汽龐克", "西部片", "諜報驚悚",
    "宮廷劇", "喜劇推理", "心理驚悚", "民間傳說", "太空歌劇", "賽博龐克", "時代劇",
    "奇幻冒險", "災難片",
]

TRICKS = [
    "假死亡時間", "誠實但認錯的證人", "靠口供拼出格局", "物品轉手",
    "偽裝成意外或自殺", "兩人都說真話但時間有落差", "不在場證明是真的但犯案不需在場",
    "密室", "替身或身分調換", "兇器消失或藏在眼前", "被利用的第三者",
]

TWISTS = [
    "死者身分不是表面那樣", "有共犯", "其實有兩樁罪、兩個兇手",
    "死因跟大家以為的不一樣", "兇手原本要殺的是另一個人",
    "案發時間不是大家以為的那天", "委託人或報案人有所隱瞞",
]
TWIST_CHANCE = 0.3


def parse_seed(text):
    """Parse 'k=v; k=v' (half- or full-width separators) into a dict."""
    seed = {}
    for part in re.split(r"[;；]", text):
        if "=" in part:
            k, v = part.split("=", 1)
            seed[k.strip()] = v.strip()
    return seed


def recent_seeds(records_path, n):
    if not os.path.exists(records_path):
        return []
    seeds = []
    with open(records_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            for field in line.split("|"):
                if "時代=" in field or "動機=" in field:
                    seeds.append(parse_seed(field))
                    break
    return seeds[-n:]


def pick(options, avoid):
    allowed = [o for o in options if o not in avoid]
    return rng.choice(allowed or options)


def parse_only(items):
    """Parse ['key=v1,v2', ...] into {key: [v1, v2]}."""
    return {k: [v.strip() for v in re.split(r"[,，]", vals) if v.strip()]
            for k, vals in parse_seed(";".join(items)).items()}


def bank_seeds(index_path):
    """Seeds of question-bank cases not yet played (they must not be repeated either)."""
    if not os.path.exists(index_path):
        return []
    seeds = []
    with open(index_path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or "|" not in line:
                continue
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 5 and parts[2] in ("出題中", "未玩", "進行中"):
                seeds.append(parse_seed(parts[4]))
    return seeds


def roll(fixed=None, only=None, recent=None):
    """Roll one design seed. `recent` is a list of seed dicts whose values should be avoided."""
    fixed = fixed or {}
    only = only or {}
    recent = recent or []

    def restrict(key, options):
        if key not in only:
            return options
        return [o for o in options if o in only[key]] or options

    result = {}

    if "世界觀" in fixed:
        result["世界觀"] = fixed["世界觀"]
    else:
        avoid = {s.get("世界觀") for s in recent}
        chance = FANTASY_CHANCE
        if "世界觀" in only:
            allow_real = "寫實" in only["世界觀"]
            allow_fantasy = any(v.startswith("架空") for v in only["世界觀"])
            chance = 0.0 if not allow_fantasy else (1.0 if not allow_real else FANTASY_CHANCE)
        if rng.random() < chance:
            worlds = [w for w in FANTASY_WORLDS if f"架空：{w}" not in avoid] or FANTASY_WORLDS
            result["世界觀"] = "架空：" + rng.choice(worlds)
        else:
            result["世界觀"] = "寫實"
    fantasy = result["世界觀"].startswith("架空")

    if fantasy and "國家" not in fixed:
        result["國家"] = "—"
    elif "國家" in fixed:
        result["國家"] = fixed["國家"]
    else:
        regions = restrict("地區", list(REGIONS))
        countries = restrict("國家", [c for r in regions for c in REGIONS[r]])
        avoid = {s.get("國家") for s in recent}
        allowed_regions = [r for r in regions
                           if any(c in countries and c not in avoid for c in REGIONS[r])] or regions
        region = rng.choice(allowed_regions)
        pool = [c for c in REGIONS[region] if c in countries] or REGIONS[region]
        result["國家"] = pick(pool, avoid)

    for key, options in TABLES.items():
        if fantasy and key == "時代" and key not in fixed:
            result[key] = "—"
            continue
        if key in fixed:
            result[key] = fixed[key]
            continue
        avoid = {s[key] for s in recent if key in s}
        result[key] = pick(restrict(key, options), avoid)

    if "詭計" in fixed:
        result["詭計"] = fixed["詭計"]
    else:
        used = set()
        for s in recent:
            used.update(t.strip() for t in s.get("詭計", "").split("+") if t.strip())
        allowed = [t for t in TRICKS if t not in used]
        if len(allowed) < 2:
            allowed = TRICKS
        result["詭計"] = "+".join(rng.sample(allowed, 2))

    if "靈感類型" in fixed:
        result["靈感類型"] = fixed["靈感類型"]
    else:
        avoid = {s.get("靈感類型") for s in recent}
        result["靈感類型"] = pick(GENRES, avoid)

    if "轉折" in fixed:
        result["轉折"] = fixed["轉折"]
    else:
        result["轉折"] = rng.choice(TWISTS) if rng.random() < TWIST_CHANCE else "無"

    return result


def format_seed(seed):
    return "; ".join(f"{k}={v}" for k, v in seed.items())


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", action="append", default=[], help="key=value fixed for this case")
    ap.add_argument("--only", action="append", default=[],
                    help="key=v1,v2 restrict a key to these values (player preferences)")
    ap.add_argument("--recent", type=int, default=3)
    ap.add_argument("--records", default=os.path.join(here, "..", "records.txt"))
    ap.add_argument("--index", default=os.path.join(here, "..", "cases", "index.txt"))
    args = ap.parse_args()

    recent = recent_seeds(args.records, args.recent) + bank_seeds(args.index)
    seed = roll(parse_seed(";".join(args.fix)), parse_only(args.only), recent)

    sys.stdout.reconfigure(encoding="utf-8")
    print(format_seed(seed))


if __name__ == "__main__":
    main()
