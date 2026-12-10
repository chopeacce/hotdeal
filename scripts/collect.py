#!/usr/bin/env python3
"""미쿡집핫딜 딜 수집기.

공개 RSS 피드(Slickdeals, DealNews, camelcamelcamel)에서 아마존 딜만 골라
ASIN을 뽑고, 내 어소시에이트 태그를 붙여 data/deals.json에 저장한다.
GitHub Actions가 매시간 실행한다. 표준 라이브러리만 쓴다.
"""
import collections
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amazon_search  # noqa: E402
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# ---------------- 설정 ----------------
TAG = os.environ.get("AMAZON_TAG", "mikookziphotdeal-20")  # 사이트 전용 트래킹 ID (인스타는 mikookzip-20)
MAX_AGE_HOURS = 24          # 아마존 규정: 가격 정보는 24시간 넘게 두지 않는다
MAX_DEALS = 4000
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")  # 있으면 제목을 한국어로 번역

FEEDS = [
    ("Slickdeals", "https://slickdeals.net/newsearch.php?mode=frontpage&searcharea=deals&searchin=first&rss=1"),
    ("Slickdeals", "https://slickdeals.net/newsearch.php?q=amazon&searcharea=deals&searchin=first&rss=1"),
    ("DealNews", "https://www.dealnews.com/?rss=1"),
    ("camelcamelcamel", "https://camelcamelcamel.com/top_drops/feed"),
    ("Reddit", "https://www.reddit.com/r/amazondeals/new/.rss"),
    ("Reddit", "https://www.reddit.com/r/deals/new/.rss"),
    ("Slickdeals", "https://slickdeals.net/newsearch.php?mode=popdeals&searcharea=deals&searchin=first&rss=1"),
]
# 할인코드 딜을 많이 모으려고 Slickdeals 검색 결과를 여러 페이지 읽는다
for _q in ["promo code", "code", "coupon code", "w/ code", "amazon code", "clip coupon", "50% off code", "amazon"]:
    for _p in (1, 2, 3):
        FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_q)
                      + f"&searcharea=deals&searchin=first&sort=newest&rss=1&page={_p}"))
for _q in ["skincare", "korean skincare", "cosrx", "sunscreen", "serum", "makeup", "hair", "beauty",
           "snack", "grocery", "coffee", "protein", "women's", "men's", "dress", "jacket", "sneakers",
           "kitchen", "home", "storage", "bedding", "cleaning"]:
    FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_q + " amazon")
                  + "&searcharea=deals&searchin=first&sort=newest&rss=1&page=1"))
# 꼭 챙겨야 하는 인기 브랜드는 매번 확인한다
for _q in ["owala", "stanley", "yeti", "dyson", "ninja", "e.l.f.", "medicube", "cerave", "laneige", "ugg"]:
    FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_q)
                  + "&searcharea=deals&searchin=first&sort=newest&rss=1"))
    FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_q)
                  + "&searcharea=forum&searchin=first&sort=newest&rss=1"))
# 뷰티, 간식, 패션은 인기 브랜드를 매번 확인한다 (특히 패션)
PRIORITY_QUERIES = [
    # 뷰티
    "vt cosmetics", "d'alba", "medicube", "elf cosmetics", "maybelline", "loreal", "nyx", "la roche-posay", "cosrx", "anua", "beauty of joseon", "biodance",
    "olaplex", "sol de janeiro", "summer fridays", "drunk elephant", "tree hut", "mielle",
    # 간식
    "takis", "cheez-it", "goldfish", "jack link's", "chick-fil-a", "oreo", "lindt", "reese's", "liquid iv", "celsius",
    # 패션
    "gap", "levi's", "new balance", "adidas", "nike", "free people", "crocs", "birkenstock", "carhartt",
    "columbia", "the north face", "smirly", "tommy hilfiger", "chefman", "calvin klein", "champion", "crz yoga", "amazon essentials", "hanes", "uggs", "hoka",
]
for _q in PRIORITY_QUERIES:
    FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_q)
                  + "&searcharea=deals&searchin=first&sort=newest&rss=1"))
CORE_FEEDS = len(FEEDS)
ROTATE_FEEDS = []
for _cat_q in (amazon_search.KBEAUTY_QUERIES + amazon_search.FASHION_QUERIES
               + amazon_search.LIVING_QUERIES + amazon_search.FOOD_QUERIES):
    ROTATE_FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_cat_q)
                         + "&searcharea=deals&searchin=first&sort=newest&rss=1"))
for _q in ["amazon", "promo code", "code", "coupon code"]:
    for _p in range(4, 11):
        ROTATE_FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_q)
                             + f"&searcharea=deals&searchin=first&sort=newest&rss=1&page={_p}"))
for _q in ["promo code amazon", "code amazon", "coupon code amazon", "amazon promo"]:
    for _p in (1, 2, 3):
        FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_q)
                      + f"&searcharea=forum&searchin=first&sort=newest&rss=1&page={_p}"))
for _q in ["promo code", "code"]:
    for _p in (1, 2):
        FEEDS.append(("Slickdeals", "https://slickdeals.net/newsearch.php?q=" + urllib.parse.quote(_q)
                      + f"&forumchoice%5B%5D=9&searchin=first&sort=newest&rss=1&page={_p}"))
CODE_DAYS = 3               # 할인코드 딜은 7일까지 보여준다 (가격은 24시간 지나면 숨김)
# 미국 인기 딜 블로그들 (유명 브랜드 아마존 딜과 할인코드가 많음)
BLOG_FEEDS = [
    ("Hip2Save", "https://hip2save.com/feed/"),
    ("Hip2Save", "https://hip2save.com/category/amazon/feed/"),
    ("Hip2Save", "https://hip2save.com/category/beauty/feed/"),
    ("KrazyCouponLady", "https://thekrazycouponlady.com/feed/"),
    ("KrazyCouponLady", "https://thekrazycouponlady.com/rss"),
    ("KrazyCouponLady", "https://thekrazycouponlady.com/feed/rss/"),
    ("RainingHotCoupons", "https://www.raininghotcoupons.com/feed/"),
    ("DealsFinders", "https://dealsfinders.com/feed/"),
    ("TheSavvyCouple", "https://www.thesavvycouple.com/feed/"),
    ("BargainBabe", "https://www.bargainbabe.com/feed/"),
    ("QueenBeeCoupons", "https://www.queenbeecoupons.com/feed/"),
    ("FrugalBuzz", "https://www.frugalbuzz.com/feed/"),
    ("Kollel Budget", "https://www.kollelbudget.com/feed/"),
    ("9to5Toys", "https://9to5toys.com/feed/"),
    ("9to5Toys", "https://9to5toys.com/guides/amazon/feed/"),
    ("PassionForSavings", "https://passionforsavings.com/feed/"),
    ("LivingRichWithCoupons", "https://www.livingrichwithcoupons.com/feed"),
    ("TheFreebieGuy", "https://thefreebieguy.com/feed/"),
    ("MojoSavings", "https://www.mojosavings.com/feed"),
    ("BensBargains", "https://www.bensbargains.com/rss/"),
    ("DealNews", "https://www.dealnews.com/c142/Health-Beauty/?rss=1"),
    ("DealNews", "https://www.dealnews.com/c202/Clothing-Accessories/?rss=1"),
    ("DealNews", "https://www.dealnews.com/c196/Home-Garden/?rss=1"),
    ("DealNews", "https://www.dealnews.com/s313/Amazon/?rss=1"),
]
FEEDS += BLOG_FEEDS
ATOM = "{http://www.w3.org/2005/Atom}"

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "deals.json")
STATE_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "state.json")
BLOCK_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "blocklist.txt")
MY_DEALS = os.path.join(os.path.dirname(__file__), "..", "data", "my-deals.txt")
BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
UA = "Mozilla/5.0 (compatible; MikookzipHotdeal/1.0)"

# ---------------- 파싱 도구 ----------------
ASIN_PATTERNS = [
    re.compile(r"amazon\.com/(?:[^\s\"'<>]*?/)?(?:dp|gp/product|gp/aw/d|exec/obidos/ASIN)/([A-Z0-9]{10})", re.I),
    re.compile(r"camelcamelcamel\.com/product/([A-Z0-9]{10})", re.I),
]
CODE_RE = re.compile(
    r"(?i:promo\s*code|coupon\s*code|discount\s*code|use\s*code|apply\s*code|w/\s*code|with\s*code|code)\s*[:\-]?\s*[\"“']?([A-Z0-9]{4,16})\b"
)
CLIP_RE = re.compile(r"clip(?:pable)?\s+(?:the\s+)?(?:\$?\d+%?\s*(?:off\s*)?)?coupon|coupon\s+on\s+(?:product\s+)?page", re.I)
PRICE_RE = re.compile(r"\$\s?(\d{1,5}(?:,\d{3})*(?:\.\d{2})?)")
ORIG_RE = re.compile(r"(?:reg\.?|list|was|orig(?:inal)?\.?|retail)\s*:?\s*\$\s?(\d{1,5}(?:,\d{3})*(?:\.\d{2})?)", re.I)
NOT_CODES = {"AMAZON", "PRIME", "FREE", "SHIPPING", "COUPON", "PROMO", "CODE", "CLIP", "OFF", "SAVE", "DEAL"}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


LOG = []
MISSED = []
RESOLVE_BUDGET = [400]
RUN_START = time.time()   # 한 번 실행에 이동 링크를 따라가는 최대 횟수
RESOLVE_CACHE = {}


LINK_CACHE_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "link-cache.json")
try:
    LINK_ASIN = json.load(open(LINK_CACHE_FILE, encoding="utf-8"))
except Exception:
    LINK_ASIN = {}


def follow(url):
    """리다이렉트를 따라가서 최종 주소를 돌려준다."""
    key = url.split("?utm_")[0]
    if key in LINK_ASIN:
        return f"amazon.com/dp/{LINK_ASIN[key]}" if LINK_ASIN[key] else ""
    if url in RESOLVE_CACHE:
        return RESOLVE_CACHE[url]
    if RESOLVE_BUDGET[0] <= 0 or time.time() - RUN_START > 4 * 60:  # 링크 추적은 최대 4분
        return ""
    RESOLVE_BUDGET[0] -= 1
    final = ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            final = r.geturl()
            if not find_asin(final):  # 중간 페이지면 본문에서 아마존 링크를 찾는다
                body = r.read(2000000).decode("utf-8", "ignore")
                final += " " + body
                # 딜 사이트 글 페이지 안에 숨어 있는 아마존 상품번호(ASIN)를 찾는다
                m = re.search(r"asin[\"'=:\s]{1,6}(B0[A-Z0-9]{8})", urllib.parse.unquote(body), re.I)
                if not m:
                    c = collections.Counter(re.findall(r"\b(B0[A-Z0-9]{8})\b", body))
                    m = c.most_common(1)[0][0] if c else None
                    if m:
                        final += f" amazon.com/dp/{m}"
                else:
                    final += f" amazon.com/dp/{m.group(1).upper()}"
    except urllib.error.HTTPError as e:
        final = e.geturl() or ""
        LOG.append(f"링크추적 {e.code}: {url[:70]}")
    except Exception as e:
        LOG.append(f"링크추적 실패 {type(e).__name__}: {url[:70]}")
    else:
        if len(LOG) < 120:
            am = re.findall(r"amazon\.com[^\s\"'<>]{0,80}", urllib.parse.unquote(urllib.parse.unquote(final)))
            LOG.append(f"링크추적 {len(final)}자, 아마존 {len(am)}개 {am[:2]}: {url[:60]}")
    RESOLVE_CACHE[url] = final
    LINK_ASIN[key] = find_asin(final) or ""
    return final


def resolve_asin(link, desc_html):
    hrefs = re.findall(r'href=["\']([^"\']+)', html.unescape(desc_html or ""))
    cands = [link] + [h for h in hrefs if re.search(r"/lw/|go\.|redirect", h, re.I)]
    for h in cands[:2]:
        if h.startswith("http"):
            a = find_asin(follow(h))
            if a:
                return a
    return None


def find_asin(text):
    text = urllib.parse.unquote(urllib.parse.unquote(text))
    for p in ASIN_PATTERNS:
        m = p.search(text)
        if m:
            return m.group(1).upper()
    return None


def money(s):
    return float(s.replace(",", ""))


def strip_tags(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse_item(source, item):
    get = lambda tag: (item.findtext(tag) or "")
    title = strip_tags(get("title"))
    link = get("link")
    desc_html = get("description") + get("{http://purl.org/rss/1.0/modules/content/}encoded")
    blob = " ".join([link, desc_html, title])
    lower = strip_tags(desc_html).lower() + " " + title.lower()

    asin = find_asin(blob)
    if not asin:
        for short in re.findall(r'https?://(?:amzn\.to|a\.co|link\.amazon)/[A-Za-z0-9/_\-]+', html.unescape(desc_html or "") + " " + link)[:2]:
            key = "short:" + short
            if key in LINK_ASIN:
                asin = LINK_ASIN[key] or None
            elif RESOLVE_BUDGET[0] > 0:
                RESOLVE_BUDGET[0] -= 1
                asin = find_asin(resolve(short))
                LINK_ASIN[key] = asin or ""
            if asin:
                break
    if not asin and ("amazon" in lower):
        asin = resolve_asin(link, desc_html)  # 딜 사이트의 이동 링크를 따라가서 아마존 상품번호를 찾는다
    if not asin:
        if "amazon" in lower and len(MISSED) < 8:
            MISSED.append(f"{source}: {title[:60]} | {link[:120]}")
        return None  # 아마존 상품이 아니면 버린다

    cm = re.match(r"^(.*?)\s+-\s+down\s+([\d.]+)%\s+\(\$[\d,.]+\)\s+to\s+\$([\d,.]+)\s+from\s+\$([\d,.]+)", title)
    if cm:  # camelcamelcamel: "제목 - down 30% ($12) to $28 from $40"
        pct = round(float(cm.group(2)))
        if pct < 20:
            return None
        return base_deal(source, item, asin, cm.group(1), money(cm.group(3)), money(cm.group(4)), pct, None, False, None)
    if "amazon" not in lower and source != "camelcamelcamel" and "amazon.com" not in urllib.parse.unquote(blob).lower():
        return None

    text = title + " " + strip_tags(desc_html)
    code = None
    for m in CODE_RE.finditer(text):
        c = m.group(1)
        if c.isupper() and c not in NOT_CODES and (any(ch.isdigit() for ch in c) or len(c) >= 6):
            code = c
            break
    clip = bool(CLIP_RE.search(text))

    # "Free S&H on $35+" 같은 무료배송 조건 금액은 가격이 아니니 지운다
    SHIP = re.compile(r"(?:free\s*(?:s&h|shipping|ship)|shipping|s&h|orders?|spend)[^$]{0,25}\$\s?\d+(?:\.\d+)?\+?|\$\s?\d+(?:\.\d+)?\+", re.I)
    title_p = SHIP.sub(" ", title)
    text = SHIP.sub(" ", text)
    prices = [money(p) for p in PRICE_RE.findall(title_p)]
    price = prices[0] if prices else None
    orig_m = ORIG_RE.search(text)
    orig = money(orig_m.group(1)) if orig_m else (max(prices) if len(prices) > 1 and max(prices) > (price or 0) else None)
    pct = round((1 - price / orig) * 100) if price and orig and orig > price else None
    pct_m = re.search(r"(\d{1,2})%\s*off", text, re.I)
    if pct is None and pct_m:
        pct = int(pct_m.group(1))

    # 피드에 들어 있는 상품 사진 (아마존 이미지가 안 뜰 때 대체용)
    image = None
    for tag in ("{http://search.yahoo.com/mrss/}content", "{http://search.yahoo.com/mrss/}thumbnail", "enclosure"):
        el = item.find(tag)
        if el is not None and el.get("url", "").startswith("http"):
            image = el.get("url")
            break
    if not image:
        m = re.search(r"<img[^>]+src=[\"']([^\"']+)", html.unescape(desc_html))
        if m and m.group(1).startswith("http"):
            image = m.group(1)

    clean = re.sub(r"\s*(?:at|@|on)\s*Amazon.*$", "", title, flags=re.I)
    clean = re.sub(r"\s+(?:Only|Just|As Low As|Under|from)\s+\$.*$", "", clean, flags=re.I)
    clean = re.sub(r"\s+(?:\$\s?[\d,.]+|\d+(?:\.\d+)?%\s*off|w/\s|\+\s*Free).*$", "", clean, flags=re.I)
    clean = re.sub(r"^(?:Select Accounts|PRIME|AMAZON)\s*:?\s*(?:with code \S+\s*)?", "", clean, flags=re.I)
    clean = re.sub(r"[\s–—\-,:]+$", "", clean)
    d = base_deal(source, item, asin, clean, price, orig, pct, code, clip, image)
    d["sns"] = bool(re.search(r"S&S|subscribe\s*(?:&|and)\s*save", html.unescape(title + " " + text), re.I))  # 정기배송 할인
    return d


def base_deal(source, item, asin, title, price, orig, pct, code, clip, image):
    try:
        ts = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(timezone.utc).timestamp()
    except Exception:
        ts = time.time()
    return {
        "asin": asin,
        "title": title.strip()[:160],
        "price": price,
        "original": orig,
        "discount": pct,
        "code": code,
        "clip": clip,
        "source": source,
        "posted": int(ts),
        "url": f"https://www.amazon.com/dp/{asin}?tag={TAG}",
        "image": image,
    }


PREFETCH = {}


def load_prefetch():
    folder = os.path.join(os.path.dirname(__file__), "..", "data", "pages")
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            if f.endswith(".json"):
                try:
                    PREFETCH.update(json.load(open(os.path.join(folder, f), encoding="utf-8")))
                except Exception:
                    pass
    LOG.append(f"나눠서 확인한 상품 페이지: {len(PREFETCH)}개")


def amazon_page(asin):
    """아마존 상품 페이지에서 제목, 사진, 가격을 읽어 본다. 막히면 빈 값."""
    info = {}
    try:
        req = urllib.request.Request(f"https://www.amazon.com/dp/{asin}",
                                     headers={"User-Agent": BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"})
        with urllib.request.urlopen(req, timeout=20) as r:
            page = r.read().decode("utf-8", "ignore")
    except Exception as e:
        print(f"{asin} 페이지 읽기 실패: {e}", file=sys.stderr)
        info["blocked"] = True
        return info
    m = re.search(r'id="productTitle"[^>]*>\s*([^<]+)', page)
    if m:
        info["title"] = html.unescape(m.group(1)).strip()[:160]
    m = re.search(r'"hiRes":"(https://[^"]+)"', page) or re.search(r'id="landingImage"[^>]+src="(https://[^"]+)"', page) \
        or re.search(r'<meta property="og:image" content="(https://[^"]+)"', page)
    if m:
        info["image"] = m.group(1)
    def after(anchor, span=900):
        i = page.find(anchor)
        if i < 0:
            return None
        m = re.search(r'class="a-offscreen">\$([\d,]+\.\d{2})<', page[i:i + span])
        return money(m.group(1)) if m else None
    info["price"] = after("priceToPay") or after('id="corePrice_feature_div"', 3000) or after('id="corePriceDisplay_desktop_feature_div"', 3000)
    if not info["price"]:
        m = re.search(r'"priceAmount":([\d.]+)', page)
        info["price"] = float(m.group(1)) if m else None
    i = page.find("basisPrice")
    if i >= 0:
        info["list_price"] = after("basisPrice", 900)
        ctx = page[max(0, i - 1500):i + 400]
        info["list_kind"] = "typical" if "Typical price" in ctx or "Typical:" in ctx else "list"
    m = re.search(r'id="bylineInfo"[^>]*>\s*(?:Visit the |Brand: )?([^<]{1,60}?)(?: Store)?\s*<', page)
    if m:
        info["brand"] = html.unescape(m.group(1)).strip()
    rel = []
    for a in re.findall(r'/dp/([A-Z0-9]{10})', page):
        if a != asin and a not in rel:
            rel.append(a)
    info["related"] = rel[:15]
    if re.search(r"Korea, Republic of|Made in Korea|Country of Origin[^<]{0,80}Korea|K-?Beauty", page, re.I):
        info["korea"] = True
    if "Currently unavailable" in page and not info["price"]:
        info["unavailable"] = True
    m = re.search(r'([0-5]\.\d) out of 5 stars', page)
    if m:
        info["rating"] = float(m.group(1))
    m = re.search(r'id="acrCustomerReviewText"[^>]*>\s*\(?([\d,.]+)\s*([Kk])?', page) or \
        re.search(r'([\d,]+) (?:global )?ratings', page)
    if m:
        n = float(m.group(1).replace(",", ""))
        if len(m.groups()) > 1 and m.group(2):
            n *= 1000
        info["reviews"] = int(n)
    if "captcha" in page.lower() and not info.get("title"):
        info["blocked"] = True
    return info


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def resolve(url):
    """amzn.to, a.co, link.amazon 같은 짧은 링크를 따라가서 실제 주소를 찾는다 (이동 주소만 읽고 아마존 페이지는 안 엶)."""
    if "amzn.to" not in url and "a.co/" not in url and "link.amazon" not in url:
        return url
    seen = [url]
    opener = urllib.request.build_opener(_NoRedirect)
    cur = url
    for _ in range(6):
        try:
            r = opener.open(urllib.request.Request(cur, headers={"User-Agent": BROWSER_UA}), timeout=20)
            body = r.read(200000).decode("utf-8", "ignore")
            m = re.search(r'(?:url=|href=|location\.(?:href|replace)\(?\s*=?\s*)["\']?(https?://[^"\'<> ]+)', body, re.I)
            if m and m.group(1) not in seen:
                cur = html.unescape(m.group(1))
                seen.append(cur)
                continue
            seen.append(body[:5000])
            break
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            if loc and 300 <= e.code < 400:
                cur = urllib.parse.urljoin(cur, loc)
                seen.append(cur)
                if find_asin(cur):
                    break
                continue
            break
        except Exception as e:
            seen.append(f"error {e}")
            break
    LOG.append(f"짧은 링크 {url} → {seen[-1][:120]}")
    return " ".join(seen)

def my_deals(old):
    """data/my-deals.txt 에 적은 내 추천 딜(미쿡집 PICK)을 읽는다."""
    out = []
    if not os.path.exists(MY_DEALS):
        return out
    for n, line in enumerate(open(MY_DEALS, encoding="utf-8")):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        asin = find_asin(resolve(parts[0]))
        if not asin:
            LOG.append(f"[PICK] 아마존 상품 링크를 못 찾음: {parts[0]}")
            continue
        info = amazon_page(asin)
        prev = old.get(asin, {})
        out.append({
            "asin": asin,
            "title": info.get("title") or (prev.get("title") if not (prev.get("title") or "").startswith("Amazon ") else None) or (parts[2] if len(parts) > 2 and parts[2] else f"Amazon {asin}"),
            "cat": prev.get("cat") or ("beauty" if len(parts) > 2 and re.search(r"글로스|밤|립|크림|세럼|토너|선크림|파운데이션|프라이머", parts[2]) else None),
            "title_ko": (prev.get("title_ko") if prev.get("title") == info.get("title") else None) or (parts[2] if len(parts) > 2 and parts[2] else None),
            "note": parts[2] if len(parts) > 2 else "",
            "price": info.get("price"),
            "original": None,
            "discount": None,
            "code": parts[1] if len(parts) > 1 and parts[1] else None,
            "clip": False,
            "source": "미쿡집 PICK",
            "pick": True,
            "good": True,
            # 아마존에서 상품 정보를 아직 못 읽었고 이름도 안 적었으면 깨진 카드가 보이지 않게 숨긴다
            "ok": bool(info.get("title") or prev.get("title", "").strip() and not prev.get("title", "").startswith("Amazon ")
                       or (len(parts) > 2 and parts[2])),
            "why": "" if (info.get("title") or (len(parts) > 2 and parts[2])) else "PICK 상품 정보 확인 대기",
            "amz_price": info.get("price"),
            "price_at": int(time.time()),
            "order": n,
            "posted": int(time.time()),
            "url": f"https://www.amazon.com/dp/{asin}?tag={TAG}",
            "image": info.get("image") or (parts[4] if len(parts) > 4 and parts[4].startswith("http") else None) or prev.get("image"),
        })
        # 직접 적은 가격(정가/할인가)과 사진 주소가 있으면 그걸 쓴다: 링크 | 코드 | 이름 | 정가/할인가 | 사진주소
        if len(parts) > 3 and parts[3]:
            nums = [money(x) for x in re.findall(r"[\d,]+(?:\.\d+)?", parts[3])]
            if len(nums) >= 2 and nums[1] < nums[0]:
                out[-1].update({"original": nums[0], "price": nums[1], "discount": round((1 - nums[1] / nums[0]) * 100), "kind": "list"})
            elif nums:
                out[-1]["price"] = nums[0]
    LOG.append(f"[PICK] 내 추천 딜 {len(out)}개")
    return out



INSTA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "insta-items.txt")
WATCH_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "watch-items.txt")
WATCH_CATS = {"뷰티": "beauty", "식품": "food", "간식": "food", "패션": "fashion", "생활": "living", "디지털": "digital",
              "beauty": "beauty", "food": "food", "fashion": "fashion", "living": "living", "digital": "digital"}


# 사이트 관리자 화면에서 추가한 "지켜볼 상품"은 Firebase(Firestore)에 저장돼요. 읽기는 공개라서 키 없이 읽을 수 있어요.
FIRESTORE_LIST = ("https://firestore.googleapis.com/v1/projects/mikookzip-hotdeal/databases/(default)/documents/watchItems"
                  "?pageSize=300&key=AIzaSyApdMlKQL1UFscdVebx06qo6qyIQS0fuMw")


def firestore_watch_lines():
    try:
        req = urllib.request.Request(FIRESTORE_LIST, headers={"User-Agent": "mikookzip-collector"})
        with urllib.request.urlopen(req, timeout=20) as r:
            docs = json.loads(r.read().decode("utf-8")).get("documents", [])
    except Exception as e:
        LOG.append(f"[지켜보는 상품] 사이트 목록을 못 읽음: {e}")
        return []
    lines = []
    for doc in docs:
        f = {k: (v.get("stringValue") or "") for k, v in doc.get("fields", {}).items()}
        if f.get("link"):
            lines.append(" | ".join([f["link"].replace("|", " "), f.get("name", "").replace("|", " "), f.get("cat", "")]))
    LOG.append(f"[지켜보는 상품] 사이트에서 추가한 상품 {len(lines)}개")
    return lines


def watch_deals(old):
    """직접 골라 둔 상품을 계속 지켜보다가, 할인할 때만 일반 핫딜로 보여준다."""
    return insta_deals(old, path=WATCH_FILE, insta=False, extra=firestore_watch_lines())


def insta_deals(old, path=INSTA_FILE, insta=True, extra=()):
    """인스타에 소개한 상품 중 지금 아마존에서 할인 중인 것만 맨 위에 올린다."""
    out = []
    lines = (list(open(path, encoding="utf-8")) if os.path.exists(path) else []) + list(extra)
    now = time.time()
    seen = set()
    for n, line in enumerate(lines):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        key = "short:" + parts[0]
        asin = parts[0].upper() if re.fullmatch(r"B0[0-9A-Za-z]{8}", parts[0]) else (LINK_ASIN.get(key) or find_asin(resolve(parts[0])))
        LINK_ASIN[key] = asin or ""
        if not asin or asin in seen:
            continue
        seen.add(asin)
        prev = dict(old.get(asin, {}))
        info = {}
        if now - (prev.get("checked_at") or 0) > 4 * 3600:
            info = amazon_page(asin)
            if info.get("blocked") and not prev.get("checked_at"):
                time.sleep(3)
                info = amazon_page(asin)
            if not info.get("blocked"):
                prev.update({"checked_at": int(now), "amz_price": info.get("price"), "list_price": info.get("list_price"),
                             "list_kind": info.get("list_kind"), "rating": info.get("rating"), "reviews": info.get("reviews")})
                if info.get("title"):
                    prev["title"] = info["title"]
                if info.get("image"):
                    prev["image"] = info["image"]
        price, orig = prev.get("amz_price"), prev.get("list_price")
        pct = round((1 - price / orig) * 100) if price and orig and orig > price else 0
        name = parts[1] if len(parts) > 1 and parts[1] else ""
        cat = WATCH_CATS.get((parts[2] if len(parts) > 2 else "").strip().lower()) or prev.get("cat")
        out.append({
            "asin": asin, "title": prev.get("title") or name or f"Amazon {asin}", "title_ko": name or prev.get("title_ko"),
            "cat": cat, "good": True, "price": price if pct else None, "original": orig if pct else None,
            "discount": pct or None, "kind": prev.get("list_kind") or "list", "code": None, "clip": False,
            "source": "미쿡집 인스타템" if insta else "미쿡집 추천", "pick": insta, "insta": insta, "order": (100 + n) if insta else None,
            "own_name": bool(name), "mine": True, "ok": pct >= 5,
            "why": "" if pct >= 5 else ("지금은 할인 아님" if prev.get("checked_at") else "확인 대기"), "checked_at": prev.get("checked_at"), "price_at": prev.get("checked_at"),
            "posted": int(now), "image": prev.get("image"), "rating": prev.get("rating"), "reviews": prev.get("reviews"),
            "amz_price": prev.get("amz_price"), "list_price": prev.get("list_price"), "list_kind": prev.get("list_kind"),
            "url": f"https://www.amazon.com/dp/{asin}?tag={TAG}",
        })
    LOG.append(f"[{'인스타템' if insta else '지켜보는 상품'}] {len(out)}개 중 지금 할인 중 {sum(1 for d in out if d['ok'])}개")
    return out

BAD_EXAMPLES = []
GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]


CATS = ["kbeauty", "beauty", "food", "fashion", "living", "etc"]
KEYWORDS = {
    "kbeauty": "|".join(re.escape(b) for b in amazon_search.KBEAUTY_BRANDS) + r"|korean (?:skin|beauty|sunscreen|toner|mask)|k-beauty",
    "beauty": r"skin|serum|toner|sunscreen|spf|moistur|cleanser|lotion|makeup|lipstick|mascara|eyeliner|foundation|nail|hair|shampoo|conditioner|perfume|fragrance|beauty|mask|cream|balm|razor|shaver|tallow",
    "food": r"snack|candy|chocolate|coffee|tea\b|protein|gummies|vitamin|supplement|drink|soda|cookie|chips|jerky|cheese|sauce|seasoning|cereal|nuts|grocery|water|juice|powerade|keebler",
    "fashion": r"women's|men's|dress|shirt|pants|jacket|hoodie|sweater|pullover|leggings|jeans|shoe|sneaker|boot|sock|gloves|hat|bag|wallet|jewelry|bracelet|necklace|earring|belt|pajama|bikini|swimsuit|sweatpants|skirt|coat|vest",
    "living": r"kitchen|cookware|pan|knife|towel|bath|rug|bedding|sheet|pillow|blanket|comforter|mattress|storage|organizer|cleaning|vacuum|mop|lamp|light|curtain|frame|candle|furniture|charcuterie|cheese board|serving (?:board|tray)|cutting board|sofa|chair|shelf|basket|trash|laundry|christmas|decor|wreath|garland|plant|garden",
}


# 직접 엄선해서 올리는 딜 블로그와 잘 알려진 브랜드는 AI 판정 전에도 먼저 보여준다
TRUSTED_SOURCES = {"Hip2Save", "9to5Toys", "KrazyCouponLady", "MojoSavings", "TheSavvyCouple", "미쿡집 PICK"}
KNOWN_BRAND = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in amazon_search.KBEAUTY_BRANDS + [
    "e.l.f.", "elf", "l'oreal", "maybelline", "nyx", "cerave", "la roche-posay", "neutrogena", "olaplex", "k18",
    "summer fridays", "sol de janeiro", "drunk elephant", "the ordinary", "tree hut", "mielle", "revlon", "dyson",
    "stanley", "owala", "yeti", "smirly", "chefman", "hydro flask", "ninja", "shark", "cosori", "keurig", "nespresso", "le creuset",
    "kitchenaid", "vitamix", "levoit", "bissell", "roborock", "lodge", "pyrex", "oxo", "simplehuman", "brita",
    "gap", "levi's", "ugg", "crocs", "new balance", "adidas", "nike", "carhartt", "columbia", "the north face",
    "calvin klein", "tommy hilfiger", "champion", "free people", "birkenstock", "hoka", "crz yoga",
    "amazon essentials", "hanes", "lululemon", "alo", "abercrombie", "aerie", "skims", "spanx", "steve madden", "dr. martens",
    "converse", "vans", "puma", "under armour", "lands' end", "j.crew", "madewell", "old navy", "banana republic",
    "jack link's", "chick-fil-a", "takis", "cheez-it", "goldfish", "pringles", "oreo", "reese's", "hershey's",
    "lindt", "ghirardelli", "starbucks", "liquid i.v.", "celsius", "olipop", "poppi", "kind", "premier protein",
    "fairlife", "nongshim", "bibigo", "buldak", "haribo", "nutella", "kirkland", "trader joe's",
    # 생활 유명 브랜드
    "tide", "gain", "downy", "dawn", "cascade", "bounty", "charmin", "clorox", "lysol", "febreze", "swiffer",
    "method", "mrs. meyer's", "scrub daddy", "the pink stuff", "ziploc", "glad", "hefty", "rubbermaid",
    "cuisinart", "hamilton beach", "instant pot", "keurig", "bedsure", "brooklinen", "casper", "tempur-pedic",
    "colgate", "crest", "oral-b", "philips", "dove", "olay", "aveeno", "cetaphil", "gillette", "venus",
    "duracell", "energizer", "pampers", "huggies", "purina", "greenies", "kong", "blue buffalo", "temptations",
    "amazon basics", "lego", "crayola", "yankee candle", "bath & body works", "dyson", "irobot", "roomba",
]) + r")\b", re.I)


# 디지털은 요즘 핫한 기기만 (에어팟, 킨들 등)
DIGITAL_HOT = re.compile(r"airpods|apple watch|\bipad\b|macbook|airtag|apple pencil|magsafe|kindle|echo (?:dot|show|pop|spot)|fire tv|"
                         r"anker|instax|fujifilm|\bbose\b|\bjbl\b|sony (?:wh|wf|ult)|\bbeats\b|nintendo switch|playstation|\bps5\b|"
                         r"garmin|fitbit|galaxy (?:buds|watch|tab)|oura|meta quest|\bdji\b|gopro|marshall|sonos|ultimate ears|"
                         r"kindle scribe|apple tv|homepod|nespresso", re.I)


def guess_cat(title):
    t = title.lower()
    for c, rx in KEYWORDS.items():
        if re.search(rx, t):
            return c
    return "etc"


def gemini(prompt):
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"responseMimeType": "application/json"}}).encode()
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
                                                                   "x-goog-api-key": GEMINI_KEY})
            with urllib.request.urlopen(req, timeout=45) as r:
                out = json.loads(r.read())
            return json.loads(out["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            LOG.append(f"번역 실패 ({model}): {str(e)[:100]}")
            if "429" in str(e):  # 무료 사용량 초과면 이번 실행은 번역 그만
                return "quota"
            time.sleep(8)  # 구글 서버가 바쁠 때(503) 잠깐 쉬고 다시
    return None


GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]


def translate_titles(deals):
    """제목을 한국어로 번역하고 카테고리를 붙인다. 키가 없거나 실패하면 단어로 분류만 한다."""
    for d in deals:
        if not d.get("cat"):
            d["cat_guess"] = guess_cat(d["title"])
    todo = [d for d in deals if not d.get("title_ko") or not d.get("cat") or "good" not in d or d.get("rejudge")]
    def _cand(d):  # 가격 정보가 있어서 실제로 사이트에 올라갈 수 있는 상품부터
        has_price = bool(d.get("price")) or bool(d.get("feed_price") and (d.get("feed_orig") or d.get("feed_pct")))
        return (not d.get("ok"), not has_price, d.get("cat_guess") == "etc")
    todo.sort(key=_cand)
    t0 = time.time()
    if not GEMINI_KEY:
        LOG.append("번역: GEMINI_API_KEY 없음")
        return
    done = 0
    for i in range(0, min(len(todo), 1200), 80):
        if time.time() - t0 > 4 * 60 or time.time() - RUN_START > 17 * 60:  # 번역은 최대 4분, 전체 17분 넘으면 멈춤
            break
        chunk = todo[i:i + 80]
        prompt = ("아마존 상품 딜 제목 목록이야. 각각에 대해 {\"ko\": 한국어 상품명, \"cat\": 카테고리, \"good\": true/false} 객체를 만들어서 "
                  "입력과 같은 순서, 같은 개수의 JSON 배열로만 답해.\n"
                  "ko 규칙: 한국 쇼핑몰 상품명처럼 자연스럽고 짧게, 브랜드명은 영어 그대로, 수량과 용량은 숫자로 남겨.\n"
                  "cat은 다음 중 하나: kbeauty(한국 브랜드 화장품. COSRX, 메디큐브, 아비브, 달바, 아누아, 조선미녀 등), beauty(그 밖의 화장품, 스킨케어, 헤어, 향수, 미용기기. e.l.f., L'Oreal, CeraVe, Maybelline 등), food(식품, 음료, 영양제), "
                  "good 규칙: 아주 엄격하게 골라. 미국에 사는 20~30대 한국 여성이 인스타에서 보고 바로 사고 싶어할 상품만 true.\n"
                  "- true: 미국이나 한국에서 이름이 잘 알려진 브랜드의 인기 상품 (예: Stanley, Owala, Dyson, Ninja, e.l.f., L'Oreal, CeraVe, COSRX, 메디큐브, 아누아, Gap, UGG, Levi's, Jack Link's, Chick-fil-A).\n"
                  "- false: 알리익스프레스나 테무에 있을 법한 이름 모를 중국산 브랜드(알파벳을 아무렇게나 붙인 브랜드 포함), 저가 잡동사니, 촌스러운 디자인, "
                  "피부에 자극적일 수 있는 거친 각질 제거 도구나 스크럽 타월, 공구, 자동차·산업 용품, 의료기기, 교체 부품, 너무 평범한 생필품.\n"
                  "- 처음 보는 브랜드라도 별점 4.5 이상이고 리뷰 1,000개 이상이면 true. 단 알리·테무식 중국 무명 셀러 브랜드는 별점이 높아도 false.\n"
                  "- 아마존에서만 파는 중국계 셀러 브랜드(예: upsimples, 그리고 알파벳을 이어 붙인 브랜드)는 리뷰가 수만 개여도 false.\n"
                  + ("- 사이트 주인이 직접 뺀 상품들이야. 이런 느낌이면 false: " + json.dumps(BAD_EXAMPLES[-25:], ensure_ascii=False) + "\n" if BAD_EXAMPLES else "") +
                  "- 애매하면 false.\n"
                  "입력은 [제목, 브랜드, 별점, 리뷰 수] 목록이야.\n"
                  "fashion(옷, 신발, 가방, 액세서리), living(주방, 욕실, 침구, 수납, 청소, 인테리어, 장식, 생활가전), digital(에어팟, 킨들, 아이패드, 애플워치, 앤커, 인스탁스, 보스, JBL 같은 인기 전자기기), etc(공구, 자동차 부품, 전문 장비, 책, 영화, 장난감, 컴퓨터 부품, 그 외).\n"
                  + json.dumps([[d["title"], d.get("brand") or "", d.get("rating"), d.get("reviews")] for d in chunk], ensure_ascii=False))
        arr = gemini(prompt)
        if arr == "quota":
            break
        if isinstance(arr, list) and len(arr) == len(chunk):
            for d, t in zip(chunk, arr):
                if isinstance(t, dict):
                    if t.get("ko") and not d.get("pick") and not d.get("own_name"):
                        d["title_ko"] = str(t["ko"])[:160]
                    if t.get("cat") in CATS and (not d.get("cat") or d.get("cat") == "beauty_any"):
                        d["cat"] = t["cat"]
                    if isinstance(t.get("good"), bool):
                        d["good"] = t["good"]
                        d.pop("rejudge", None)
            done += len(chunk)
        time.sleep(5)  # 무료 사용량 제한을 넘지 않게 천천히
    LOG.append(f"번역/분류: {done}개")


def main():
    now = time.time()
    old = {}
    if os.path.exists(OUT):
        try:
            for d in json.load(open(OUT, encoding="utf-8")).get("deals", []):
                old[d["asin"]] = d
        except Exception:
            pass

    try:
        st0 = json.load(open(STATE_FILE, encoding="utf-8"))
    except Exception:
        st0 = {}
    rp = st0.get("feed_pos", 0) % max(1, len(ROTATE_FEEDS))
    pick = [ROTATE_FEEDS[(rp + i) % len(ROTATE_FEEDS)] for i in range(min(30, len(ROTATE_FEEDS)))]
    st0["feed_pos"] = (rp + len(pick)) % max(1, len(ROTATE_FEEDS))
    json.dump(st0, open(STATE_FILE, "w", encoding="utf-8"))
    found = {}
    for source, url in FEEDS + pick:
        if time.time() - RUN_START > 6 * 60:
            LOG.append("피드 읽기 시간 초과로 나머지는 다음 실행에")
            break
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            print(f"[{source}] 피드 실패: {e}", file=sys.stderr)
            LOG.append(f"[{source}] 피드 실패: {e}")
            continue  # 피드 하나가 막혀도 나머지는 계속
        n = 0
        items = list(root.iter("item"))
        for e in root.iter(ATOM + "entry"):  # Reddit 같은 Atom 피드를 RSS 모양으로 바꾼다
            it = ET.Element("item")
            ET.SubElement(it, "title").text = e.findtext(ATOM + "title") or ""
            l = e.find(ATOM + "link")
            ET.SubElement(it, "link").text = l.get("href") if l is not None else ""
            ET.SubElement(it, "description").text = e.findtext(ATOM + "content") or ""
            up = e.findtext(ATOM + "updated") or ""
            try:
                ET.SubElement(it, "pubDate").text = datetime.fromisoformat(up).strftime("%a, %d %b %Y %H:%M:%S +0000")
            except Exception:
                pass
            items.append(it)
        LOG.append(f"[{source}] 글 {len(items)}개")
        for item in items:
            d = parse_item(source, item)
            if not d:
                continue
            prev = found.get(d["asin"])
            if prev:  # 같은 ASIN은 카드 하나로 합친다
                prev["code"] = prev["code"] or d["code"]
                prev["clip"] = prev["clip"] or d["clip"]
                prev["discount"] = prev["discount"] or d["discount"]
                prev["image"] = prev.get("image") or d["image"]
                continue
            if d["asin"] in old and old[d["asin"]].get("title_ko") and old[d["asin"]]["title"] == d["title"]:
                d["title_ko"] = old[d["asin"]]["title_ko"]
            found[d["asin"]] = d
            n += 1
        print(f"[{source}] 아마존 딜 {n}개")
        LOG.append(f"[{source}] 아마존 딜 {n}개 ({url[:60]})")

    # 이전 딜 중 아직 24시간 안 된 것은 유지 (PICK은 파일에서 매번 새로 읽음)
    def alive(d):
        age = now - d.get("posted", 0)
        return age < 2 * 86400 or (d.get("code") and age < CODE_DAYS * 86400)

    for asin, d in old.items():
        if asin not in found and not d.get("pick") and alive(d):
            found[asin] = d

    deals = [d for d in found.values() if alive(d)]
    deals.sort(key=lambda d: d["posted"], reverse=True)
    deals = deals[:MAX_DEALS]
    # 아마존에서 카테고리별 인기 브랜드와 뜨는 키워드로 직접 검색해서 할인 상품을 모은다
    try:
        state = json.load(open(STATE_FILE, encoding="utf-8"))
    except Exception:
        state = {}
    load_prefetch()
    amazon_search.discover_charts(state, LOG)
    json.dump(state, open(STATE_FILE, "w", encoding="utf-8"))

    # 빼기로 한 상품 (data/blocklist.txt)
    try:
        block = {find_asin("amazon.com/dp/" + l.strip()) or find_asin(l) for l in open(BLOCK_FILE, encoding="utf-8")
                 if l.strip() and not l.startswith("#")}
    except Exception:
        block = set()
    bad = state.setdefault("bad_examples", [])
    for d in deals:  # 빼기로 한 상품은 AI가 참고할 "이런 건 빼" 예시로 기억해 둔다
        if d["asin"] in block and d.get("title") and d["title"][:80] not in bad:
            bad.append(d["title"][:80])
    state["bad_examples"] = bad[-40:]
    BAD_EXAMPLES[:] = state["bad_examples"]
    deals = [d for d in deals if d["asin"] not in block]

    # 이전에 확인해 둔 정보 이어받기
    for d in deals:
        o = old.get(d["asin"], {})
        for k in ("rating", "reviews", "checked_at", "amz_price", "list_price", "list_kind", "amz_image", "cat",
                  "title_ko", "feed_price", "feed_pct", "feed_orig", "brand", "good", "ok", "sns"):
            if o.get(k) is not None and d.get(k) is None and (k != "title_ko" or o.get("title") == d["title"]):
                d[k] = o[k]
        d.setdefault("feed_price", d.get("price"))
        d.setdefault("feed_pct", d.get("discount"))
        d.setdefault("feed_orig", d.get("original"))

    # 아마존 상품 페이지에서 지금 가격, 정가, 별점, 리뷰 수, 큰 사진을 확인한다 (하루에 한 번씩 다시 확인)
    t0, got = time.time(), 0
    by_asin = {d["asin"]: d for d in deals}
    watch = state.get("watch", {})
    for a, w in watch.items():  # 감시 목록 상품도 확인 대상에 넣는다 (8시간마다)
        if a not in by_asin and a not in block and now - w.get("checked", 0) > 8 * 3600:
            d = {"asin": a, "title": "", "code": None, "clip": False, "source": "Amazon", "watch": True,
                 "cat": w.get("cat"), "posted": int(now), "url": f"https://www.amazon.com/dp/{a}?tag={TAG}"}
            deals.append(d)
            by_asin[a] = d
    def _due(d):  # 사이트에 보이는 딜은 2시간마다 가격을 다시 확인해서 바뀐 가격을 반영한다
        age = now - (d.get("checked_at") or 0)
        if d.get("ok"):
            return age > 2 * 3600
        return age > (8 if d.get("watch") else 20) * 3600
    # 내 PICK·인스타템·지켜보는 상품을 먼저 확인한다 (아마존이 막기 전에 확인 기회를 먼저 쓰도록)
    picks = my_deals(old)
    picks += [d for d in insta_deals(old) if d["asin"] not in {p["asin"] for p in picks}]
    picks += [d for d in watch_deals(old) if d["asin"] not in {p["asin"] for p in picks}]
    todo = sorted([d for d in deals if _due(d)],
                  key=lambda d: (not d.get("ok"), not KNOWN_BRAND.search(d.get("title") or ""), d["asin"] not in PREFETCH, bool(d.get("watch")), d.get("cat") not in ("beauty_any", "kbeauty"), d.get("checked_at") or 0))[:2500]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=6) as ex:  # 여러 상품을 동시에 확인해서 빨리 끝낸다
        pre = [d for d in todo if d["asin"] in PREFETCH]
        rest = [d for d in todo if d["asin"] not in PREFETCH][:150]
        results = [(d, PREFETCH[d["asin"]]) for d in pre] + list(ex.map(lambda d: (d, amazon_page(d["asin"])), rest))
    for d, info in results:
        if info.get("blocked"):
            continue
        got += 1
        d["checked_at"] = int(now)
        if d.get("watch"):
            watch.get(d["asin"], {})["checked"] = int(now)
            if info.get("title"):
                if d.get("title") and d["title"] != info["title"]:
                    d.pop("title_ko", None)
                d["title"] = info["title"]
        d["rating"], d["reviews"] = info.get("rating"), info.get("reviews")
        d["amz_price"], d["list_price"], d["list_kind"] = info.get("price"), info.get("list_price"), info.get("list_kind")
        if info.get("brand"):
            d["brand"] = info["brand"]
        if info.get("image"):
            d["amz_image"] = info["image"]
        # 같이 본 상품도 감시 목록에 넣어서 인기 상품을 넓혀 간다 (K뷰티는 같은 K뷰티를 따라가도록)
        if len(watch) < 6000 and (d.get("cat") in ("kbeauty", "beauty", "beauty_any") or d.get("watch")):
            src_cat = d.get("cat")
            for a in info.get("related", [])[:12]:
                if a not in watch and a not in by_asin:
                    watch[a] = {"cat": "beauty_any" if src_cat in ("kbeauty", "beauty_any", "beauty") else None,
                                "q": "related:" + d["asin"], "checked": 0}
        if d.get("cat") == "beauty_any":  # 뷰티 차트 상품은 한국 브랜드일 때만 K뷰티로
            kbx = re.compile(KEYWORDS["kbeauty"], re.I)
            d["cat"] = "kbeauty" if info.get("korea") or kbx.search(info.get("title") or "") else "beauty"
    LOG.append(f"아마존 확인: {got}개 ({int(time.time() - t0)}초), 남은 것 {max(0, len(todo) - got)}개")

    # 가격 정하기: 정가(할인 전)와 할인 적용가를 둘 다 정확히 보여준다
    for d in deals:
        d["ok"], d["why"] = False, ""
        d.pop("price_basis", None)
        if d.get("amz_image"):
            d["image"] = d["amz_image"]
        amz = d.get("amz_price")
        if (not d.get("checked_at") or not amz) and not d.get("watch"):
            # 아마존 확인 전이면 딜 글에 적힌 가격(정가, 할인가)을 그대로 쓴다. 글 올라온 시각 기준.
            fp, fo = d.get("feed_price"), d.get("feed_orig")
            if fp and not fo and d.get("feed_pct") and 5 <= d["feed_pct"] <= 70:
                fo = round(fp / (1 - d["feed_pct"] / 100), 2)  # "40% off" 처럼 할인율만 적힌 글은 정가를 거꾸로 계산
            if False and fp and not fo and d.get("sns") is False and not d.get("code"):  # 딜 가격 표시는 끔 (할인 확인된 것만)
                # 원래 가격은 안 적혀 있지만 딜로 올라온 가격 (정기배송 할인은 제외) → "딜 가격"으로 표시
                if d.get("rating") is not None and (d["rating"] < 4.0 or (d.get("reviews") or 0) < 50):
                    d["why"] = "별점 4.0 미만 또는 리뷰 50개 미만"
                    continue
                d.update({"price": fp, "original": None, "discount": None, "kind": "deal", "ok": True,
                          "price_basis": "post", "price_at": d["posted"]})
                continue
            if not fp or not fo or fp >= fo:
                d["why"] = "딜 글에 정가/할인가 없음" if not d.get("sns") else "정기배송 할인이라 제외"
                continue
            orig, final = fo, fp
            d["kind"] = "list"
            d["price_basis"] = "post"
        elif not d.get("checked_at"):
            d["why"] = "아직 확인 전"
            continue
        elif not amz:
            d["why"] = "아마존 가격 없음"
            continue
        elif d.get("code"):
            orig = amz  # 코드는 지금 아마존 가격에 적용되니까 지금 가격이 할인 전 가격
            fp, fpct = d.get("feed_price"), d.get("feed_pct")
            if fp and fp < amz:
                final = fp
            elif fpct and 0 < fpct < 100:
                final = round(amz * (1 - fpct / 100), 2)
            else:
                d["why"] = "코드 할인 금액 모름"
                continue
            d["kind"] = "code"
        else:
            orig = d.get("list_price")
            final = amz
            d["kind"] = d.get("list_kind") or "list"
        if not orig or not final or final >= orig:
            d["why"] = "할인 없음"
            continue
        pct = round((1 - final / orig) * 100)
        d["price"], d["original"], d["discount"] = final, orig, pct
        if pct < 10:
            d["why"] = "할인 작음"
            continue
        if pct > 95:
            d["why"] = "할인율 과장 의심 (70% 초과)"
            continue
        if not d.get("code") and d["kind"] == "list" and pct > 50 and (d.get("reviews") or 0) < 50:
            d["why"] = "정가 부풀리기 의심"
            continue
        if d.get("rating") is not None and (d["rating"] < 4.0 or (d.get("reviews") or 0) < 50):
            d["why"] = "별점 4.0 미만 또는 리뷰 50개 미만"
            continue
        d["ok"] = True
        d["price_at"] = d["posted"] if d.get("price_basis") == "post" else d["checked_at"]
        if d.get("watch"):
            d["posted"] = d["checked_at"]
    deals = [d for d in deals if not d.get("watch") or (d.get("ok") and d.get("title"))]
    json.dump(state, open(STATE_FILE, "w", encoding="utf-8"))

    pick_asins = {p["asin"] for p in picks}
    deals = picks + [d for d in deals if d["asin"] not in pick_asins]
    translate_titles(deals)
    kb = re.compile(KEYWORDS["kbeauty"], re.I)
    for d in deals:
        c = d.get("cat") or d.get("cat_guess")
        if d.get("pick") or d.get("mine") or not d.get("ok"):
            continue
        if c == "beauty_any":
            c = "beauty"
        if DIGITAL_HOT.search(d.get("title") or "") and c in (None, "etc", "digital", "living") and not re.search(r"nespresso", d.get("title") or "", re.I):
            d["cat"] = c = "digital"
        if c == "digital" and not DIGITAL_HOT.search(d.get("title") or ""):
            d["ok"], d["why"] = False, "핫하지 않은 전자기기"
            continue
        if c not in ("kbeauty", "beauty", "food", "fashion", "living", "digital"):
            d["ok"], d["why"] = False, "카테고리 제외"  # 공구, 책, 자동차 부품 같은 건 뺀다
        elif d.get("good") is False:
            d["ok"], d["why"] = False, "구린 상품 (AI 판정)"
        elif "good" not in d and not (d.get("source") in TRUSTED_SOURCES or KNOWN_BRAND.search(d.get("title") or "")):
            d["ok"], d["why"] = False, "AI 판정 대기"
        elif re.fullmatch(r"[A-Z]{4,9}", d.get("brand") or "") and not re.search(r"[AEIOU].*[AEIOU]", d.get("brand") or ""):
            d["ok"], d["why"] = False, "이름 없는 브랜드"
        elif c in ("fashion", "living") and KNOWN_BRAND.search(d.get("title") or ""):
            pass  # 유명 브랜드 패션·생활 딜은 그대로 통과
        elif c == "fashion" and d.get("source") != "Amazon" and not d.get("code"):
            d["ok"], d["why"] = False, "트렌디하지 않은 패션"
        elif c == "fashion" and d.get("source") != "Amazon" and (d.get("reviews") or 0) < 1000:
            d["ok"], d["why"] = False, "트렌디하지 않은 패션"
        elif c == "living" and d.get("source") != "Amazon" and (d.get("reviews") or 0) < 500:
            d["ok"], d["why"] = False, "인기 생활템 아님"
    # 같은 상품이 용량·색상만 다르게 여러 번 올라오면 하나만 남긴다
    def _key(d):
        t = re.sub(r"[^a-z ]", " ", (d.get("title") or "").lower())
        words = [w for w in t.split() if len(w) > 2 and w not in {"pack", "count", "with", "for", "and", "the", "size", "new", "set", "women", "men"}]
        return " ".join(words[:4])
    best = {}
    for d in deals:
        if not d.get("ok") or d.get("pick"):
            continue
        k = _key(d)
        if not k:
            continue
        sc = (bool(d.get("code")), d.get("discount") or 0, d.get("reviews") or 0)
        if k in best:
            o = best[k]
            if sc > (bool(o.get("code")), o.get("discount") or 0, o.get("reviews") or 0):
                o["ok"], o["why"] = False, "중복"
                best[k] = d
            else:
                d["ok"], d["why"] = False, "중복"
        else:
            best[k] = d
    LOG.append("사이트에 보이는 딜: " + str(sum(1 for d in deals if d.get("ok"))))
    LOG.append("빠진 이유: " + json.dumps(collections.Counter(d.get("why") for d in deals if not d.get("ok")), ensure_ascii=False))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    for d in deals:  # 예전 실행에서 넘어온 딜도 모두 사이트 전용 트래킹 ID로 맞춘다
        if d.get("asin") and re.fullmatch(r"[A-Z0-9]{10}", d["asin"]):
            d["url"] = f"https://www.amazon.com/dp/{d['asin']}?tag={TAG}"
    json.dump({"updated": int(now), "tag": TAG, "deals": deals}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    if len(LINK_ASIN) > 5000:
        for k in list(LINK_ASIN)[:len(LINK_ASIN) - 5000]:
            del LINK_ASIN[k]
    json.dump(LINK_ASIN, open(LINK_CACHE_FILE, "w", encoding="utf-8"))
    open(os.path.join(os.path.dirname(OUT), "last-run.txt"), "w", encoding="utf-8").write(
        "\n".join([l for l in LOG if not l.startswith("링크추적")] + [""] + [l for l in LOG if l.startswith("링크추적")][:40] + ["", "아마존 언급했지만 상품번호 못 찾은 글:"] + MISSED) + "\n")
    print(f"저장: 딜 {len(deals)}개 (코드 {sum(1 for d in deals if d['code'])}개)")


if __name__ == "__main__":
    main()
