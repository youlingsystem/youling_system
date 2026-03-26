from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any, Callable


STYLE_LABELS = {
    "diary": "清新日记风",
    "guide": "攻略分享风",
    "xhs": "小红书种草风",
    "documentary": "旅行纪实风",
}

STYLE_ORDER = ["diary", "guide", "xhs", "documentary"]


def extract_json_from_text(text: str) -> dict[str, Any] | None:
    """Best-effort JSON extraction for nanobot output."""
    if not text:
        return None

    def _normalize(candidate: str) -> str:
        normalized: list[str] = []
        in_string = False
        escape = False
        for char in candidate:
            if in_string and char in {"\n", "\r"}:
                continue
            normalized.append(char)
            if escape:
                escape = False
                continue
            if char == "\\":
                escape = True
                continue
            if char == '"':
                in_string = not in_string
        return "".join(normalized)

    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        pass

    decoder = json.JSONDecoder()
    for match in re.finditer(r"{", text):
        try:
            candidate = _normalize(text[match.start():].lstrip())
            parsed, _ = decoder.raw_decode(candidate)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue

    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    for block in fenced:
        try:
            parsed = json.loads(_normalize(block))
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue

    return None


def run_summarize_trip_skill(user_id: str, nanobot_root: Path, nanobot_python: Path) -> dict[str, Any]:
    """Run the summarize_trip skill script directly.

    TODO: replace subprocess script call with a real trip DB / memory service when
    summarize_trip is backed by production data.
    """
    if not user_id:
        return {
            "selected_memory": [],
            "context": "当前没有可用于总结的行程数据。",
            "source": "fallback",
        }

    script_path = nanobot_root / "nanobot" / "skills" / "summarize_trip" / "scripts" / "summarize_trip.py"
    if not script_path.exists() or not nanobot_python.exists():
        return {
            "selected_memory": [],
            "context": "当前没有可用于总结的行程数据。",
            "source": "fallback",
            "reason": "summarize_trip 脚本或解释器不可用",
        }

    try:
        result = subprocess.run(
            [str(nanobot_python), str(script_path), "--user-id", user_id],
            cwd=str(nanobot_root),
            capture_output=True,
            text=True,
            timeout=60,
        )
    except Exception as exc:
        return {
            "selected_memory": [],
            "context": "当前没有可用于总结的行程数据。",
            "source": "fallback",
            "reason": str(exc),
        }

    if result.returncode != 0:
        return {
            "selected_memory": [],
            "context": "当前没有可用于总结的行程数据。",
            "source": "fallback",
            "reason": (result.stderr or result.stdout or "").strip(),
        }

    parsed = extract_json_from_text(result.stdout or "")
    if not isinstance(parsed, dict):
        return {
            "selected_memory": [],
            "context": "当前没有可用于总结的行程数据。",
            "source": "fallback",
            "reason": "summarize_trip 输出不是合法 JSON",
        }

    selected_memory = parsed.get("selected_memory")
    if not isinstance(selected_memory, list):
        selected_memory = []

    return {
        "selected_memory": selected_memory,
        "context": str(parsed.get("context", "")).strip() or "当前没有可用于总结的行程数据。",
        "source": "summarize_trip",
    }


def build_summarize_trip_prompt(user_id: str) -> str:
    return f"""请使用 summarize_trip skill，为 user_id={user_id} 生成旅行总结上下文。

要求：
1. 必须优先使用 summarize_trip skill，而不是自行编造。
2. 严格只输出 JSON，不要输出解释，不要使用 markdown 代码块。
3. JSON 结构必须是：
{{
  "selected_memory": [
    {{
      "id": "string",
      "source": "string",
      "content": "string",
      "score": 0.0
    }}
  ],
  "context": "string"
}}
4. 如果没有可用行程数据，也按相同结构返回：
{{
  "selected_memory": [],
  "context": "当前没有可用于总结的行程数据。"
}}
"""


def run_summarize_trip_with_nanobot(
    *,
    user_id: str,
    nanobot_root: Path,
    nanobot_python: Path,
    run_nanobot_raw_chat: Callable[[str], str],
) -> dict[str, Any]:
    fallback_payload = run_summarize_trip_skill(user_id, nanobot_root, nanobot_python)
    if not user_id:
        return fallback_payload

    try:
        raw_response = run_nanobot_raw_chat(build_summarize_trip_prompt(user_id))
    except Exception as exc:
        fallback_payload["source"] = "summarize_trip_fallback"
        fallback_payload["reason"] = str(exc)
        return fallback_payload

    parsed = extract_json_from_text(raw_response)
    if not isinstance(parsed, dict):
        fallback_payload["source"] = "summarize_trip_fallback"
        fallback_payload["reason"] = "nanobot summarize_trip 输出不是合法 JSON"
        return fallback_payload

    selected_memory: list[dict[str, Any]] = []
    for item in parsed.get("selected_memory") or []:
        if not isinstance(item, dict):
            continue
        selected_memory.append(
            {
                "id": str(item.get("id", "")).strip(),
                "source": str(item.get("source", "")).strip(),
                "content": str(item.get("content", "")).strip(),
                "score": float(item.get("score", 0) or 0),
            }
        )

    context = str(parsed.get("context", "")).strip()
    if not context:
        fallback_payload["source"] = "summarize_trip_fallback"
        fallback_payload["reason"] = "nanobot summarize_trip 缺少 context"
        return fallback_payload

    return {
        "selected_memory": selected_memory,
        "context": context,
        "source": "nanobot_summarize_trip",
    }


def build_travel_note_prompt(materials: dict[str, Any], trip_summary: dict[str, Any]) -> str:
    route_lines = []
    for day_index, day_route in enumerate(materials.get("routes") or []):
        names = [str(item.get("name", "")).strip() for item in day_route if str(item.get("name", "")).strip()]
        if names:
            route_lines.append(f"第{day_index + 1}天：{' -> '.join(names)}")

    messages = materials.get("messages") or []
    recent_dialogue = "\n".join(
        f"{'用户' if item.get('role') == 'user' else '助手'}：{item.get('content', '')}"
        for item in messages[-6:]
        if str(item.get("content", "")).strip()
    ) or "暂无可用对话。"

    foods = materials.get("foodRecords") or []
    photo_spots = materials.get("photoSpots") or []
    uploaded = materials.get("experienceContent") or {}
    scenic = uploaded.get("scenicSpots") or []
    food_notes = uploaded.get("foodNotes") or []
    photo_notes = uploaded.get("photoNotes") or []
    overview = str(uploaded.get("overview", "")).strip()
    extra_notes = str(uploaded.get("extraNotes", "")).strip()
    uploaded_text = str(uploaded.get("uploadedText", "")).strip()
    trip_context = str(trip_summary.get("context", "")).strip() or "当前没有可用于总结的行程数据。"
    selected_memory = trip_summary.get("selected_memory") or []

    def _compact_entries(items: list[dict[str, Any]], *, title_key: str = "title") -> str:
        lines = []
        for item in items[:6]:
            title = str(item.get(title_key) or item.get("name") or "").strip()
            desc = str(item.get("desc") or item.get("note") or "").strip()
            if title:
                lines.append(f"- {title}{'：' + desc if desc else ''}")
        return "\n".join(lines) or "- 暂无"

    selected_memory_lines = "\n".join(
        f"- [{item.get('source', 'memory')}] {item.get('content', '')}"
        for item in selected_memory[:5]
        if str(item.get("content", "")).strip()
    ) or "- 暂无"

    return f"""你是游记整理助手，请基于用户旅行材料，输出 4 种风格的游记草稿。

要求：
1. 只返回 JSON，不要输出 markdown 代码块，不要解释。
2. 必须包含 4 个 draft，style 固定为 diary / guide / xhs / documentary。
3. 每个 draft 必须至少包含：
   - style
   - title
   - summary
   - scenic_spots
   - foods
   - photo_moments
   - sections（数组，每项包含 heading 和 body）
   - tags
4. 内容要覆盖景点、美食、拍照，语言自然，适合后续继续编辑。

城市：{materials.get('city', '杭州')}
目的地：{materials.get('destination', '杭州')}
用户画像：{json.dumps(materials.get('travelProfile') or {{}}, ensure_ascii=False)}
summarize_trip 上下文：{trip_context}
summarize_trip 召回记忆：
{selected_memory_lines}

路线：
{chr(10).join(route_lines) or '暂无路线'}

系统整理出的美食记录：
{_compact_entries(foods)}

系统整理出的拍照点：
{_compact_entries(photo_spots)}

用户补充的景点体验：
{_compact_entries(scenic, title_key='name')}

用户补充的美食体验：
{_compact_entries(food_notes)}

用户补充的拍照体验：
{_compact_entries(photo_notes)}

用户整体体验概述：
{overview or uploaded_text or '暂无'}

用户额外备注：
{extra_notes or '暂无'}

最近对话：
{recent_dialogue}
"""


def _normalize_named_items(items: Any, *, default_key: str) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    if not isinstance(items, list):
        return normalized

    for item in items[:8]:
        if isinstance(item, str):
            text = item.strip()
            if text:
                normalized.append({default_key: text, "note": ""})
            continue

        if not isinstance(item, dict):
            continue

        title = str(item.get(default_key) or item.get("title") or item.get("name") or "").strip()
        note = str(item.get("note") or item.get("desc") or item.get("summary") or "").strip()
        if title:
            normalized.append({default_key: title, "note": note})

    return normalized


def _normalize_sections(items: Any, fallback_sections: list[dict[str, Any]]) -> list[dict[str, str]]:
    sections: list[dict[str, str]] = []
    if isinstance(items, list):
        for index, item in enumerate(items[:6], start=1):
            if not isinstance(item, dict):
                continue
            heading = str(item.get("heading") or item.get("title") or f"段落 {index}").strip()
            body = str(item.get("body") or item.get("content") or "").strip()
            if body:
                sections.append({"id": f"generated-section-{index}", "heading": heading, "body": body})

    return sections or fallback_sections


def _normalize_tags(items: Any, fallback_tags: list[str]) -> list[str]:
    if not isinstance(items, list):
        return fallback_tags
    tags = [str(item).strip() for item in items if str(item).strip()]
    return tags[:8] or fallback_tags


def generate_travel_note_drafts_with_nanobot(
    *,
    materials: dict[str, Any],
    trip_summary: dict[str, Any],
    fallback_payload: dict[str, Any],
    run_nanobot_raw_chat: Callable[[str], str],
    build_markdown: Callable[[dict[str, Any]], str],
) -> dict[str, Any]:
    """Generate note drafts with nanobot, then normalize into the current UI shape.

    TODO: replace prompt-based generation with a dedicated structured LLM / agent
    call when the travel-note pipeline has a stable backend service.
    """
    raw_response = run_nanobot_raw_chat(build_travel_note_prompt(materials, trip_summary))
    parsed = extract_json_from_text(raw_response)
    if not isinstance(parsed, dict):
        raise ValueError("nanobot 未返回合法 JSON")

    fallback_by_style = {
        draft.get("style"): draft for draft in (fallback_payload.get("drafts") or []) if isinstance(draft, dict)
    }

    generated_by_style = {}
    for item in parsed.get("drafts") or []:
        if not isinstance(item, dict):
            continue
        style = str(item.get("style", "")).strip().lower()
        if style in STYLE_ORDER:
            generated_by_style[style] = item

    normalized_drafts = []
    for style in STYLE_ORDER:
        generated = generated_by_style.get(style) or {}
        fallback = fallback_by_style.get(style) or {}
        scenic_spots = _normalize_named_items(generated.get("scenic_spots"), default_key="name")
        foods = _normalize_named_items(generated.get("foods"), default_key="title")
        photo_moments = _normalize_named_items(generated.get("photo_moments"), default_key="title")
        sections = _normalize_sections(generated.get("sections"), fallback.get("sections") or [])
        draft = {
            "style": style,
            "styleLabel": STYLE_LABELS[style],
            "title": str(generated.get("title") or fallback.get("title") or "").strip()
            or f"{materials.get('destination', '杭州')}游记",
            "summary": str(generated.get("summary") or fallback.get("summary") or "").strip()
            or str(parsed.get("summary") or fallback_payload.get("summary") or "").strip(),
            "sections": sections,
            "tags": _normalize_tags(generated.get("tags"), fallback.get("tags") or []),
            "scenic_spots": scenic_spots or fallback.get("scenic_spots") or [],
            "foods": foods or fallback.get("foods") or [],
            "photo_moments": photo_moments or fallback.get("photo_moments") or [],
        }
        draft["editable_markdown"] = build_markdown(draft)
        draft["export_json"] = {
            "style": draft["style"],
            "styleLabel": draft["styleLabel"],
            "title": draft["title"],
            "summary": draft["summary"],
            "scenic_spots": draft["scenic_spots"],
            "foods": draft["foods"],
            "photo_moments": draft["photo_moments"],
            "sections": draft["sections"],
            "tags": draft["tags"],
            "editable_markdown": draft["editable_markdown"],
        }
        normalized_drafts.append(draft)

    summary = str(parsed.get("summary") or "").strip() or str(fallback_payload.get("summary") or "").strip()

    return {
        "destination": materials.get("destination") or fallback_payload.get("destination") or "杭州",
        "drafts": normalized_drafts,
        "source": "nanobot",
        "summary": summary,
        "selected_memory": trip_summary.get("selected_memory") or [],
        "trip_context": trip_summary.get("context") or "",
    }
