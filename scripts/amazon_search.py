"""아마존 검색 결과에서 할인 중인 상품을 직접 모은다.

카테고리마다 인기 브랜드와 요즘 뜨는 키워드로 검색하고,
검색 결과에 정가(줄 그은 가격)가 같이 나온 상품만 가져온다.
검색어가 많아서 한 번 실행에 일부만 돌리고 다음 실행에 이어서 한다.
"""
import base64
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
KBEAUTY_QUERIES = KBEAUTY_BRANDS + [
    "medicube zero pore pad", "medicube collagen jelly cream", "medicube age-r booster", "anua heartleaf toner",
    "anua cleansing oil", "anua niacinamide serum", "beauty of joseon relief sun", "beauty of joseon glow serum",
    "d'alba white truffle mist", "abib heartleaf sun essence", "biodance collagen mask", "torriden dive-in serum",
    "round lab birch sunscreen", "skin1004 centella ampoule", "cosrx snail mucin", "cosrx pimple patch",
    "laneige lip sleeping mask", "laneige water bank", "tirtir cushion", "rom&nd juicy lasting tint",
    "peripera ink velvet", "numbuzin no.3 serum", "mixsoon bean essence", "isntree hyaluronic acid sun gel",
    "aestura atobarrier cream", "illiyoon ceramide ato cream", "ma:nyo pure cleansing oil", "dr.jart cicapair",
    "sulwhasoo first care serum", "banila co clean it zero", "medicube booster pro", "goodal green tangerine vita c",
    "mediheal toner pad", "vt cica reedle shot", "celimax noni ampoule", "aprilskin carrotene", "ryo hair loss shampoo",
    "mise en scene perfect serum", "unove deep damage treatment", "dr.g green mild sun", "kaine rosy ceramide",
]
KBEAUTY_QUERIES += [
    "e.l.f. cosmetics", "elf halo glow", "elf power grip primer", "loreal paris", "loreal lash paradise", "maybelline",
    "maybelline sky high mascara", "nyx butter gloss", "nyx fat oil lip drip", "cerave", "la roche-posay", "neutrogena",
    "summer fridays lip butter balm", "sol de janeiro", "drunk elephant", "olaplex", "k18 hair mask", "mielle rosemary oil",
    "revlon one-step", "dyson airwrap", "the ordinary", "paula's choice", "first aid beauty", "tree hut scrub",
    "bubble skincare", "burt's bees", "essence lash princess", "wet n wild", "milani", "physicians formula",
    "kopari", "eos body lotion", "native deodorant", "touchland", "mario badescu", "glow recipe", "tower 28", "kylie cosmetics",
]
FASHION_QUERIES = [
    "gap women", "gap hoodie", "levi's 501 women", "levi's ribcage jeans", "calvin klein women", "tommy hilfiger women",
    "champion reverse weave", "adidas samba", "adidas gazelle", "nike dunk", "nike women", "new balance 530",
    "new balance 9060", "ugg tasman", "ugg classic mini", "ugg tazz", "crocs classic", "birkenstock boston",
    "hoka women", "columbia fleece women", "the north face nuptse", "free people", "carhartt beanie", "carhartt jacket",
    "crz yoga leggings", "crz yoga butterluxe", "colorfulkoala leggings", "ododos women", "sunzel flare leggings",
    "baleaf women", "prettygarden sweater", "anrabess women", "dokotoo women", "zesica women", "merokeety sweater",
    "efan women sweater", "automet women", "trendy queen women", "lillusory sweater", "amazon essentials women sherpa",
    "women baggy jeans", "women cropped cardigan", "women barrel jeans", "women ballet flats", "women mary jane flats",
    "women shoulder bag", "women puffer jacket cropped", "women quarter zip fleece", "claw clip", "gold hoop earrings",
]
LIVING_QUERIES = [
    "stanley quencher", "stanley iceflow", "owala freesip", "yeti rambler", "hydro flask", "dyson v15", "dyson airwrap",
    "shark flexstyle", "shark navigator", "ninja creami", "ninja air fryer", "ninja slushi", "cosori air fryer",
    "bissell little green", "roborock", "eufy robot vacuum", "le creuset", "our place always pan", "caraway cookware",
    "hexclad", "nespresso vertuo", "keurig k-mini", "kitchenaid mixer", "vitamix", "zojirushi", "cuckoo rice cooker",
    "dash mini waffle maker", "levoit air purifier", "levoit humidifier", "coway air purifier", "govee lights",
    "sunset lamp", "barefoot dreams blanket", "bedsure blanket", "silk pillowcase", "kitsch satin pillowcase",
    "the pink stuff", "scrub daddy", "yankee candle", "brita", "lodge cast iron", "pyrex", "oxo", "simplehuman",
    "kindle paperwhite", "apple airtag", "anker power bank", "fujifilm instax", "bose quietcomfort", "jbl flip",
]
FOOD_QUERIES = [
    "chick-fil-a sauce", "jack link's beef jerky", "takis", "cheez-it", "goldfish crackers", "pringles", "doritos",
    "oreo", "reese's", "hershey's holiday", "lindt lindor", "ghirardelli", "starbucks holiday blend", "peppermint bark",
    "pumpkin spice", "girl scout cookies", "trader joe's", "kirkland signature", "liquid iv", "celsius", "prime hydration",
    "olipop", "poppi soda", "kind bars", "rxbar", "quest protein chips", "premier protein", "fairlife", "buldak",
    "shin ramyun", "nongshim", "bibigo", "orion choco pie", "pepero", "honey butter chips", "turtle chips",
    "korean seaweed snack", "matcha", "dubai chocolate", "freeze dried candy", "sour patch kids", "haribo",
    "skinny pop", "smartfood popcorn", "nutella", "jif peanut butter", "maple syrup", "manuka honey",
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


ASIN_IN_URL = re.compile(r"amazon\.com/(?:[^\s\"'<>]*?/)?(?:dp|gp/product)/([A-Z0-9]{10})", re.I)


def discover(state, log, max_queries=6, max_seconds=60):
    """검색엔진에서 'site:amazon.com 검색어'로 아마존 상품번호(ASIN)를 찾아 감시 목록에 넣는다."""
    t0 = time.time()
    watch = state.setdefault("watch", {})
    pos = state.get("disc_pos", 0) % len(QUERIES)
    done, added, fails = 0, 0, 0
    engines = [
        lambda q: "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus("site:amazon.com " + q),
        lambda q: "https://www.bing.com/search?count=50&q=" + urllib.parse.quote_plus("site:amazon.com " + q),
    ]
    while done < max_queries and time.time() - t0 < max_seconds and fails < 6:
        cat, q = QUERIES[pos]
        found = set()
        for eng in engines:
            try:
                raw = fetch(eng(q))
                page = urllib.parse.unquote(urllib.parse.unquote(raw))
                for b64 in re.findall(r"[?&;]u=a1([A-Za-z0-9_\-]+)", raw):  # Bing 이동 링크 풀기
                    try:
                        page += " " + base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode("utf-8", "ignore")
                    except Exception:
                        pass
                got = {a.upper() for a in ASIN_IN_URL.findall(page)}
                got |= {a.upper() for a in re.findall(r"dp\s*(?:›|&#8250;|&rsaquo;)\s*([A-Z0-9]{10})", page)}
                if not got and done < 2:
                    log.append(f"검색엔진 응답 확인: {len(raw)}자 {re.sub(r'\\s+', ' ', raw[:150])}")
                found |= got
            except Exception as e:
                fails += 1
                log.append(f"상품 찾기 실패 '{q}': {str(e)[:60]}")
            if len(found) >= 8:
                break
            time.sleep(1)
        for a in found:
            if a not in watch:
                watch[a] = {"cat": cat, "q": q, "checked": 0}
                added += 1
        log.append(f"상품 찾기 '{q}': {len(found)}개")
        pos = (pos + 1) % len(QUERIES)
        done += 1
    state["disc_pos"] = pos
    log.append(f"감시 목록 새로 추가: {added}개 (전체 {len(watch)}개)")


# 아마존 베스트셀러, 급상승(Movers & Shakers), 신상품 페이지에서 인기 상품을 모은다
CHART_PAGES = [
    ("beauty_any", "gp/bestsellers/beauty"), ("beauty_any", "gp/movers-and-shakers/beauty"),
    ("beauty_any", "gp/new-releases/beauty"), ("beauty_any", "gp/bestsellers/beauty/11060451"),
    ("beauty_any", "gp/movers-and-shakers/beauty/11060451"), ("beauty_any", "gp/bestsellers/beauty/11058281"),
    ("beauty_any", "gp/bestsellers/beauty/11057241"), ("beauty_any", "gp/bestsellers/beauty/11062741"),
    ("food", "gp/bestsellers/grocery"), ("food", "gp/movers-and-shakers/grocery"), ("food", "gp/new-releases/grocery"),
    ("food", "gp/bestsellers/grocery/16322721"), ("food", "gp/bestsellers/grocery/16310231"),
    ("fashion", "gp/bestsellers/fashion"), ("fashion", "gp/movers-and-shakers/fashion"),
    ("fashion", "gp/new-releases/fashion"), ("fashion", "gp/bestsellers/fashion/1040660"),
    ("fashion", "gp/movers-and-shakers/fashion/1040660"), ("fashion", "gp/bestsellers/fashion/679337011"),
    ("fashion", "gp/bestsellers/fashion/15743631"), ("living", "gp/bestsellers/home-garden"),
    ("living", "gp/movers-and-shakers/home-garden"), ("living", "gp/new-releases/home-garden"),
    ("living", "gp/bestsellers/kitchen"), ("living", "gp/movers-and-shakers/kitchen"),
    ("living", "gp/bestsellers/home-garden/1063252"), ("living", "gp/bestsellers/appliances"),
]
CHART_PAGES += [(c, p + "?pg=2") for c, p in CHART_PAGES if "bestsellers" in p]


def discover_charts(state, log, max_pages=10, max_seconds=120):
    t0 = time.time()
    watch = state.setdefault("watch", {})
    pos = state.get("chart_pos", 0) % len(CHART_PAGES)
    added, done = 0, 0
    while done < max_pages and time.time() - t0 < max_seconds:
        cat, path = CHART_PAGES[pos]
        found = set()
        for attempt in range(3):
            try:
                page = fetch("https://www.amazon.com/" + path)
                found = set(re.findall(r'/dp/([A-Z0-9]{10})', page)) | \
                    set(re.findall(r'"id":"([A-Z0-9]{10})"', page)) | set(re.findall(r'data-asin="([A-Z0-9]{10})"', page)) | \
                    set(re.findall(r'(?:&quot;|\\?")(?:asin|id)(?:&quot;|\\?"):(?:&quot;|\\?")([A-Z0-9]{10})', page)) | \
                    set(re.findall(r'/(?:dp|product)(?:/|%2F)(B0[A-Z0-9]{8})', page))
                if found:
                    break
                log.append(f"차트 빈 페이지 {path} ({len(page)}자)")
            except Exception as e:
                log.append(f"차트 실패 {path}: {str(e)[:50]}")
            time.sleep(3)
        for a in found:
            if a not in watch:
                watch[a] = {"cat": cat, "q": path, "checked": 0}
                added += 1
        log.append(f"차트 {path}: {len(found)}개")
        pos = (pos + 1) % len(CHART_PAGES)
        done += 1
    state["chart_pos"] = pos
    log.append(f"차트로 감시 목록 추가: {added}개 (전체 {len(watch)}개)")
