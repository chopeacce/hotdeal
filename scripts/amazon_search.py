"""아마존 검색 결과에서 할인 중인 상품을 직접 모은다.

카테고리마다 인기 브랜드와 요즘 뜨는 키워드로 검색하고,
검색 결과에 정가(줄 그은 가격)가 같이 나온 상품만 가져온다.
검색어가 많아서 한 번 실행에 일부만 돌리고 다음 실행에 이어서 한다.
"""
import html
import re
import time
import urllib.parse
import urllib.request

KBEAUTY_BRANDS = [
    "medicube", "abib", "d'alba", "cosrx", "anua", "beauty of joseon", "torriden", "round lab", "skin1004",
    "biodance", "mixsoon", "numbuzin", "laneige", "innisfree", "some by mi", "isntree", "tirtir", "rom&nd",
    "clio", "peripera", "ma:nyo", "illiyoon", "aestura", "dr.jart+", "sulwhasoo", "banila co", "heimish",
    "purito", "axis-y", "haruharu wonder", "i'm from", "goodal", "mediheal", "vt cosmetics", "celimax",
    "centellian24", "etude", "missha", "aprilskin", "dr.g", "kaine", "cos de baha", "mise en scene",
    "ryo shampoo", "unove", "amuse", "fwee", "hince", "3ce", "espoir", "make p:rem", "beplain", "skinfood",
    "holika holika", "the face shop", "nature republic", "benton", "by wishtrend", "klairs", "neogen",
    "jumiso", "manyo factory", "mary&may", "ottie", "pyunkang yul", "sioris", "son&park", "wellage",
]
KBEAUTY_QUERIES = [b + " korean" for b in KBEAUTY_BRANDS] + [
    "korean skincare set", "korean sunscreen", "korean sheet mask", "korean toner pads", "korean lip tint",
    "korean cushion foundation", "snail mucin", "rice toner", "pdrn serum", "collagen overnight mask",
]
FASHION_QUERIES = [
    "women oversized sweater trendy", "women cropped cardigan", "baggy jeans women", "wide leg pants women trendy",
    "women quarter zip pullover fleece", "women puffer jacket cropped", "women lounge set two piece",
    "women ballet flats", "mary jane shoes women", "women platform sneakers", "ugg tasman", "ugg mini boots",
    "new balance women sneakers", "adidas women sneakers", "nike women", "crocs classic clog", "birkenstock boston",
    "levi's women jeans", "carhartt beanie", "women crossbody bag trendy", "women shoulder bag y2k",
    "tote bag women nylon", "claw clips hair", "gold hoop earrings women", "pearl necklace women", "satin midi skirt",
    "leg warmers women", "women leggings butt lift", "women yoga set", "women winter coat wool",
    "men oversized hoodie", "men baggy jeans", "men puffer jacket", "dokotoo women", "prettygarden women",
    "anrabess women", "zesica women", "trendy queen women", "efan women", "automet women",
]
LIVING_QUERIES = [
    "stanley quencher tumbler", "owala freesip", "yeti tumbler", "dyson vacuum", "shark vacuum", "shark flexstyle",
    "ninja creami", "ninja air fryer", "cosori air fryer", "bissell little green", "robot vacuum mop",
    "le creuset", "our place always pan", "hexclad", "nespresso vertuo", "keurig coffee maker", "vitamix blender",
    "kitchenaid stand mixer", "levoit air purifier", "levoit humidifier", "sunset lamp", "led strip lights bedroom",
    "silk pillowcase", "weighted blanket", "aesthetic bedding set", "acrylic organizer", "fridge organizer bins",
    "label maker", "candle warmer lamp", "shower head filter", "electric toothbrush oral-b", "water flosser",
    "glass cups with bamboo lids", "electric kettle gooseneck", "rice cooker zojirushi", "cuckoo rice cooker",
    "kindle paperwhite", "apple airtag", "anker power bank", "instax mini", "bose headphones", "jbl speaker",
]
FOOD_QUERIES = [
    "korean snacks box", "buldak ramen", "korean ramen noodles", "shin ramyun", "korean seaweed snack",
    "tteokbokki", "gochujang", "korean bbq sauce", "matcha powder", "protein bars", "protein powder",
    "coffee beans whole", "k-cup pods", "nespresso vertuo pods", "starbucks coffee", "liquid iv", "celsius energy drink",
    "olive oil", "manuka honey", "mixed nuts", "lindt chocolate", "kettle chips", "beef jerky", "gummy vitamins",
    "collagen powder", "electrolyte powder", "oatly", "cereal", "dubai chocolate", "freeze dried candy",
]
QUERIES = ([("kbeauty", q) for q in KBEAUTY_QUERIES] + [("fashion", q) for q in FASHION_QUERIES]
           + [("living", q) for q in LIVING_QUERIES] + [("food", q) for q in FOOD_QUERIES])

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def _money(s):
    try:
        return float(s.replace(",", ""))
    except Exception:
        return None


def _reviews(s):
    s = s.strip().replace(",", "")
    mult = 1
    if s.upper().endswith("K"):
        s, mult = s[:-1], 1000
    try:
        return int(float(s) * mult)
    except Exception:
        return None


def big_image(url):
    return re.sub(r"\._[^/]*?_\.(jpg|png|webp)$", r"._AC_SL600_.\1", url)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                                               "Accept": "text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "ignore")


def parse(page):
    out = []
    starts = [m for m in re.finditer(r'data-asin="([A-Z0-9]{10})"[^>]*data-component-type="s-search-result"', page)]
    if not starts:
        starts = [m for m in re.finditer(r'data-component-type="s-search-result"[^>]*data-asin="([A-Z0-9]{10})"', page)]
    for i, m in enumerate(starts):
        block = page[m.start(): starts[i + 1].start() if i + 1 < len(starts) else m.start() + 60000]
        asin = m.group(1)
        titles = re.findall(r'<h2[^>]*aria-label="([^"]+)"', block) + \
            re.findall(r'<h2[^>]*>\s*(?:<a[^>]*>)?\s*<span[^>]*>([^<]{8,})</span>', block)
        if not titles:
            continue
        title = html.unescape(max(titles, key=len)).replace("Sponsored Ad - ", "").strip()
        pm = re.search(r'class="a-price"[^>]*>\s*<span class="a-offscreen">\$([\d,]+\.\d{2})', block)
        lm = re.search(r'class="a-price a-text-price"[^>]*data-a-strike="true"[^>]*>\s*<span class="a-offscreen">\$([\d,]+\.\d{2})', block) \
            or re.search(r'data-a-strike="true"[^>]*>\s*<span class="a-offscreen">\$([\d,]+\.\d{2})', block)
        if not pm or not lm:
            continue  # 할인 표시가 없는 상품은 건너뛴다
        price, orig = _money(pm.group(1)), _money(lm.group(1))
        if not price or not orig or price >= orig:
            continue
        kind = "typical" if re.search(r"Typical(?: price)?:", block) else "list"
        rm = re.search(r'([0-5]\.\d) out of 5 stars', block)
        vm = re.search(r'aria-label="([\d,.]+K?) ratings?"', block) or \
            re.search(r'<span class="a-size-(?:base|small|mini)[^"]*s-underline-text">\(?([\d,.]+K?)\)?</span>', block)
        im = re.search(r'class="s-image"[^>]*src="([^"]+)"', block) or re.search(r'src="([^"]+)"[^>]*class="s-image"', block)
        out.append({
            "asin": asin, "title": title[:160], "amz_price": price, "list_price": orig, "list_kind": kind,
            "rating": float(rm.group(1)) if rm else None, "reviews": _reviews(vm.group(1)) if vm else None,
            "amz_image": big_image(im.group(1)) if im else None,
            "sponsored": "Sponsored" in block[:3000],
        })
    return out


def run(state, log, max_queries=18, max_seconds=240):
    """검색어를 차례로 돌려서 할인 상품 목록을 돌려준다. state에 다음 시작 위치를 저장한다."""
    t0 = time.time()
    pos = state.get("search_pos", 0) % len(QUERIES)
    items, done, fails = [], 0, 0
    while done < max_queries and time.time() - t0 < max_seconds and fails < 3:
        cat, q = QUERIES[pos]
        url = "https://www.amazon.com/s?k=" + urllib.parse.quote_plus(q)
        try:
            page = fetch(url)
            got = parse(page)
            if not got and ("captcha" in page.lower() or "api-services-support" in page):
                fails += 1
                log.append(f"아마존 검색 막힘: {q}")
            else:
                fails = 0
                for g in got:
                    g["cat"], g["query"] = cat, q
                items.extend(got)
                log.append(f"아마존 검색 '{q}': 할인 상품 {len(got)}개")
        except Exception as e:
            fails += 1
            log.append(f"아마존 검색 실패 '{q}': {str(e)[:80]}")
        pos = (pos + 1) % len(QUERIES)
        done += 1
        time.sleep(1.2)
    state["search_pos"] = pos
    return items
