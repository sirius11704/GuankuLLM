"""
天气服务 — 获取实时天气数据和预警信息。

数据来源：wttr.in（免费，无需 API Key）
"""
import copy
import logging
import re
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

import requests

logger = logging.getLogger(__name__)

# 缓存配置
WEATHER_CACHE: Dict[str, Any] = {
    "data": None,
    "last_fetched": None,
}
_cache_lock = threading.Lock()
CACHE_TTL = timedelta(minutes=30)

# 默认城市
DEFAULT_CITY = "Beijing"
DEFAULT_CITY_DISPLAY = "北京"

WTTR_BASE = "https://wttr.in"

# 城市名验证正则（允许中英文、空格、连字符）
_CITY_PATTERN = re.compile(r"^[a-zA-Z一-鿿\s\-]+$")

# 天气 API 失败时的降级默认值
FALLBACK_WEATHER: Dict[str, Any] = {
    "city": DEFAULT_CITY_DISPLAY,
    "weather": "晴",
    "temp": "20°C",
    "temp_min": "15°C",
    "temp_max": "25°C",
    "humidity": "40%",
    "wind": "北风 10km/h",
    "feels_like": "19°C",
    "warnings": [],
    "source": "fallback",
}


def _http_get(url: str, timeout: int = 10) -> Optional[Dict[str, Any]]:
    """安全的 HTTP GET，返回 JSON。"""
    try:
        session = requests.Session()
        session.trust_env = False
        resp = session.get(
            url,
            timeout=timeout,
            headers={"User-Agent": "GuankuLLM/1.0"},
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.warning(f"Weather API request failed: {url} — {exc}")
        return None


def _translate_weather_code(code: str) -> str:
    """将 wttr.in 天气码转为中文描述。"""
    code_map = {
        "113": "晴", "116": "晴间多云", "119": "多云", "122": "阴",
        "143": "雾", "176": "小雨", "179": "小雪", "182": "雨夹雪",
        "185": "冻雨", "200": "雷阵雨", "227": "暴风雪", "230": "暴雪",
        "248": "大雾", "260": "浓雾", "263": "毛毛雨", "266": "小雨",
        "281": "冻雨", "284": "冻雨", "293": "小雨", "296": "小雨",
        "299": "中雨", "302": "中雨", "305": "大雨", "308": "暴雨",
        "311": "冻雨", "314": "冻雨", "317": "雨夹雪", "320": "雨夹雪",
        "323": "小雪", "326": "小雪", "329": "中雪", "332": "中雪",
        "335": "大雪", "338": "大雪", "350": "冰雹", "353": "阵雨",
        "356": "中雨", "359": "暴雨", "362": "雨夹雪", "365": "雨夹雪",
        "368": "小雪", "371": "大雪", "374": "冰雹", "377": "冰雹",
        "386": "雷阵雨", "389": "雷暴", "392": "雷阵雪", "395": "大雪",
    }
    return code_map.get(code, "未知")


def _parse_wttr_j1(data: Dict[str, Any]) -> Dict[str, Any]:
    """解析 wttr.in j1 格式的天气数据。"""
    result: Dict[str, Any] = {
        "city": DEFAULT_CITY_DISPLAY,
        "weather": "未知",
        "temp": "--°C",
        "temp_min": "--°C",
        "temp_max": "--°C",
        "humidity": "--",
        "wind": "--",
        "feels_like": "--°C",
        "warnings": [],
    }

    try:
        current = data.get("current_condition", [{}])[0] if data.get("current_condition") else {}
        if current:
            result["weather"] = _translate_weather_code(current.get("weatherCode", "0"))
            temp_c = current.get("temp_C", "")
            result["temp"] = f"{temp_c}°C" if temp_c else "--°C"
            feels = current.get("FeelsLikeC", "")
            result["feels_like"] = f"{feels}°C" if feels else "--°C"
            humidity = current.get("humidity", "")
            result["humidity"] = f"{humidity}%" if humidity else "--"
            wind_km = current.get("windspeedKmph", "")
            wind_dir = current.get("winddir16Point", "")
            if wind_km:
                result["wind"] = f"{wind_dir} {wind_km}km/h" if wind_dir else f"{wind_km}km/h"

        weather_days = data.get("weather", [])
        if weather_days:
            today = weather_days[0]
            tmin = today.get("mintempC", "")
            tmax = today.get("maxtempC", "")
            result["temp_min"] = f"{tmin}°C" if tmin else "--°C"
            result["temp_max"] = f"{tmax}°C" if tmax else "--°C"

        alerts = data.get("alerts", []) or []
        for alert in alerts:
            result["warnings"].append({
                "title": alert.get("headline", alert.get("event", "天气预警")),
                "level": alert.get("severity", "unknown"),
                "desc": alert.get("description", alert.get("instruction", "")),
                "effective": alert.get("effective", ""),
                "expires": alert.get("expires", ""),
            })

    except Exception as exc:
        logger.warning(f"Failed to parse weather data: {exc}")

    return result


def get_weather(city: str = DEFAULT_CITY, force_refresh: bool = False) -> Dict[str, Any]:
    """
    获取指定城市的实时天气数据（含预警信息）。
    数据有 30 分钟缓存，线程安全。
    """
    # 验证城市名
    if not _CITY_PATTERN.match(city or ""):
        city = DEFAULT_CITY

    now = datetime.now()

    with _cache_lock:
        if not force_refresh and WEATHER_CACHE["data"] is not None and WEATHER_CACHE["last_fetched"] is not None:
            if now - WEATHER_CACHE["last_fetched"] < CACHE_TTL:
                return copy.deepcopy(WEATHER_CACHE["data"])

    url = f"{WTTR_BASE}/{city}?format=j1&lang=zh"
    raw = _http_get(url, timeout=10)

    if raw is None:
        with _cache_lock:
            if WEATHER_CACHE["data"] is not None:
                logger.info("Weather API failed, returning stale cache.")
                return copy.deepcopy(WEATHER_CACHE["data"])
        return copy.deepcopy(FALLBACK_WEATHER)

    result = _parse_wttr_j1(raw)
    result["source"] = "wttr.in"
    result["updated_at"] = now.isoformat()

    with _cache_lock:
        WEATHER_CACHE["data"] = result
        WEATHER_CACHE["last_fetched"] = now

    return copy.deepcopy(result)


def get_weather_with_alerts(city: str = DEFAULT_CITY) -> Dict[str, Any]:
    """获取天气数据并增加预警摘要字段。"""
    data = get_weather(city)
    warnings = data.get("warnings", [])

    if warnings:
        data["has_warnings"] = True
        data["warning_count"] = len(warnings)
        data["warning_summary"] = "、".join(
            w.get("title", "预警") for w in warnings[:3]
        )
        severity_order = {"red": 0, "orange": 1, "yellow": 2, "blue": 3}
        sorted_warnings = sorted(
            warnings,
            key=lambda w: severity_order.get(str(w.get("level", "")).lower(), 99),
        )
        data["highest_level"] = (
            str(sorted_warnings[0].get("level", "")).lower()
            if sorted_warnings
            else "unknown"
        )
    else:
        data["has_warnings"] = False
        data["warning_count"] = 0
        data["warning_summary"] = ""
        data["highest_level"] = ""

    return data
