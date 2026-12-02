#!/usr/bin/env python3
"""天气查询脚本。

⚠️ 数据源说明（重要）：本脚本内置的是**演示数据**（见 _CITIES），不是真实气象数据。
   真实接入时，把 _lookup() 改成真实 API 调用，并保持 fetch_weather() 的返回结构
   （city / current / forecast）不变即可。

修复记录（对照原版）：
   1. 缓存键由 city 改为 (city, days, units) —— 原版换天数/单位会命中旧缓存。
   2. 华氏度预报不再双重换算 —— 原版把已换算成 °F 的实况温度再加温差后又换算一次。
   3. 支持 _ALIASES 别名（Chengdu / Shanghai 等）—— 与 SKILL.md 的示例口径一致。
   4. 城市表补上成都、深圳，并在 404 时返回 supported 清单，便于排查。
   注：以上都不改变"演示数据"这一事实，数值仍非真实天气。

用法：
    python query_weather.py --city 成都 --days 2 --units celsius
"""

import argparse
import copy
import json
import sys
from datetime import date, timedelta

MAX_DAYS = 7

# 演示数据：城市 -> 当日实况（摄氏度）。真实接入时删掉这张表，改由 _lookup() 调 API。
_CITIES = {
    "北京": {"temp": 24, "condition": "晴", "humidity": 45},
    "上海": {"temp": 27, "condition": "多云", "humidity": 60},
    "广州": {"temp": 30, "condition": "阵雨", "humidity": 75},
    "成都": {"temp": 22, "condition": "阴", "humidity": 70},
    "深圳": {"temp": 29, "condition": "多云", "humidity": 72},
}

# 别名 -> 规范城市名。SKILL.md 的参数示例里出现过英文名，这里补上支持。
_ALIASES = {
    "beijing": "北京",
    "shanghai": "上海",
    "guangzhou": "广州",
    "canton": "广州",
    "chengdu": "成都",
    "shenzhen": "深圳",
}

# 预报相对实况的温差（摄氏度）。先在摄氏度域算好再统一换算，避免双重换算。
_HIGH_DELTA = 3
_LOW_DELTA = -6

# 缓存：键必须含 (城市, 天数, 单位)，否则换参数会拿到上一次的结果。
_CACHE = {}


def _dumps(obj: dict, indent=2) -> str:
    """JSON 序列化，规避 Windows GBK 环境下的中文乱码。

    stdout 为 UTF-8 时保留中文（ensure_ascii=False）；否则改用 \\uXXXX 转义，
    输出纯 ASCII，任何编码都能正确读取，JSON 解析后仍是原来的中文。
    """
    enc = (getattr(sys.stdout, "encoding", "") or "").lower()
    enc = enc.replace("-", "").replace("_", "")
    return json.dumps(obj, ensure_ascii=enc not in ("utf8", "utf8sig"), indent=indent)


def to_fahrenheit(celsius: int) -> int:
    return round(celsius * 9 / 5 + 32)


def _lookup(city: str) -> str:
    """把用户输入归一成 _CITIES 里的规范名；找不到抛 LookupError。

    真实接入时，这里改成调用真实 API（可保留归一化逻辑）。
    """
    name = (city or "").strip()
    canonical = _ALIASES.get(name.lower(), name)
    if canonical not in _CITIES:
        raise LookupError("城市未找到: %s" % city)
    return canonical


def fetch_weather(city: str, days: int, units: str) -> dict:
    """查询天气。真实场景把 _lookup() / _CITIES 换成 API 调用。"""
    canonical = _lookup(city)

    key = (canonical, days, units)
    if key in _CACHE:
        return copy.deepcopy(_CACHE[key])

    base = _CITIES[canonical]
    temp_c = base["temp"]

    if units == "fahrenheit":
        current = {
            "temp": to_fahrenheit(temp_c),
            "condition": base["condition"],
            "humidity": base["humidity"],
        }
    else:
        current = dict(base)

    forecast = []
    for i in range(1, days + 1):
        d = date.today() + timedelta(days=i)
        high_c = temp_c + _HIGH_DELTA
        low_c = temp_c + _LOW_DELTA
        if units == "fahrenheit":
            high, low = to_fahrenheit(high_c), to_fahrenheit(low_c)
        else:
            high, low = high_c, low_c
        forecast.append({
            "date": d.isoformat(),
            "high": high,
            "low": low,
            "condition": base["condition"],
        })

    result = {"city": canonical, "current": current, "forecast": forecast}
    _CACHE[key] = copy.deepcopy(result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="天气查询")
    parser.add_argument("--city", required=True,
                        help="城市名称，如 北京 / Chengdu")
    parser.add_argument("--days", type=int, default=1,
                        help="预报天数 1-%d" % MAX_DAYS)
    parser.add_argument("--units", default="celsius",
                        choices=["celsius", "fahrenheit"])
    args = parser.parse_args()

    if not 1 <= args.days <= MAX_DAYS:
        print(_dumps({"error": 400, "message": "days 必须在 1-%d 之间" % MAX_DAYS},
                     indent=None))
        return 1

    try:
        result = fetch_weather(args.city, args.days, args.units)
    except LookupError:
        print(_dumps({"error": 404, "message": "抱歉，未找到该城市",
                      "supported": sorted(_CITIES)}, indent=None))
        return 1
    except Exception:
        print(_dumps({"error": 500, "message": "天气服务暂时不可用"}, indent=None))
        return 1

    print(_dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
