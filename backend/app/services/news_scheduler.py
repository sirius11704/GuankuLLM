from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional
import html
import json as json_mod
import logging
import os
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

# Hermes 配置（用于政策要闻）
HERMES_ENABLED = os.environ.get("HERMES_ENABLED", "true").lower() in ("true", "1", "yes")
HERMES_BIN = os.environ.get(
    "HERMES_BIN",
    "/usr/local/bin/hermes",
)
HERMES_TIMEOUT = int(os.environ.get("HERMES_TIMEOUT", "120"))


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


def _call_hermes_for_policies() -> List[Dict[str, Any]]:
    """
    通过 Hermes Agent 获取近期政策要闻。
    Hermes 具备网络搜索和内容提取能力，能够处理复杂的政府网站结构。
    """
    if not HERMES_ENABLED:
        logger.info("Hermes is disabled, skipping policy fetch via Hermes.")
        return []

    prompt = (
        "请搜索并整理近一周内中国工程建设领域的重要政策要闻，重点关注：\n"
        "1. 住建部、发改委、交通部等部委发布的最新政策文件\n"
        "2. 北京市及其他主要省市发布的工程建设相关法规\n"
        "3. 行业标准更新、资质管理变化等\n\n"
        "请以 JSON 数组格式返回，每条包含以下字段：\n"
        "- title: 政策标题\n"
        "- dept: 发布部门\n"
        "- type: 政策类型（如：部门规章、通知公告、标准规范、政策解读）\n"
        "- date: 发布日期（YYYY-MM-DD）\n"
        "- url: 原文链接（如有）\n"
        "- summary: 简要摘要（50字以内）\n\n"
        "返回格式示例：\n"
        '[{"title": "关于进一步加强...", "dept": "住建部", "type": "通知公告", "date": "2026-06-15", "url": "https://...", "summary": "..."}]\n\n'
        "只返回 JSON 数组，不要添加任何其他文字。共返回 10-15 条。"
    )

    try:
        import subprocess
        logger.info("Fetching policy news via Hermes...")
        result = subprocess.run(
            [HERMES_BIN, "-z", prompt, "--accept-hooks"],
            capture_output=True,
            text=True,
            timeout=HERMES_TIMEOUT,
            encoding="utf-8",
            errors="replace",
        )

        if result.returncode != 0:
            stderr = result.stderr[:300] if result.stderr else "unknown"
            logger.warning(f"Hermes policy fetch failed (exit {result.returncode}): {stderr}")
            return []

        raw_output = result.stdout.strip()
        if not raw_output:
            logger.warning("Hermes returned empty policy response.")
            return []

        # 从 Hermes 输出中提取 JSON 数组
        json_str = raw_output
        if "```json" in json_str:
            json_str = json_str.split("```json")[1].split("```")[0]
        elif "```" in json_str:
            json_str = json_str.split("```")[1].split("```")[0]

        # 尝试找到 JSON 数组起始位置
        bracket_start = json_str.find("[")
        bracket_end = json_str.rfind("]")
        if bracket_start != -1 and bracket_end > bracket_start:
            json_str = json_str[bracket_start:bracket_end + 1]

        policies = json_mod.loads(json_str)
        if not isinstance(policies, list):
            logger.warning("Hermes policy response is not a list.")
            return []

        # 规范化并分配 ID
        valid_policies = []
        for idx, p in enumerate(policies):
            if not isinstance(p, dict) or not p.get("title"):
                continue
            valid_policies.append({
                "id": 101 + idx,
                "title": str(p.get("title", "")),
                "dept": str(p.get("dept", "相关部门")),
                "type": str(p.get("type", "政策法规")),
                "date": str(p.get("date", datetime.now().strftime("%Y-%m-%d"))),
                "url": str(p.get("url", "#")),
                "summary": str(p.get("summary", ""))[:120],
            })

        logger.info(f"Hermes returned {len(valid_policies)} policy items.")
        return valid_policies[:15]

    except subprocess.TimeoutExpired:
        logger.warning("Hermes policy fetch timed out.")
        return []
    except FileNotFoundError:
        logger.warning(f"Hermes binary not found at: {HERMES_BIN}")
        return []
    except json_mod.JSONDecodeError as e:
        logger.warning(f"Hermes policy response is not valid JSON: {e}")
        return []
    except Exception as e:
        logger.warning(f"Hermes policy fetch error: {e}")
        return []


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
    """通过 Hermes Agent 获取政策要闻。"""
    return _call_hermes_for_policies()


def _apply_cache(news: List[Dict[str, Any]], policies: List[Dict[str, Any]], message: str, status: str) -> None:
    NEWS_CACHE["news"] = news
    NEWS_CACHE["policies"] = policies
    NEWS_CACHE["last_updated"] = datetime.now()
    NEWS_CACHE["status"] = status
    NEWS_CACHE["message"] = message
    NEWS_CACHE["sources"] = [
        "中国新闻网（今日要闻）",
        "Hermes Agent — 政策要闻智能检索",
    ]


def fetch_construction_news() -> None:
    logger.info("Starting news fetch job...")
    news = _build_news_list()
    policies = _build_policy_list()

    if news or policies:
        _apply_cache(news[:15], policies[:15], "已更新（新闻RSS抓取 + Hermes政策检索）", "ready")
        logger.info("News updated: RSS for chinanews, Hermes for policies.")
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
