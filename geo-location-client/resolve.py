#!/usr/bin/env python3
"""地理位置解析服务本地客户端。

用法：
    python3 resolve.py --lat 1.2872112 --lon 103.8526032 [--radius 100] [--limit 20]
    python3 resolve.py --address "A Great Emporium, Singapore"
    python3 resolve.py --health
    python3 resolve.py --batch input.csv        # 列：COUNTRY,原文,要素,POINT_X,POINT_Y

批量模式按 POINT_X=经度 / POINT_Y=纬度 反查，输出 Markdown 表格（含译文与说明备注）。
"""

import argparse
import csv
import json
import os
import sys
import urllib.error
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
TIMEOUT = 25


def load_env():
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    base = os.environ.get("GEO_LOCATION_BASE_URL")
    token = os.environ.get("GEO_LOCATION_API_TOKEN")
    if not base or not token:
        sys.exit("缺少 GEO_LOCATION_BASE_URL 或 GEO_LOCATION_API_TOKEN")
    return base.rstrip("/"), token


def request(path, token=None, payload=None):
    base, default_token = load_env()
    req = urllib.request.Request(base + path, method="GET")
    if payload is not None:
        req = urllib.request.Request(
            base + path,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
    if path != "/healthz":
        req.add_header("Authorization", f"Bearer {token or default_token}")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            return {"_http_status": e.code, **json.loads(body)}
        except json.JSONDecodeError:
            return {"_http_status": e.code, "error": {"code": "http_error", "message": body}}


CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache.json")
_cache = None
_cache_lock = threading.Lock()


def cache_load():
    """每次上游解析都要计费，把响应缓存到磁盘，重跑时不再付费。"""
    global _cache
    if _cache is None:
        try:
            with open(CACHE_PATH, encoding="utf-8") as f:
                _cache = json.load(f)
        except (OSError, json.JSONDecodeError):
            _cache = {}
    return _cache


def cache_save():
    if _cache is None:
        return
    tmp = CACHE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_cache, f, ensure_ascii=False)
    os.replace(tmp, CACHE_PATH)


def resolve(latitude=None, longitude=None, address=None, radius=50, limit=5):
    payload = {"poiRadiusMeters": radius, "poiLimit": limit}
    if address:
        payload["address"] = address
    else:
        payload["latitude"] = latitude
        payload["longitude"] = longitude

    key = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    cache = cache_load()
    with _cache_lock:
        if key in cache:
            return cache[key]

    data = request("/v1/resolve", payload=payload)
    if "error" not in data:  # 错误不缓存，下次重试
        with _cache_lock:
            cache[key] = data
    return data


def is_chinese(text):
    return any("一" <= ch <= "鿿" for ch in text or "")


def read_table(path):
    """读取 CSV 或 Markdown 表格，返回 dict 列表。"""
    if path.lower().endswith((".md", ".markdown")):
        rows, header = [], None
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line.startswith("|"):
                    continue
                cells = [c.strip() for c in line.strip("|").split("|")]
                if set("".join(cells)) <= set("-: "):
                    continue
                if header is None:
                    header = cells
                    continue
                # 源数据偶有整行多出一列（例如中间夹带了已有译文）。经纬度固定是
                # 最后两列，据此对齐，多出的内容留在 _extra 里而不是让整批崩掉。
                if len(cells) > len(header):
                    keep = cells[: len(header) - 2] + cells[-2:]
                    extra = cells[len(header) - 2 : -2]
                    row = dict(zip(header, keep))
                    row["_extra"] = " / ".join(extra)
                else:
                    row = dict(zip(header, cells))
                rows.append(row)
        return rows
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


NOT_FOUND_NOTE = ""  # 未匹配时译文与备注均留空
MATCH_RADIUS_M = 300  # 正向解析坐标与给定坐标的最大容差


STOP_WORDS = ("pte", "ltd", "llp", "inc", "the", "singapore", "sg", "co")


def normalize_name(s):
    """归一化名称用于比对：仅保留字母数字，去掉公司后缀等噪音词。"""
    tokens = "".join(ch.lower() if ch.isalnum() else " " for ch in s or "").split()
    return "".join(t for t in tokens if t not in STOP_WORDS)


def name_matches(source, candidate):
    a, b = normalize_name(source), normalize_name(candidate)
    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) < 4 or len(b) < 4:
        return False
    # 子串关系还需长度接近，避免把「XX 医院康复科」误判成「XX 医院」本身
    if a in b or b in a:
        return min(len(a), len(b)) / max(len(a), len(b)) >= 0.7
    return False


def haversine(lat1, lon1, lat2, lon2):
    from math import asin, cos, radians, sin, sqrt
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371000 * asin(sqrt(a))


def pick_translation(source_name, latitude, longitude, country_hint="Singapore",
                     radius=100, limit=20):
    """双向校验取中文译名。

    1. 坐标反查得到候选 POI 及其 placeId；
    2. 以原文正向解析，确认解析到的地点与给定坐标是同一处；
    3. 只有两者指向同一地点、且 Google 对该地点返回中文名时才填译文。
    仅靠「最近 POI」会把旁边不相干的店铺当成译名，因此必须做名称侧校验。
    """
    rev = resolve(latitude=latitude, longitude=longitude, radius=radius, limit=limit)
    if "error" in rev:
        return "", f"接口错误 {rev['error']['code']}: {rev['error']['message']}"
    rev_ids = {p["placeId"]: p for p in rev.get("poiCandidates") or []}

    fwd = resolve(address=f"{source_name}, {country_hint}", radius=30, limit=5)
    if "error" in fwd:
        return "", NOT_FOUND_NOTE

    fwd_addr = fwd.get("address") or {}
    # 只匹配到国家/城市级别，说明 Google 没有认出这个名称
    coarse = {"country", "locality", "political", "administrative_area_level_1"}
    if not set(fwd_addr.get("types") or []) - coarse:
        return "", NOT_FOUND_NOTE

    coord = fwd.get("resolvedCoordinate") or {}
    dist = haversine(latitude, longitude, coord.get("latitude", 0), coord.get("longitude", 0))
    if dist > MATCH_RADIUS_M:
        return "", NOT_FOUND_NOTE

    at_point = [p for p in (fwd.get("poiCandidates") or []) if p["distanceMeters"] <= 5]

    # 1) 名称侧匹配：候选里若已出现原文本身（英文名），说明 Google 对该地点只有英文名
    for p in at_point:
        if name_matches(source_name, p["name"]["text"]):
            if is_chinese(p["name"]["text"]):
                return p["name"]["text"], f"名称匹配（placeId {p['placeId']}）"
            return "", NOT_FOUND_NOTE

    # 2) 无英文同名项：Google 可能已用中文名取代英文名。要求正向、反向指向同一地点。
    #    partialMatch 说明 Google 没真正认出这个名称，只是回退到了附近地址，不可采信。
    if fwd_addr.get("partialMatch"):
        return "", NOT_FOUND_NOTE
    for p in at_point:
        name = p["name"]["text"]
        if not is_chinese(name):
            continue
        # 必须是 Geocoding 为原文解析出的那个 place 本身。否则拿到的只是同址
        # 另一家商户的中文名（如把「Bedok Polyclinic」配成同楼的中医馆）。
        if p["placeId"] != fwd_addr.get("placeId"):
            continue
        near = haversine(latitude, longitude,
                         p["location"]["latitude"], p["location"]["longitude"])
        if near <= radius:
            return name, f"双向匹配（偏差 {near:.1f} 米，placeId {p['placeId']}）"
    return "", NOT_FOUND_NOTE


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--address")
    ap.add_argument("--radius", type=float, default=100)
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--batch", help="CSV 或 Markdown 表格文件")
    ap.add_argument("--out", help="批量结果输出到文件（Markdown 表格）")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--health", action="store_true")
    args = ap.parse_args()

    if args.health:
        print(json.dumps(request("/healthz"), ensure_ascii=False))
        return

    if args.batch:
        records = read_table(args.batch)

        def work(row):
            country = (row.get("COUNTRY") or "").split("_")[0] or "Singapore"
            try:
                zh, note = pick_translation(
                    row["原文"],
                    float(row["POINT_Y"]),
                    float(row["POINT_X"]),
                    country_hint=country,
                    radius=args.radius,
                    limit=args.limit,
                )
            except (TypeError, ValueError, KeyError) as e:
                # 单行数据有问题不该中断整批，标出来让人工处理
                zh, note = "", f"该行数据异常，未查询：{e}"
            return (row.get("COUNTRY", ""), row.get("原文", ""), row.get("要素", ""),
                    row.get("POINT_X", ""), row.get("POINT_Y", ""), zh, note)

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            rows = list(pool.map(work, records))
        cache_save()

        lines = ["| COUNTRY | 原文 | 要素 | POINT_X | POINT_Y | 译文 | 说明备注 |",
                 "|---|---|---|---|---|---|---|"]
        # POI 名称里可能带竖线，不转义会撑破 Markdown 表格的列结构
        lines += ["| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |"
                  for r in rows]
        out = "\n".join(lines) + "\n"
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(out)
            print(f"已写入 {args.out}（{len(rows)} 行）", file=sys.stderr)
        else:
            print(out, end="")
        return

    if args.address:
        data = resolve(address=args.address, radius=args.radius, limit=args.limit)
    elif args.lat is not None and args.lon is not None:
        data = resolve(latitude=args.lat, longitude=args.lon, radius=args.radius, limit=args.limit)
    else:
        ap.error("需要 --address 或 --lat/--lon")
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
