#!/usr/bin/env python3
"""
批量为知识图谱节点拉取景点图片，并生成前端映射文件。

默认能力：
1. 使用 MediaWiki 官方 API 搜索“杭州 + 节点名”候选页面
2. 为每个节点选择 1 张得分最高且可下载的图片
3. 下载到 frontend/public/node-images/
4. 生成 frontend/src/data/nodeImageMap.js
5. 生成 tools/node_image_match_report.csv

用法示例：
  python tools/fetch_node_images.py
  python tools/fetch_node_images.py --overwrite
  python tools/fetch_node_images.py --names-file tools/custom_nodes.txt
  python tools/fetch_node_images.py 西湖 雷峰塔 灵隐寺
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import mimetypes
import re
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen


API_ENDPOINT = "https://zh.wikipedia.org/w/api.php"
USER_AGENT = "youling-node-image-fetcher/1.0 (https://example.com; contact: local-script)"
DEFAULT_CITY_HINT = "杭州"
DEFAULT_NODES = [
    "西湖",
    "雷峰塔",
    "灵隐寺",
    "西溪湿地",
    "湘湖景区",
    "京杭大运河",
    "河坊街",
    "清河坊古街",
    "六和塔",
    "梅家坞",
    "龙井茶园",
    "中国丝绸博物馆",
    "杭州茶博物馆",
    "杭州历史博物馆",
    "断桥残雪",
    "武林广场",
    "小河直街",
    "胡雪岩故居",
    "宋城景区",
    "九溪烟树",
    "吴山夜市",
    "吴山广场",
    "中山公园",
    "杭州植物园",
    "杭州野生动物世界",
    "阿里巴巴总部",
    "钱江新城杭州奥体中心",
    "丁兰湖",
]


@dataclass
class Candidate:
    node_name: str
    search_query: str
    pageid: int
    title: str
    image_url: str
    page_url: str
    score: int
    exact_match: bool
    city_hint_matched: bool


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or "")).strip().lower())


def safe_filename(name: str) -> str:
    text = unicodedata.normalize("NFKC", str(name or "")).strip().lower()
    text = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", text, flags=re.UNICODE)
    text = re.sub(r"_+", "_", text).strip("._-")
    if text:
        return text
    return f"node_{hashlib.sha1(str(name).encode('utf-8')).hexdigest()[:12]}"


def public_image_url(filename: str) -> str:
    return f"/node-images/{filename}"


def read_url(url: str, *, timeout: int = 20) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def get_json(url: str, params: Dict[str, object]) -> Dict[str, object]:
    query = urlencode({key: value for key, value in params.items() if value is not None})
    request = Request(f"{url}?{query}", headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def search_titles(query: str, limit: int) -> List[Dict[str, object]]:
    payload = get_json(
        API_ENDPOINT,
        {
            "action": "query",
            "format": "json",
            "utf8": 1,
            "list": "search",
            "srsearch": query,
            "srlimit": limit,
            "srprop": "snippet",
        },
    )
    return payload.get("query", {}).get("search", []) or []


def fetch_page_details(pageids: List[int]) -> Dict[str, Dict[str, object]]:
    if not pageids:
        return {}

    payload = get_json(
        API_ENDPOINT,
        {
            "action": "query",
            "format": "json",
            "utf8": 1,
            "pageids": "|".join(str(pageid) for pageid in pageids),
            "prop": "pageimages|info",
            "piprop": "thumbnail|name",
            "pithumbsize": 1600,
            "inprop": "url",
            "redirects": 1,
        },
    )
    return payload.get("query", {}).get("pages", {}) or {}


def score_candidate(node_name: str, candidate_title: str, search_query: str, *, has_image: bool) -> int:
    normalized_name = normalize_text(node_name)
    normalized_title = normalize_text(candidate_title)
    normalized_query = normalize_text(search_query)

    score = 0
    if normalized_title == normalized_name:
        score += 140
    elif normalized_name in normalized_title:
        score += 110
    elif normalized_title in normalized_name:
        score += 80
    else:
        score -= 40

    shared_chars = len(set(normalized_name) & set(normalized_title))
    score += shared_chars * 8

    if DEFAULT_CITY_HINT and normalize_text(DEFAULT_CITY_HINT) in normalized_title:
        score += 18
    if DEFAULT_CITY_HINT and normalize_text(DEFAULT_CITY_HINT) in normalized_query:
        score += 8
    if has_image:
        score += 30

    score -= abs(len(normalized_title) - len(normalized_name)) * 2
    return score


def is_candidate_acceptable(node_name: str, candidate: Candidate) -> bool:
    normalized_name = normalize_text(node_name)
    normalized_title = normalize_text(candidate.title)
    if not normalized_title:
        return False
    if normalized_title == normalized_name:
        return True
    if normalized_name in normalized_title or normalized_title in normalized_name:
        return True

    shared_chars = len(set(normalized_name) & set(normalized_title))
    return candidate.score >= 70 and shared_chars >= max(2, min(len(normalized_name), 3))


def build_candidates(node_name: str, *, city_hint: str, limit: int) -> List[Candidate]:
    queries = [f"{city_hint} {node_name}".strip(), node_name]
    seen_pageids = set()
    candidates: List[Candidate] = []

    for query in queries:
        search_results = search_titles(query, limit)
        pageids = [int(item["pageid"]) for item in search_results if item.get("pageid") is not None]
        detail_map = fetch_page_details(pageids)

        for item in search_results:
            pageid = int(item["pageid"])
            if pageid in seen_pageids:
                continue

            details = detail_map.get(str(pageid)) or {}
            image_url = str((details.get("thumbnail") or {}).get("source") or "").strip()
            title = str(details.get("title") or item.get("title") or "").strip()
            page_url = str(details.get("fullurl") or "").strip()
            score = score_candidate(node_name, title, query, has_image=bool(image_url))
            candidates.append(
                Candidate(
                    node_name=node_name,
                    search_query=query,
                    pageid=pageid,
                    title=title,
                    image_url=image_url,
                    page_url=page_url,
                    score=score,
                    exact_match=normalize_text(title) == normalize_text(node_name),
                    city_hint_matched=normalize_text(city_hint) in normalize_text(query) and normalize_text(city_hint) in normalize_text(title or query),
                )
            )
            seen_pageids.add(pageid)

    candidates.sort(key=lambda item: (item.score, item.exact_match, bool(item.image_url)), reverse=True)
    return candidates


def infer_extension(image_url: str, content_type: str = "") -> str:
    parsed = Path(urlparse(image_url).path)
    if parsed.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
        return parsed.suffix.lower()

    guessed = mimetypes.guess_extension(content_type.split(";")[0].strip()) if content_type else None
    if guessed in {".jpg", ".jpeg", ".png", ".webp"}:
        return guessed
    return ".jpg"


def download_image(image_url: str, destination: Path, *, overwrite: bool) -> str:
    if destination.exists() and not overwrite:
        return "skipped_existing"

    request = Request(image_url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=40) as response:
        content_type = response.headers.get("Content-Type", "")
        data = response.read()

    destination.parent.mkdir(parents=True, exist_ok=True)

    extension = infer_extension(image_url, content_type)
    if destination.suffix.lower() != extension:
        destination = destination.with_suffix(extension)

    destination.write_bytes(data)
    return destination.name


def load_node_names(args: argparse.Namespace) -> List[str]:
    if args.names:
        return list(dict.fromkeys(name.strip() for name in args.names if name.strip()))

    if args.names_file:
        names = [
            line.strip()
            for line in Path(args.names_file).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return list(dict.fromkeys(names))

    return DEFAULT_NODES[:]


def load_existing_mapping(mapping_file: Path) -> Dict[str, str]:
    if not mapping_file.exists():
        return {}

    pattern = re.compile(r'^\s*(?:"([^"]+)"|([^"\s:][^:]*?))\s*:\s*"([^"]+)"', re.MULTILINE)
    content = mapping_file.read_text(encoding="utf-8")
    mapping: Dict[str, str] = {}
    for quoted_key, raw_key, value in pattern.findall(content):
        key = (quoted_key or raw_key).strip()
        if key and "{" not in key and not key.startswith("//") and not key.startswith("const "):
            mapping[key] = value.strip()
    return mapping


def write_mapping_file(mapping_file: Path, mapping: Dict[str, str]) -> None:
    mapping_file.parent.mkdir(parents=True, exist_ok=True)
    lines = ['const nodeImageMap = {']
    for key in sorted(mapping):
        lines.append(f'  "{key}": "{mapping[key]}",')
    lines.extend(
        [
            "};",
            "",
            "function normalizeLookupKey(value) {",
            '  return String(value || "")',
            "    .trim()",
            "    .toLowerCase()",
            '    .replace(/\\s+/g, "")',
            '    .replace(/[·•\\-—_]/g, "");',
            "}",
            "",
            "const normalizedNodeImageMap = new Map(",
            "  Object.entries(nodeImageMap).map(([key, value]) => [normalizeLookupKey(key), value])",
            ");",
            "",
            "export function resolveMappedNodeImage(node) {",
            '  if (!node) return "";',
            "",
            "  for (const candidate of [node.id, node.name]) {",
            "    const mapped = normalizedNodeImageMap.get(normalizeLookupKey(candidate));",
            "    if (mapped) {",
            "      return mapped;",
            "    }",
            "  }",
            "",
            '  return "";',
            "}",
            "",
            "export default nodeImageMap;",
            "",
        ]
    )
    mapping_file.write_text("\n".join(lines), encoding="utf-8")


def write_report(report_file: Path, rows: List[Dict[str, object]]) -> None:
    report_file.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "node_name",
        "status",
        "search_query",
        "matched_title",
        "score",
        "image_url",
        "local_file",
        "mapping_path",
        "page_url",
        "error",
    ]
    with report_file.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def process_node(
    node_name: str,
    *,
    output_dir: Path,
    overwrite: bool,
    city_hint: str,
    limit: int,
) -> Dict[str, object]:
    candidates = build_candidates(node_name, city_hint=city_hint, limit=limit)
    if not candidates:
        return {
            "node_name": node_name,
            "status": "no_candidates",
            "search_query": "",
            "matched_title": "",
            "score": "",
            "image_url": "",
            "local_file": "",
            "mapping_path": "",
            "page_url": "",
            "error": "未检索到候选页面",
        }

    candidates_with_images = [item for item in candidates if item.image_url]
    if not candidates_with_images:
        top = candidates[0]
        return {
            "node_name": node_name,
            "status": "no_image_candidate",
            "search_query": top.search_query,
            "matched_title": top.title,
            "score": top.score,
            "image_url": "",
            "local_file": "",
            "mapping_path": "",
            "page_url": top.page_url,
            "error": "候选页面存在，但没有可用图片",
        }

    acceptable_candidates = [item for item in candidates_with_images if is_candidate_acceptable(node_name, item)]
    if not acceptable_candidates:
        top = candidates_with_images[0]
        return {
            "node_name": node_name,
            "status": "low_confidence_match",
            "search_query": top.search_query,
            "matched_title": top.title,
            "score": top.score,
            "image_url": top.image_url,
            "local_file": "",
            "mapping_path": "",
            "page_url": top.page_url,
            "error": "候选图片存在，但标题匹配置信度不足，已跳过",
        }

    last_error = ""
    for candidate in acceptable_candidates:
        try:
            filename_base = safe_filename(node_name)
            preferred_ext = infer_extension(candidate.image_url)
            destination = output_dir / f"{filename_base}{preferred_ext}"
            result = download_image(candidate.image_url, destination, overwrite=overwrite)
            local_file = result if result != "skipped_existing" else destination.name
            mapping_path = public_image_url(local_file)
            return {
                "node_name": node_name,
                "status": result if result == "skipped_existing" else "downloaded",
                "search_query": candidate.search_query,
                "matched_title": candidate.title,
                "score": candidate.score,
                "image_url": candidate.image_url,
                "local_file": local_file,
                "mapping_path": mapping_path,
                "page_url": candidate.page_url,
                "error": "",
            }
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            continue

    top = candidates_with_images[0]
    return {
        "node_name": node_name,
        "status": "download_failed",
        "search_query": top.search_query,
        "matched_title": top.title,
        "score": top.score,
        "image_url": top.image_url,
        "local_file": "",
        "mapping_path": "",
        "page_url": top.page_url,
        "error": last_error or "图片下载失败",
    }


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="批量抓取知识图谱节点图片")
    parser.add_argument("names", nargs="*", help="直接传入节点名称")
    parser.add_argument("--names-file", help="节点名称文件，每行一个")
    parser.add_argument("--city", default=DEFAULT_CITY_HINT, help="搜索时附加的城市提示词")
    parser.add_argument("--limit", type=int, default=6, help="每个节点最多搜索多少个候选页面")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已存在图片")
    parser.add_argument(
        "--output-dir",
        default=str(repo_root() / "frontend/public/node-images"),
        help="图片输出目录",
    )
    parser.add_argument(
        "--mapping-file",
        default=str(repo_root() / "frontend/src/data/nodeImageMap.js"),
        help="前端映射文件输出路径",
    )
    parser.add_argument(
        "--report-file",
        default=str(repo_root() / "tools/node_image_match_report.csv"),
        help="匹配报告输出路径",
    )
    return parser


def main() -> int:
    args = build_argument_parser().parse_args()
    node_names = load_node_names(args)
    output_dir = Path(args.output_dir).resolve()
    mapping_file = Path(args.mapping_file).resolve()
    report_file = Path(args.report_file).resolve()

    output_dir.mkdir(parents=True, exist_ok=True)

    existing_mapping = load_existing_mapping(mapping_file)
    updated_mapping = dict(existing_mapping)
    report_rows: List[Dict[str, object]] = []

    print(f"准备处理 {len(node_names)} 个节点，图片目录：{output_dir}")
    for index, node_name in enumerate(node_names, start=1):
        print(f"[{index}/{len(node_names)}] {node_name}", flush=True)
        row = process_node(
            node_name,
            output_dir=output_dir,
            overwrite=args.overwrite,
            city_hint=args.city,
            limit=args.limit,
        )
        report_rows.append(row)
        if row["mapping_path"]:
            updated_mapping[node_name] = str(row["mapping_path"])
        elif node_name in updated_mapping:
            updated_mapping.pop(node_name, None)
        if row["status"] in {"downloaded", "skipped_existing"}:
            print(f"  -> {row['status']} | {row['mapping_path']}", flush=True)
        else:
            print(f"  -> {row['status']} | {row['error']}", flush=True)
        time.sleep(0.15)

    write_mapping_file(mapping_file, updated_mapping)
    write_report(report_file, report_rows)

    success_count = sum(1 for row in report_rows if row["status"] in {"downloaded", "skipped_existing"})
    failure_count = len(report_rows) - success_count
    print(
        f"完成：成功 {success_count} 个，失败 {failure_count} 个。\n"
        f"映射文件：{mapping_file}\n报告文件：{report_file}"
        , flush=True
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
