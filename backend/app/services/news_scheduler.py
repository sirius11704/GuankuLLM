from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin
import html
import logging
import re
import requests
import xml.etree.ElementTree as ET

# Configure logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

NEWS_CACHE = {
    "news": [],
    "policies": [],
    "last_updated": None,
    "status": "idle",
    "message": "",
    "sources": [],
}

SCHEDULER: Optional[BackgroundScheduler] = None

CHINANEWS_FEEDS = [
    "http://www.chinanews.com.cn/rss/scroll-news.xml",
    "http://www.chinanews.com.cn/rss/finance.xml",
]

BEIJING_POLICY_SOURCES = [
    {
        "url": "https://www.beijing.gov.cn/ywdt/gzdt/",
        "type": "北京要闻",
    },
    {
        "url": "https://www.beijing.gov.cn/ywdt/gqrd/",
        "type": "各区重点新闻",
    },
]


def _strip_html(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _parse_pub_date(value: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo:
            return dt.astimezone().replace(tzinfo=None)
        return dt
    except Exception:
        pass

    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value[:19], fmt)
        except Exception:
            continue
    return None


def _normalize_date(value: str) -> str:
    dt = _parse_pub_date(value)
    if dt:
        return dt.strftime("%Y-%m-%d")
    return datetime.now().strftime("%Y-%m-%d")


def _extract_date_from_text_or_url(text: str, url: str) -> str:
    date_match = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", text or "")
    if date_match:
        yyyy, mm, dd = date_match.groups()
        return f"{int(yyyy):04d}-{int(mm):02d}-{int(dd):02d}"

    url_match = re.search(r"/(20\d{2})/(\d{2})-(\d{2})/", url or "")
    if url_match:
        yyyy, mm, dd = url_match.groups()
        return f"{yyyy}-{mm}-{dd}"

    return datetime.now().strftime("%Y-%m-%d")


def _http_get(url: str, timeout: int = 12) -> str:
    session = requests.Session()
    # Avoid inheriting broken proxy variables from runtime env.
    session.trust_env = False
    response = session.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    if not response.encoding:
        response.encoding = "utf-8"
    return response.text


def _fetch_chinanews_items() -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for url in CHINANEWS_FEEDS:
        try:
            xml_text = _http_get(url, timeout=12)
            # Chinanews RSS is often gbk-decoded incorrectly by server headers.
            # Try to recover mojibake if obvious.
            if "ä¸" in xml_text:
                xml_text = xml_text.encode("latin1", errors="ignore").decode("utf-8", errors="ignore")
            root = ET.fromstring(xml_text.encode("utf-8", errors="ignore"))
            for item in root.findall(".//item"):
                title = _strip_html(item.findtext("title", default=""))
                link = (item.findtext("link", default="") or "").strip()
                desc = _strip_html(item.findtext("description", default=""))
                pub_date = item.findtext("pubDate", default="")
                if not title or not link:
                    continue
                items.append(
                    {
                        "title": title,
                        "source": "中国新闻网",
                        "date": _normalize_date(pub_date),
                        "url": link,
                        "heat": 80,
                        "summary": (desc or title)[:120],
                    }
                )
        except Exception as exc:
            logger.warning(f"Failed to fetch chinanews feed {url}: {exc}")
    return items


def _extract_anchor_items(page_url: str, section_type: str) -> List[Dict[str, Any]]:
    try:
        html_text = _http_get(page_url, timeout=12)
    except Exception as exc:
        logger.warning(f"Failed to fetch beijing source {page_url}: {exc}")
        return []

    anchors = re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html_text, flags=re.IGNORECASE | re.DOTALL)
    items: List[Dict[str, Any]] = []

    for href, raw_title in anchors:
        title = _strip_html(raw_title)
        if not title or len(title) < 8:
            continue
        if title in {"更多", "更多>>"}:
            continue

        full_url = urljoin(page_url, href)
        if "beijing.gov.cn" not in full_url:
            continue
        if "/ywdt/" not in full_url:
            continue
        if not full_url.endswith(".shtml"):
            continue

        items.append(
            {
                "title": title,
                "dept": "首都之窗",
                "type": section_type,
                "date": _extract_date_from_text_or_url(title, full_url),
                "url": full_url,
                "summary": title[:120],
            }
        )

    return items


def _build_news_list() -> List[Dict[str, Any]]:
    candidates = _fetch_chinanews_items()
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for item in sorted(candidates, key=lambda x: x["date"], reverse=True):
        key = (item["title"], item["url"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
        if len(deduped) >= 15:
            break
    for idx, item in enumerate(deduped):
        item["id"] = idx + 1
    return deduped


def _build_policy_list() -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    for source in BEIJING_POLICY_SOURCES:
        candidates.extend(_extract_anchor_items(source["url"], source["type"]))

    # Keep recent items first when date is parseable.
    def _sort_key(value: Dict[str, Any]) -> str:
        return value.get("date") or "1900-01-01"

    deduped: List[Dict[str, Any]] = []
    seen = set()
    for item in sorted(candidates, key=_sort_key, reverse=True):
        key = (item["title"], item["url"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
        if len(deduped) >= 20:
            break

    for idx, item in enumerate(deduped):
        item["id"] = 101 + idx
    return deduped


def _apply_cache(news: List[Dict[str, Any]], policies: List[Dict[str, Any]], message: str, status: str) -> None:
    NEWS_CACHE["news"] = news
    NEWS_CACHE["policies"] = policies
    NEWS_CACHE["last_updated"] = datetime.now()
    NEWS_CACHE["status"] = status
    NEWS_CACHE["message"] = message
    NEWS_CACHE["sources"] = [
        "中国新闻网（今日要闻）",
        "首都之窗-要闻动态（北京要闻）",
        "首都之窗-要闻动态（各区重点新闻）",
    ]


def fetch_construction_news() -> None:
    logger.info("Starting news fetch job...")
    news = _build_news_list()
    policies = _build_policy_list()

    if news or policies:
        _apply_cache(news[:15], policies[:15], "已更新（规则抓取，无AI分析）", "ready")
        logger.info("News updated successfully with pure crawler/rule pipeline.")
        return

    NEWS_CACHE["status"] = "degraded"
    NEWS_CACHE["message"] = "新闻源暂时不可用，保留最近一次缓存结果。"
    logger.warning("No valid news fetched; keeping previous cache.")


def start_scheduler() -> None:
    global SCHEDULER
    if SCHEDULER and SCHEDULER.running:
        logger.info("News scheduler already running, skip duplicate startup.")
        return

    scheduler = BackgroundScheduler()
    trigger = CronTrigger(hour="*/4", minute=0)
    scheduler.add_job(fetch_construction_news, trigger, id="construction_news_refresh", replace_existing=True)
    scheduler.add_job(fetch_construction_news, "date", run_date=datetime.now() + timedelta(seconds=1), id="construction_news_bootstrap", replace_existing=True)
    scheduler.start()
    SCHEDULER = scheduler
    logger.info("News Scheduler started (Frequency: Every 4 hours).")


def stop_scheduler() -> None:
    global SCHEDULER
    if SCHEDULER and SCHEDULER.running:
        SCHEDULER.shutdown(wait=False)
        logger.info("News Scheduler stopped.")
    SCHEDULER = None
