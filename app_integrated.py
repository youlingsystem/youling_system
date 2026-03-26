from flask import Flask, render_template, request, jsonify, Response, send_from_directory, abort
from html import escape
import os
import time
import random
import math
import json
import re
import subprocess
import sys
import pandas as pd
import requests
import folium
from collections import Counter
from pathlib import Path
import jieba
import jieba.analyse
import sqlite3
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from datetime import datetime
#import chardet

from travel_note_agent import (
    generate_travel_note_drafts_with_nanobot,
    run_summarize_trip_skill,
)

BASE_DIR = Path(__file__).resolve().parent


def _discover_nanobot_root() -> Path:
    configured = os.environ.get("YOULING_NANOBOT_ROOT", "").strip()
    if configured:
        return Path(configured).expanduser()

    candidates = [
        BASE_DIR.parent,
        BASE_DIR.parent / "youlingbot",
        BASE_DIR.parent / "nanobot",
        Path("/home/zhiyouling/youlingbot"),
        Path("/home/bjx/youlingbot"),
        Path("/home/bjx/nanobot"),
    ]
    for candidate in candidates:
        if (candidate / 'pyproject.toml').exists() and (candidate / 'nanobot').exists():
            return candidate
        if candidate.exists() and (candidate / '.venv').exists():
            return candidate
    return candidates[0]


def _resolve_nanobot_python(nanobot_root: Path) -> Path:
    configured = os.environ.get("YOULING_NANOBOT_PYTHON", "").strip()
    if configured:
        return Path(configured).expanduser()

    venv_python = nanobot_root / ".venv" / "bin" / "python"
    if venv_python.exists():
        return venv_python
    return Path(sys.executable)


DEFAULT_CHAT_BACKEND = os.environ.get("YOULING_CHAT_BACKEND", "ark").strip().lower()
DEFAULT_NANOBOT_ROOT = _discover_nanobot_root()
DEFAULT_NANOBOT_WORKSPACE = Path(
    os.environ.get("YOULING_NANOBOT_WORKSPACE", str(BASE_DIR))
).expanduser()
DEFAULT_NANOBOT_CONFIG = os.environ.get("YOULING_NANOBOT_CONFIG", "").strip()
MAP_CLIENT_DEBUG_LOG = BASE_DIR / "map_client_debug.jsonl"
BAIDU_PROXY_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/146.0.0.0 Safari/537.36"
)


def get_baidu_map_ak() -> str:
    return (
        os.environ.get("YOULING_BAIDU_MAP_AK", "").strip()
        or os.environ.get("BAIDU_MAP_AK", "").strip()
    )


def get_map_provider() -> str:
    requested = os.environ.get("YOULING_MAP_PROVIDER", "auto").strip().lower()
    baidu_ak = get_baidu_map_ak()

    if requested in {"baidu", "baidu_js"}:
        return "baidu_js" if baidu_ak else "folium_amap"
    if requested in {"amap", "folium", "folium_amap"}:
        return "folium_amap"
    return "baidu_js" if baidu_ak else "folium_amap"


def get_requested_map_provider() -> str:
    return os.environ.get("YOULING_MAP_PROVIDER", "auto").strip().lower() or "auto"


def build_query_string(args) -> str:
    return urlencode([(key, value) for key in args for value in args.getlist(key)])


def fetch_remote_text(url: str, timeout: int = 20) -> tuple[str, str]:
    request_obj = Request(url, headers={"User-Agent": BAIDU_PROXY_USER_AGENT})
    with urlopen(request_obj, timeout=timeout) as response:
        payload = response.read()
        content_type = response.headers.get("Content-Type", "text/javascript; charset=utf-8")
        charset = response.headers.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="ignore"), content_type


def append_map_debug_event(event: dict) -> None:
    MAP_CLIENT_DEBUG_LOG.parent.mkdir(parents=True, exist_ok=True)
    with MAP_CLIENT_DEBUG_LOG.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event, ensure_ascii=False) + "\n")


def read_recent_map_debug_events(limit: int = 50) -> list[dict]:
    if not MAP_CLIENT_DEBUG_LOG.exists():
        return []

    try:
        lines = MAP_CLIENT_DEBUG_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []

    events = []
    for line in lines[-limit:]:
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events
STRUCTURED_TRAVEL_RESPONSE_RULES = """输出要求：
1. 仅回答旅游相关问题，如景点推荐、行程规划、交通建议、住宿餐饮、预算、天气和注意事项。
2. 回答必须有条理，优先使用简洁 Markdown 标题和短项目符号，不要写成长段堆叠文字。
3. 不要在同一行连续堆叠多个标题，不要频繁使用 emoji，不要输出杂乱的 `--- ### **` 组合。
4. 信息尽量具体，能给出地点、时间、交通、费用时就给出；不确定的信息要明确说明“不确定”。
5. 对于非旅游问题，请礼貌说明你当前专注于旅游场景，并引导用户提出旅游相关问题。

如果用户是在要“行程规划/路线推荐/几日游安排”，请尽量严格按以下结构输出，缺项可省略：

## 行程概览
- 目的地：
- 建议天数：
- 行程节奏：
- 核心亮点：

## 推荐路线
### 第1天｜主题
- 上午：
- 中午：
- 下午：
- 晚上：
- 交通衔接：

### 第2天｜主题
- 上午：
- 中午：
- 下午：
- 晚上：
- 交通衔接：

## 预算参考
- 人均预算：
- 主要花费：

## 实用提醒
- 最佳出发时间：
- 穿衣/天气：
- 预约事项：
- 避坑建议：

如果用户不是要完整路线，而是问单点建议，请改用这个结构：

## 直接建议
- ...

## 具体推荐
- ...

## 注意事项
- ...
"""

NANOBOT_PROMPT_PREFIX = f"""你现在正在为 youling_system 提供服务，请作为专业旅游顾问回答。

{STRUCTURED_TRAVEL_RESPONSE_RULES}

用户问题：
"""

# 尝试导入Ark SDK，如果不可用则创建一个模拟版本
try:
    from volcenginesdkarkruntime import Ark
    # 初始化Ark客户端
    client = Ark(
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key="0c2d99af-ab7d-4925-8b3d-6d645015c443",
    )
    print("成功初始化Ark SDK客户端，将使用真实LLM进行回答")
except ImportError:
    print("无法导入Ark SDK，将使用模拟版本进行回答")
    
    # 创建一个模拟的Ark客户端
    class MockMessage:
        def __init__(self, content=None, reasoning_content=None):
            self.content = content
            self.reasoning_content = reasoning_content
    
    class MockDelta:
        def __init__(self, content=None, reasoning_content=None):
            self.content = content
            self.reasoning_content = reasoning_content
    
    class MockChoice:
        def __init__(self, content=None, reasoning_content=None):
            self.message = MockMessage(content, reasoning_content)
            self.delta = MockDelta()
    
    class MockResponse:
        def __init__(self, choices):
            self.choices = choices
            
        def __iter__(self):
            for chunk in self.chunks:
                yield chunk
    
    class MockArk:
        def __init__(self, **kwargs):
            self.base_url = kwargs.get("base_url", "")
            self.api_key = kwargs.get("api_key", "")
            print(f"模拟Ark客户端初始化完成: {self.base_url}")
        
        class chat:
            @staticmethod
            def completions():
                return None
                
            @classmethod
            def create(cls, model, messages, stream=False):
                print(f"模拟调用LLM API: {model}, 流式响应: {stream}")
                
                # 提取用户输入
                user_message = ""
                for msg in messages:
                    if msg.get("role") == "user":
                        user_message = msg.get("content", "")
                        break
                
                print(f"处理用户问题: '{user_message}'")
                
                # 提取关键词作为旅行主题
                keywords = []
                if "西湖" in user_message:
                    keywords.append("西湖")
                if "灵隐寺" in user_message:
                    keywords.append("灵隐寺")
                if "佛教" in user_message:
                    keywords.append("佛教")
                if "茶" in user_message:
                    keywords.append("茶文化")
                if "历史" in user_message:
                    keywords.append("历史")
                if "美食" in user_message:
                    keywords.append("美食")
                
                # 创建一个思考过程
                reasoning = f"""
                分析用户问题: "{user_message}"
                
                1. 提取关键信息:
                   - 用户可能关注的景点: {', '.join(keywords) if keywords else '未明确指定'}
                   - 旅行主题: {'、'.join(keywords) if keywords else '一般文化体验'}
                   
                2. 旅行建议思路:
                   - 根据用户兴趣推荐相关景点
                   - 提供合理的行程安排
                   - 考虑交通和游览时间
                   
                3. 回答框架:
                   - 针对用户兴趣提供定制回答
                   - 推荐1-2天的游览路线
                   - 提供实用的旅行建议
                """
                
                # 根据不同关键词生成不同回答
                if "灵隐寺" in user_message:
                    answer = """## 推荐1天佛教文化路线

### 第1天路线

1. **灵隐寺**
   杭州著名的佛教寺庙，位于西湖西北面，始建于东晋咸和年间，香火鼎盛，是中国重要的佛教禅宗道场。

2. **飞来峰石窟**
   位于灵隐寺旁，有奇特怪石和众多佛教造像，是江南地区规模最大的石窟群，最早开凿于五代时期。

3. **永福寺**
   位于法云安缦酒店对面，清幽雅静，游客较少，可在此感受佛教文化的宁静与庄严。

4. **龙井村茶室**
   参观寺庙后，可前往附近的龙井村，品尝正宗龙井茶，体验茶禅一味的文化内涵。

5. **法喜寺**
   也称"小灵隐"，环境清幽，游客稀少，可在此静心冥想，感受禅意。

### 旅行建议

- 最佳游览时间：8:30-16:00，上午人较少
- 交通方式：可乘坐公交K807路、Y9路到灵隐站下车
- 建议携带：舒适的鞋子、相机、香火钱
- 天气提醒：如遇雨天，可在寺内品茶、抄经，感受内心平静

灵隐寺门票45元，飞来峰景区门票35元，通常需要同时购买两个景点门票。寺内禁止吸烟，请着装得体。参观时请保持安静，尊重宗教场所。"""
                elif "西湖" in user_message:
                    answer = """## 推荐1天西湖景区路线

### 第1天路线

1. **断桥残雪**
   西湖十景之一，白蛇传传说地，可欣赏西湖全景，是游览西湖的经典起点。

2. **白堤**
   连接断桥与平湖秋月，堤上杨柳依依，两侧景色优美，步行约20分钟。

3. **平湖秋月**
   西湖十景之一，可在湖畔欣赏西湖美景，有多处亭台楼阁点缀其中。

4. **岳王庙**
   纪念南宋抗金名将岳飞的场所，感受中华民族气节，了解历史文化。

5. **雷峰塔**
   新建的仿古塔，与三潭印月、宝石山隔湖相望，可登塔俯瞰西湖全景。

6. **苏堤春晓**
   西湖十景之一，贯穿西湖南北，两侧垂柳成荫，是徒步或骑行的绝佳选择。

### 旅行建议

- 最佳游览时间：8:00-17:00，清晨或黄昏景色最佳
- 交通方式：步行、游船或租赁自行车环湖游览
- 建议携带：舒适的鞋子、相机、遮阳伞
- 天气提醒：晴天视野开阔，是拍摄西湖全景的好时机

西湖景区大部分景点免费，只有雷峰塔(40元)、岳王庙(25元)等少数景点收费。推荐在湖边小店品尝西湖醋鱼、龙井虾仁等杭州特色美食。步行全程约需6-8小时，可根据体力选择公交或游船衔接部分路段。"""
                else:
                    answer = """## 推荐1天杭州文化体验路线

### 第1天路线

1. **西湖景区**
   杭州标志性景点，包含断桥残雪、平湖秋月、苏堤春晓等十景，环境优美，充满诗情画意。

2. **灵隐寺**
   著名佛教寺庙，始建于东晋，可搭配飞来峰石窟一起游览，感受佛教文化的庄严与宁静。

3. **龙井村**
   中国著名的茶文化发源地之一，可品尝正宗龙井茶，了解传统制茶工艺。

4. **河坊街/南宋御街**
   古色古香的传统商业街区，可品尝杭州特色小吃，购买丝绸等特色商品。

5. **西溪湿地**
   城市中的"绿肺"，有"宋代雅致"的水乡风光，适合傍晚时分游览，欣赏日落美景。

### 旅行建议

- 最佳游览时间：8:00-17:00
- 交通方式：公交、地铁、步行或打车
- 建议携带：舒适的鞋子、相机、遮阳伞
- 天气提醒：天气适宜，按计划游览即可，景色会很棒！

杭州公共交通便利，景点间距离适中。西湖景区大部分景点免费，只有雷峰塔、岳王庙等少数景点收费。"""
                
                if not stream:
                    # 非流式响应，直接返回结果
                    if any(msg.get("role") == "system" and "JSON格式返回" in msg.get("content", "") for msg in messages):
                        # 如果是提取旅行偏好的系统提示
                        content = '{"theme": "文化体验", "days": 1, "energy": "中等"}'
                        if "西湖" in user_message:
                            content = '{"theme": "西湖景区", "days": 1, "energy": "中等"}'
                        elif "灵隐寺" in user_message or "佛教" in user_message:
                            content = '{"theme": "佛教文化", "days": 1, "energy": "中等"}'
                        elif "茶" in user_message:
                            content = '{"theme": "茶文化", "days": 1, "energy": "低"}'
                        elif "历史" in user_message:
                            content = '{"theme": "历史文化", "days": 2, "energy": "中等"}'
                    else:
                        content = answer
                    
                    return MockResponse([MockChoice(content=content)])
                else:
                    # 流式响应，返回迭代器
                    print("创建模拟流式响应")
                    response = MockResponse([])
                    response.chunks = []
                    
                    # 创建模拟的推理流式响应块
                    for line in reasoning.strip().split('\n'):
                        if line.strip():
                            chunk = MockResponse([])
                            choice = MockChoice()
                            choice.delta = MockDelta(reasoning_content=line + "\n")
                            chunk.choices = [choice]
                            response.chunks.append(chunk)
                            
                    # 添加分隔标记
                    separator_chunk = MockResponse([])
                    separator_choice = MockChoice()
                    separator_choice.delta = MockDelta() # 空的delta，只是用作标记
                    separator_chunk.choices = [separator_choice]
                    response.chunks.append(separator_chunk)
                    
                    # 创建内容响应块
                    for line in answer.split('\n'):
                        # 添加一个整行
                        chunk = MockResponse([])
                        choice = MockChoice()
                        choice.delta = MockDelta(content=line + "\n")
                        chunk.choices = [choice]
                        response.chunks.append(chunk)
                    
                    print(f"创建了{len(response.chunks)}个模拟响应块")
                    return response
    
    # 使用模拟客户端
    client = MockArk(
        base_url="https://mock-api.example.com",
        api_key="mock-api-key"
    )

# 尝试导入天气模块
try:
    from weather import get_comprehensive_weather
except ImportError:
    # 如果导入失败，创建一个简单的模拟函数
    def get_comprehensive_weather(api_key, location, days=3):
        print(f"模拟获取天气数据: {location}, {days}天")
        return {
            "location": {"name": location, "region": "浙江", "country": "中国"},
            "current": {
                "temp_c": 25, "feelslike_c": 26, "condition": {"text": "晴", "code": 1000},
                "humidity": 65, "wind_kph": 7, "is_day": 1
            },
            "forecast": {
                "forecastday": [
                    {
                        "date": "2023-07-01",
                        "day": {
                            "maxtemp_c": 28, "mintemp_c": 22,
                            "condition": {"text": "多云", "code": 1003},
                            "daily_chance_of_rain": 20
                        }
                    },
                    {
                        "date": "2023-07-02",
                        "day": {
                            "maxtemp_c": 29, "mintemp_c": 23,
                            "condition": {"text": "晴", "code": 1000},
                            "daily_chance_of_rain": 10
                        }
                    },
                    {
                        "date": "2023-07-03",
                        "day": {
                            "maxtemp_c": 30, "mintemp_c": 24,
                            "condition": {"text": "晴", "code": 1000},
                            "daily_chance_of_rain": 5
                        }
                    }
                ]
            }
        }

# WeatherAPI.com的API密钥
WEATHER_API_KEY = 'fa2a12d01c2245c8a9880339251004' # 使用weather.py中的API密钥

# 初始化Flask应用
app = Flask(__name__)


def get_chat_backend():
    backend = request.args.get('backend', '').strip().lower()
    if not backend and request.method == 'POST' and request.is_json:
        data = request.get_json(silent=True) or {}
        backend = str(data.get('backend', '')).strip().lower()
    return backend or DEFAULT_CHAT_BACKEND


def strip_ansi(text):
    return re.sub(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])', '', text or '')


def normalize_travel_markdown(text):
    normalized = strip_ansi(text).replace('\r\n', '\n').replace('\r', '\n')
    normalized = re.sub(r'[ \t]+\n', '\n', normalized)
    normalized = re.sub(r'([^\n])\s*(---+)\s*', r'\1\n\n---\n\n', normalized)
    normalized = re.sub(r'([^\n])\s*(#{2,4}\s+)', r'\1\n\n\2', normalized)
    normalized = re.sub(
        r'([^\n])\s*(\*\*(?:第[一二三四五六七八九十0-9]+天|第[0-9]+天|第一天|第二天|第三天|第四天|第五天)[^*\n]{0,40}\*\*)',
        r'\1\n\n### \2',
        normalized,
    )
    normalized = re.sub(
        r'([^\n])\s*(\*\*(?:上午|中午|下午|傍晚|晚上|早餐|午餐|晚餐|交通衔接|交通|门票|预算|住宿|提醒|贴士|建议|总结)[^*\n]{0,20}\*\*)',
        r'\1\n- \2',
        normalized,
    )
    normalized = re.sub(r'([^\n])\s*(\*\*\d{1,2}:\d{2}\*\*)', r'\1\n- \2', normalized)
    normalized = re.sub(r'([^\n])\s*(\d+\.\s+\*\*)', r'\1\n\2', normalized)
    normalized = re.sub(r'([^\n])\s*(-\s+\*\*)', r'\1\n\2', normalized)
    normalized = re.sub(r'^\s*-\s*$', '', normalized, flags=re.MULTILINE)
    normalized = re.sub(r'\n{3,}', '\n\n', normalized)
    return normalized.strip()


def extract_nanobot_response(output):
    clean_output = strip_ansi(output).replace('\r\n', '\n').strip()
    if not clean_output:
        return ""

    lines = [line.rstrip() for line in clean_output.split('\n')]
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and 'nanobot' in lines[0].lower() and len(lines[0].strip()) <= 40:
        lines.pop(0)
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return normalize_travel_markdown('\n'.join(lines).strip())


def build_nanobot_command(prompt: str) -> tuple[list[str], dict, Path]:
    nanobot_root = DEFAULT_NANOBOT_ROOT
    if not nanobot_root.exists():
        raise RuntimeError(
            f"未找到 nanobot 目录: {nanobot_root}。请先设置 YOULING_NANOBOT_ROOT。"
        )
    nanobot_python = _resolve_nanobot_python(nanobot_root)
    if not nanobot_python.exists():
        raise RuntimeError(
            f"未找到 nanobot Python 解释器: {nanobot_python}。"
            "请先创建虚拟环境，或设置 YOULING_NANOBOT_PYTHON。"
        )

    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{nanobot_root}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else str(nanobot_root)
    )

    message = f"{NANOBOT_PROMPT_PREFIX}{prompt}"
    command = [
        str(nanobot_python),
        "-m",
        "nanobot",
        "agent",
        "--no-markdown",
        "-w",
        str(DEFAULT_NANOBOT_WORKSPACE),
        "-m",
        message,
    ]
    if DEFAULT_NANOBOT_CONFIG:
        command.extend(["-c", DEFAULT_NANOBOT_CONFIG])

    return command, env, nanobot_root


def run_nanobot_raw_chat(prompt):
    command, env, nanobot_root = build_nanobot_command(prompt)

    result = subprocess.run(
        command,
        cwd=str(nanobot_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if result.returncode != 0:
        error_message = strip_ansi(result.stderr or result.stdout).strip()
        if "No module named 'prompt_toolkit'" in error_message:
            raise RuntimeError(
                "nanobot 依赖尚未安装。请先在 nanobot 目录执行 `pip install -e .` 或安装缺失依赖后再重试。"
            )
        raise RuntimeError(error_message or "nanobot 调用失败，请检查配置和依赖。")

    clean_output = strip_ansi(result.stdout or "").replace('\r\n', '\n').strip()
    if not clean_output:
        raise RuntimeError("nanobot 已执行，但没有返回可用内容。")
    return clean_output


def run_nanobot_chat(prompt):
    response_text = extract_nanobot_response(run_nanobot_raw_chat(prompt))
    if not response_text:
        raise RuntimeError("nanobot 已执行，但没有返回可用内容。")
    return response_text


def build_destination_companion_fallback(stop_name: str, persona: str, weather_text: str = "") -> dict:
    persona_labels = {
        "gentle": "温柔体贴型",
        "sunny": "开朗阳光型",
        "guide": "专业导游型",
        "buddy": "幽默搭子型",
        "historian": "历史学者型",
    }
    persona_label = persona_labels.get(persona, "专业导游型")
    weather_hint = weather_text or "当前天气正常"
    stay_duration = "建议停留 1.5 至 2 小时"

    if "灵隐" in stop_name:
        stay_duration = "建议停留 2 至 3 小时"
    elif "西湖" in stop_name or "望山桥" in stop_name:
        stay_duration = "建议停留 1.5 至 2 小时"
    elif "龙井" in stop_name:
        stay_duration = "建议停留 2 小时左右"

    intro_map = {
        "gentle": f"你已经到 {stop_name} 啦，先别着急赶路，我们先慢一点，把这站最值得感受的部分稳稳看完。",
        "sunny": f"到站！{stop_name} 这站很适合先把气氛拉满，先抓住最核心的景和最值得停下来的点位。",
        "guide": f"现在你已经到达 {stop_name}，建议先建立方向感，再按最值得体验的顺序推进。",
        "buddy": f"好，咱们已经到 {stop_name} 了，先把最值的部分吃透，再决定后面要不要加码。",
        "historian": f"现在来到 {stop_name}，建议先从最能代表它历史脉络和空间秩序的区域开始。 ",
    }
    history_map = {
        "gentle": f"{stop_name} 不只是一个打卡点，它更适合慢慢看出层次：空间氛围、建筑细节和人流节奏都会影响你的体验。",
        "sunny": f"{stop_name} 的魅力通常不只在一个主景，而在于主轴线、局部细节和现场氛围一起叠出来的记忆点。",
        "guide": f"{stop_name} 更适合按“主体验区 -> 次级细节 -> 收尾补景”的顺序来逛，这样不会错过重点。",
        "buddy": f"{stop_name} 最怕一上来就乱走，其实先抓主轴、再看细节，玩起来会顺很多。",
        "historian": f"{stop_name} 往往能从建筑布局、题刻或周边空间关系里读出它真正的文化线索，不妨多看一眼结构和背景。",
    }
    play_map = {
        "gentle": f"结合 {weather_hint}，建议你把核心区域、拍照点和休息点串成一个顺手的节奏，不用一次走得太满。",
        "sunny": f"结合 {weather_hint}，可以先拿下最出片的位置，再补核心体验区，最后留一点时间给休息和吃点东西。",
        "guide": f"结合 {weather_hint}，建议先看代表性区域，再视体力决定是否延展到边角点位。",
        "buddy": f"结合 {weather_hint}，先冲最值的部分，拍照和补给放在顺路节点，一整站会更轻松。",
        "historian": f"结合 {weather_hint}，建议先完成最有文化含量的核心区域，再看是否补充拍照或休息节点。",
    }
    intro = intro_map.get(persona, intro_map["guide"])
    history = history_map.get(persona, history_map["guide"])
    play_advice = play_map.get(persona, play_map["guide"])

    return {
        "summary": f"已切换到 {stop_name} 的 {persona_label} 伴游模式，先给你一版稳定可用的现场讲解。",
        "stayDuration": stay_duration,
        "intro": intro,
        "history": history,
        "playAdvice": play_advice,
        "route_steps": [
            {"title": "入口建立方向感", "desc": f"先在 {stop_name} 入口附近停留几分钟，判断主要动线、核心视角和休息点。"},
            {"title": "主体验区慢速推进", "desc": f"结合 {weather_hint} 调整节奏，优先完整看完 {stop_name} 最有代表性的主体区域。"},
            {"title": "收尾与补给", "desc": "离开前补一段安静停留或补给时间，再决定是否继续下一站。"},
        ],
        "narration": " ".join([intro, history, play_advice]),
        "tips": [
            "优先看核心区域，再延展到次级点位。",
            "如果现场人流偏大，先拍整体，再补细节。",
            "保留 10 到 20 分钟给休息和追问。"
        ],
        "pitfalls": [
            "不要一开始就被边角小点位分散注意力，先完成主体体验。",
            "如果现场排队明显变长，优先保住核心路线，再决定要不要补景。"
        ]
    }


def build_destination_companion_prompt(stop_name: str, persona: str, weather_text: str = "", description: str = "") -> str:
    persona_instructions = {
        "gentle": "温柔体贴型：语气自然、贴心、有陪伴感，像会照顾节奏的旅行搭子。",
        "sunny": "开朗阳光型：语气明快、有感染力，像很会带气氛的朋友，但不要轻浮。",
        "guide": "专业导游型：口吻稳重、清晰、适合第一次到访的游客。",
        "buddy": "幽默搭子型：语气轻松、有陪伴感，但信息仍然要准确。",
        "historian": "历史学者型：更强调历史、文化、建筑与细节背景。",
    }
    persona_rule = persona_instructions.get(persona, persona_instructions["guide"])
    weather_hint = weather_text or "天气信息暂未提供"
    description_hint = description or "未提供额外景点描述"

    return f"""
你正在为“AI 个性化旅游伴游”面板生成结构化内容。

景点名称：{stop_name}
当前天气：{weather_hint}
景点补充描述：{description_hint}
讲解人设：{persona_rule}

请只返回 JSON，不要输出 markdown，不要用代码块包裹。
JSON 结构必须严格如下：
{{
  "summary": "80字以内的面板摘要",
  "stayDuration": "建议停留时长",
  "intro": "80到120字的口语化到站讲解",
  "history": "80到140字的历史或文化背景",
  "playAdvice": "80到120字的拍照、游玩或节奏建议",
  "route_steps": [
    {{"title": "步骤标题", "desc": "步骤描述"}},
    {{"title": "步骤标题", "desc": "步骤描述"}},
    {{"title": "步骤标题", "desc": "步骤描述"}}
  ],
  "tips": ["提示1", "提示2", "提示3"],
  "pitfalls": ["避坑1", "避坑2"]
}}

要求：
1. route_steps 必须正好 3 条，适合游客到站后边走边看。
2. intro、history、playAdvice 要明显体现对应人设的风格，语气要自然，像伴游在现场陪你讲。
3. tips 要结合天气、现场节奏或拍照/参观建议。
4. pitfalls 只写真正有用的避坑提醒，不要空泛。
5. 不要返回任何多余字段。
""".strip()


def generate_nanobot_stream_response(prompt):
    yield ": keep-alive\n\n"
    status_text = "正在调用本地 nanobot，请稍候...\n"
    yield f"data: {{\"type\": \"reasoning\", \"content\": \"{escape_for_json(status_text)}\"}}\n\n"

    try:
        answer = run_nanobot_chat(prompt)
    except Exception as e:
        answer = (
            "nanobot 接入已命中，但当前无法完成回答。\n\n"
            f"原因：{str(e)}\n\n"
            "请先完成 nanobot 初始化、依赖安装和模型配置，然后再切换到 nanobot 模式。"
        )

    yield "data: {\"type\": \"separator\"}\n\n"

    lines = answer.splitlines() or [answer]
    for line in lines:
        content = escape_for_json(line + '\n')
        yield f"data: {{\"type\": \"content\", \"content\": \"{content}\"}}\n\n"

    yield "data: {\"type\": \"end\"}\n\n"


def normalize_chat_messages(raw_messages):
    normalized = []

    if not isinstance(raw_messages, list):
        return normalized

    for item in raw_messages:
        if not isinstance(item, dict):
            continue

        role = str(item.get("role", "")).strip().lower()
        if role not in {"user", "assistant", "system"}:
            continue

        content = item.get("content", "")
        if not isinstance(content, str):
            continue

        content = content.strip()
        if not content:
            continue

        previous = normalized[-1] if normalized else None
        if previous and previous["role"] == role and role != "system":
            previous["content"] = f"{previous['content']}\n\n{content}"
            continue

        normalized.append({
            "role": role,
            "content": content,
        })

    if normalized and normalized[0]["role"] == "assistant":
        normalized = normalized[1:]

    return normalized


def build_nanobot_prompt_from_messages(messages):
    usable_messages = [msg for msg in messages if msg.get("role") in {"user", "assistant"}]
    if not usable_messages:
        return ""

    transcript = [
        "以下是最近的旅行对话历史，请重点结合最后一条用户消息来回答。",
    ]

    for msg in usable_messages[-10:]:
        speaker = "用户" if msg["role"] == "user" else "助手"
        transcript.append(f"{speaker}：{msg['content']}")

    transcript.append("请继续保持专业旅游顾问的身份，用中文给出结构清晰的回答。")
    return "\n".join(transcript)

# 创建SQLite数据库连接
def get_db_connection():
    conn = sqlite3.connect('travel_db.sqlite')
    conn.row_factory = sqlite3.Row
    return conn

# 初始化数据库
def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 创建POI表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS pois (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        description TEXT,
        category TEXT,
        rating REAL,
        ticket_price REAL,
        visit_time INTEGER,
        category_type TEXT
    )
    ''')
    
    # 创建文化标签表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS cultural_tags (
        id INTEGER PRIMARY KEY,
        poi_id INTEGER,
        tag TEXT NOT NULL,
        weight REAL DEFAULT 1.0,
        FOREIGN KEY (poi_id) REFERENCES pois (id)
    )
    ''')
    
    # 创建用户评论表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY,
        poi_id INTEGER,
        content TEXT NOT NULL,
        keywords TEXT,
        sentiment REAL,
        FOREIGN KEY (poi_id) REFERENCES pois (id)
    )
    ''')
    
    conn.commit()
    conn.close()

# 添加示例POI数据
def add_sample_data():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 检查是否已有数据
    cursor.execute("SELECT COUNT(*) FROM pois")
    count = cursor.fetchone()[0]
    
    if count == 0:
        # 插入西湖景点数据
        pois = [
            (1, "西湖断桥", 30.2587, 120.1486, "断桥是《白蛇传》故事发生地，也是西湖十景之一", "景点", 4.7, 0, 60, "景点"),
            (2, "雷峰塔", 30.2317, 120.1485, "雷峰塔与白蛇传传说密切相关，是南宋时期建造", "古迹", 4.5, 40, 90, "古迹"),
            (3, "龙井村", 30.2193, 120.1056, "西湖龙井茶原产地，有十八棵御茶树等景点", "文化体验", 4.6, 0, 120, "文化体验"),
            (4, "岳庙", 30.2542, 120.1327, "纪念南宋抗金名将岳飞的祠庙", "历史古迹", 4.4, 25, 60, "历史古迹"),
            (5, "南宋官窑遗址", 30.1923, 120.1309, "南宋时期皇家御用瓷器的烧制地", "历史遗址", 4.3, 30, 120, "历史遗址"),
            (6, "孤山", 30.2546, 120.1428, "西湖中最大的自然岛，有西泠印社等景点", "自然景观", 4.5, 0, 90, "自然景观"),
            (7, "中国茶叶博物馆", 30.2278, 120.1364, "展示中国茶文化历史的专业博物馆", "博物馆", 4.7, 0, 150, "博物馆"),
            (8, "青藤茶馆", 30.2585, 120.1481, "西湖边有名的传统茶馆，环境优美", "茶馆", 4.6, 60, 120, "茶馆"),
            (9, "胡雪岩故居", 30.2497, 120.1775, "清末著名徽商胡雪岩的豪宅，展示徽派建筑", "历史建筑", 4.4, 25, 90, "历史建筑"),
            (10, "灵隐寺", 30.2441, 120.1226, "历史悠久的佛教寺庙，周围自然环境优美", "寺庙", 4.8, 45, 180, "寺庙")
        ]
        
        cursor.executemany(
            "INSERT INTO pois (id, name, latitude, longitude, description, category, rating, ticket_price, visit_time, category_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            pois
        )
        
        # 插入文化标签数据
        cultural_tags = [
            (1, 1, "白蛇传", 1.5, "景点"),
            (2, 1, "爱情传说", 1.2, "景点"),
            (3, 1, "拍照胜地", 1.0, "景点"),
            (4, 2, "白蛇传", 1.5, "古迹"),
            (5, 2, "南宋建筑", 1.3, "古迹"),
            (6, 2, "佛教文化", 1.1, "寺庙"),
            (7, 3, "茶文化", 1.8, "文化体验"),
            (8, 3, "龙井茶", 1.6, "文化体验"),
            (9, 3, "乾隆下江南", 1.4, "文化体验"),
            (10, 4, "南宋历史", 1.7, "历史古迹"),
            (11, 4, "岳飞精忠报国", 1.5, "历史古迹"),
            (12, 4, "爱国主义", 1.3, "历史古迹"),
            (13, 5, "南宋历史", 1.6, "历史遗址"),
            (14, 5, "古陶瓷", 1.4, "历史遗址"),
            (15, 5, "非遗技艺", 1.2, "文化体验"),
            (16, 6, "西泠印社", 1.5, "景点"),
            (17, 6, "文人雅士", 1.3, "景点"),
            (18, 6, "自然景观", 1.0, "自然景观"),
            (19, 7, "茶文化", 1.7, "文化体验"),
            (20, 7, "历史文物", 1.5, "博物馆"),
            (21, 8, "茶文化", 1.6, "茶馆"),
            (22, 8, "休闲体验", 1.2, "茶馆"),
            (23, 9, "徽商文化", 1.5, "文化体验"),
            (24, 9, "徽派建筑", 1.4, "历史建筑"),
            (25, 10, "佛教文化", 1.7, "寺庙"),
            (26, 10, "自然景观", 1.3, "自然景观")
        ]
        
        cursor.executemany(
            "INSERT INTO cultural_tags (id, poi_id, tag, weight, category) VALUES (?, ?, ?, ?, ?)",
            cultural_tags
        )
        
        # 插入用户评论数据
        comments = [
            (1, 1, "断桥人太多！推荐早起6点去，晨雾中的断桥像水墨画。桥东侧200米有家藕粉店超好吃！", "早起,晨雾,人多,美食", 0.7, "景点"),
            (2, 1, "《白蛇传》故事发生地，可以听讲解了解许仙白娘子的故事，冬天来看雪景最美。", "白蛇传,故事,雪景", 0.9, "景点"),
            (3, 2, "雷峰塔落日绝美！建议下午5点去，塔顶能看到西湖全景。旁边有个小众拍照点，塔西侧500米的小亭子人少！", "落日,拍照,全景,人少", 0.8, "景点"),
            (4, 3, "龙井村采茶体验超棒！茶农会教炒茶，记得去'十八棵御茶树'打卡，乾隆钦点的贡茶园！", "采茶,炒茶,御茶树,乾隆", 0.9, "文化体验"),
            (5, 4, "岳飞墓值得一看，'精忠报国'四个大字震撼人心，记得读一读碑文了解岳飞的故事。", "精忠报国,历史,故事", 0.8, "历史古迹"),
            (6, 5, "南宋官窑遗址门票30元，可以亲手做陶器！关联龙井茶文化，古代茶具都是这里烧制的～", "陶器,体验,茶具,历史", 0.7, "历史遗址"),
            (7, 6, "孤山梅花开了！推荐骑行路线：断桥→白堤→孤山，沿途有清代行宫遗址，人少景美！", "梅花,骑行,历史遗迹", 0.9, "景点"),
            (8, 7, "免费博物馆！展示了唐宋茶具，还能体验宋代点茶。馆后茶园适合拍古风照～", "免费,茶具,体验,拍照", 0.8, "博物馆"),
            (9, 8, "雨天必去青藤茶馆！人均60元，窗外是西湖雨景，配龙井茶和茶点，氛围感拉满～", "雨天,龙井茶,氛围,景观", 0.9, "茶馆"),
            (10, 9, "胡雪岩故居展示了清末徽商的辉煌，建筑非常精美，推荐请讲解了解背后的商业传奇。", "徽商,建筑,历史,故事", 0.8, "历史建筑"),
            (11, 10, "灵隐寺香火旺盛，建议避开节假日。寺前的飞来峰石窟值得细看，有宋代以来的石刻。", "佛教,石窟,避开节假日", 0.7, "寺庙")
        ]
        
        cursor.executemany(
            "INSERT INTO comments (id, poi_id, content, keywords, sentiment, category) VALUES (?, ?, ?, ?, ?, ?)",
            comments
        )
        
        conn.commit()
    
    conn.close()

# 初始化数据库和加载数据
init_db()
add_sample_data()

# 自动对POI进行分类
def auto_classify_pois():
    print("开始自动对POI进行分类...")
    try:
        # 获取所有POI数据
        conn = get_db_connection()
        pois = conn.execute('SELECT id, name, description, category, category_type FROM pois').fetchall()
        pois = [dict(poi) for poi in pois]
        
        # poi.py中定义的分类列表
        valid_categories = [
            "自然景观", "历史古迹", "文化场所", "购物区域", "美食街区"
        ]
        
        # 类别颜色映射（与poi.py中保持一致）
        category_colors = {
            "自然景观": "#2c7bb6",
            "历史古迹": "#d7191c",
            "文化场所": "#fdae61",
            "购物区域": "#abd9e9",
            "美食街区": "#66bd63"
        }
        
        # 已分类和待分类的POIs
        already_classified = []
        to_be_classified = []
        
        # 检查哪些POI需要重新分类
        for poi in pois:
            if poi['category_type'] in valid_categories:
                already_classified.append(poi)
            else:
                to_be_classified.append(poi)
        
        # 如果没有需要分类的POI，直接返回
        if not to_be_classified:
            print(f"所有POI已经有正确的分类，共{len(already_classified)}个")
            conn.close()
            return
        
        # 构建系统提示
        system_prompt = f"""
        你是一个旅游景点分类专家。请根据POI的名称和描述，将其分类到以下预定义的类别之一：
        {', '.join(valid_categories)}
        
        每次只返回一个最合适的类别名称，不要提供解释。
        
        分类标准：
        - 自然景观：包括湖泊、公园、山川、植物园等自然景点
        - 历史古迹：包括古塔、古桥、古寺庙、历史遗址等具有历史意义的建筑或地点
        - 文化场所：包括博物馆、艺术馆、文化街区、展览馆等文化体验场所
        - 购物区域：包括商业街、购物中心、特色商店街等
        - 美食街区：以餐饮和美食体验为主的区域
        """
        
        # 逐个调用LLM对每个POI进行分类
        classified_count = 0
        for poi in to_be_classified:
            # 构建用户提示
            user_prompt = f"POI名称：{poi['name']}\n描述：{poi['description']}\n请从以下类别中为这个POI分类：自然景观, 历史古迹, 文化场所, 购物区域, 美食街区"
            
            try:
                # 调用LLM API
                response = client.chat.completions.create(
                    model="deepseek-r1-distill-qwen-32b-250120",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    stream=False
                )
                
                # 从响应中提取分类结果
                content = response.choices[0].message.content.strip()
                
                # 确保分类结果在有效类别中
                if content in valid_categories:
                    category = content
                else:
                    # 如果返回的不是预定义类别，尝试匹配最相近的
                    for valid_cat in valid_categories:
                        if valid_cat in content:
                            category = valid_cat
                            break
                    else:
                        # 如果没有匹配，使用默认类别
                        category = "文化场所"
                
                # 更新数据库
                conn.execute(
                    "UPDATE pois SET category_type = ? WHERE id = ?",
                    (category, poi['id'])
                )
                
                print(f"将POI '{poi['name']}' 分类为 '{category}'")
                classified_count += 1
                
            except Exception as e:
                print(f"分类 '{poi['name']}' 时出错: {str(e)}")
                continue
        
        # 提交所有更改
        conn.commit()
        conn.close()
        
        print(f"成功为 {classified_count} 个POI分类，之前已有 {len(already_classified)} 个POI分类完成")
        
    except Exception as e:
        print(f"POI自动分类过程中出错: {str(e)}")
        import traceback
        traceback.print_exc()

# 在应用启动时自动运行分类
auto_classify_pois()

# ====================== 路由定义 ======================

def render_vue_frontend():
    return render_template('frontend_vue.html')

# 主页路由
@app.route('/')
def index():
    return render_vue_frontend()


@app.route('/index_legacy')
def index_legacy():
    return render_template('index_integrated.html')

# 新增统一界面路由
@app.route('/unified')
def unified_interface():
    return render_vue_frontend()


@app.route('/unified_legacy')
def unified_legacy_interface():
    return render_template('unified.html')


# 空间RAG部分的路由
@app.route('/rag')
def rag_page():
    return render_vue_frontend()


@app.route('/rag_legacy')
def rag_legacy_page():
    return render_template('rag.html')


@app.route('/travel_note')
def travel_note_page():
    return render_vue_frontend()

# 知识图谱部分的路由
@app.route('/knowledge_graph')
def knowledge_graph():
    return render_vue_frontend()


@app.route('/knowledge_graph_legacy')
def knowledge_graph_legacy():
    return render_template('knowledge_graph.html')

# 图表可视化路由 - 使用graph文件夹中的实现
@app.route('/graph')
def graph_visualization():
    return render_vue_frontend()


@app.route('/graph_legacy')
def graph_visualization_legacy():
    return render_template('graph/templates/index.html')
    
# 聊天部分的路由
@app.route('/chat')
def chat_page():
    return render_vue_frontend()


@app.route('/chat_legacy')
def chat_page_legacy():
    return render_template('chat.html')

# ====================== POI数据API ======================

# 获取所有POI数据
@app.route('/api/pois')
def get_pois():
    conn = get_db_connection()
    pois = conn.execute('SELECT * FROM pois').fetchall()
    conn.close()
    
    return jsonify([dict(poi) for poi in pois])


# 空间感知RAG实现类
class SpatialAwareRAG:
    def __init__(self, theme, days, energy):
        self.theme = theme
        self.days = days
        self.energy = energy
        self.execution_log = []
        self.execution_times = {}
        self.pois = []
        self.cultural_tags = []
        self.comments = []
        self.selected_pois = []
        
    def log_step_start(self, step_name):
        self.execution_log.append(f"开始: {step_name}")
        return time.time()
        
    def log_step_end(self, step_name, start_time):
        end_time = time.time()
        execution_time = end_time - start_time
        self.execution_times[step_name] = execution_time
        self.execution_log.append(f"完成: {step_name}, 耗时: {execution_time:.3f}秒")
        return execution_time
    
    # 步骤1: 用户输入与空间感知
    def process_user_input(self):
        start_time = self.log_step_start("用户输入与空间感知")
        
        # 处理用户输入，转换为系统可理解的查询参数
        query_params = {
            'theme': self.theme,
            'days': self.days,
            'energy_level': self.energy
        }
        
        # 设置每天游览时间
        if self.energy == '高':
            self.max_time_per_day = 10 * 60  # 10小时（分钟）
        elif self.energy == '低':
            self.max_time_per_day = 6 * 60   # 6小时（分钟）
        else:
            self.max_time_per_day = 8 * 60   # 8小时（分钟）
            
        self.max_total_time = self.days * self.max_time_per_day
        
        # 模拟空间约束处理
        time.sleep(0.2)  # 模拟处理时间
        
        self.log_step_end("用户输入与空间感知", start_time)
        return query_params
    
    # 步骤2: 空间数据检索
    def retrieve_spatial_data(self):
        start_time = self.log_step_start("空间数据检索")
        
        # 从数据库检索POI点
        conn = get_db_connection()
        cursor = conn.execute('''
            SELECT * FROM pois
        ''')
        self.pois = [dict(poi) for poi in cursor.fetchall()]
        conn.close()
        
        # 模拟空间索引和检索过程
        time.sleep(0.3)  # 模拟处理时间
        
        # 记录结果
        retrieved_poi_count = len(self.pois)
        
        self.log_step_end("空间数据检索", start_time)
        return retrieved_poi_count
    
    # 步骤3: 文化语义检索
    def retrieve_cultural_semantic(self):
        start_time = self.log_step_start("文化语义检索")
        
        # 从数据库获取文化标签
        conn = get_db_connection()
        cursor = conn.execute('''
            SELECT t.*, p.name as poi_name
            FROM cultural_tags t
            JOIN pois p ON t.poi_id = p.id
            WHERE t.tag LIKE ?
        ''', (f'%{self.theme}%',))
        self.cultural_tags = [dict(tag) for tag in cursor.fetchall()]
        
        # 获取评论
        cursor = conn.execute('''
            SELECT c.*, p.name as poi_name
            FROM comments c
            JOIN pois p ON c.poi_id = p.id
        ''')
        self.comments = [dict(comment) for comment in cursor.fetchall()]
        conn.close()
        
        # 提取文化语义特征
        cultural_features = {}
        
        # 基于标签的特征提取
        for tag in self.cultural_tags:
            poi_id = tag['poi_id']
            if poi_id not in cultural_features:
                cultural_features[poi_id] = {
                    'tag_count': 0,
                    'total_weight': 0,
                    'tags': []
                }
            cultural_features[poi_id]['tag_count'] += 1
            cultural_features[poi_id]['total_weight'] += tag['weight']
            cultural_features[poi_id]['tags'].append(tag['tag'])
        
        # 基于评论的特征提取
        for comment in self.comments:
            poi_id = comment['poi_id']
            if poi_id in cultural_features:
                if 'sentiment_avg' not in cultural_features[poi_id]:
                    cultural_features[poi_id]['sentiment_avg'] = 0
                    cultural_features[poi_id]['comment_count'] = 0
                
                cultural_features[poi_id]['sentiment_avg'] += comment['sentiment']
                cultural_features[poi_id]['comment_count'] += 1
        
        # 计算平均情感得分
        for poi_id in cultural_features:
            if 'comment_count' in cultural_features[poi_id] and cultural_features[poi_id]['comment_count'] > 0:
                cultural_features[poi_id]['sentiment_avg'] /= cultural_features[poi_id]['comment_count']
        
        self.cultural_features = cultural_features
        
        # 模拟语义处理
        time.sleep(0.4)  # 模拟处理时间
        
        tag_count = len(self.cultural_tags)
        comment_count = len(self.comments)
        
        self.log_step_end("文化语义检索", start_time)
        return tag_count, comment_count
    
    # 步骤4: 多模态融合排序
    def multimodal_fusion_ranking(self):
        start_time = self.log_step_start("多模态融合排序")
        
        # 为每个POI计算综合得分
        poi_scores = {}
        
        # 中心点设为第一个POI或默认位置
        center_lat = 30.2500  # 杭州西湖中心点约为 30.25, 120.15
        center_lon = 120.1500
        
        # 空间距离权重
        distance_weight = 0.3
        
        # 文化相关性权重
        cultural_weight = 0.4
        
        # 评分与价格权重
        rating_weight = 0.2
        price_weight = 0.1
        
        # 对每个POI计算综合得分
        for poi in self.pois:
            poi_id = poi['id']
            score = 0
            
            # 1. 计算空间距离分数（距离越近，分数越高）
            dist = self.haversine_distance(center_lat, center_lon, poi['latitude'], poi['longitude'])
            # 归一化距离为0-1之间的分数，距离越近分数越高
            max_dist = 10.0  # 假设最大考虑距离为10公里
            distance_score = 1 - min(dist / max_dist, 1)
            
            # 2. 文化相关性分数
            cultural_score = 0
            if poi_id in self.cultural_features:
                # 标签数量和权重贡献
                tag_weight = self.cultural_features[poi_id]['total_weight']
                # 标签与主题的相关性（假设已在文化标签查询时过滤）
                theme_relevance = 1.0 if any(self.theme in tag for tag in self.cultural_features[poi_id]['tags']) else 0.5
                # 情感得分贡献
                sentiment_score = self.cultural_features[poi_id].get('sentiment_avg', 0.5)
                
                cultural_score = (tag_weight * theme_relevance * sentiment_score) / 3.0
                # 归一化为0-1
                cultural_score = min(cultural_score, 1.0)
            
            # 3. 评分分数（已经是0-5之间，归一化为0-1）
            rating_score = poi['rating'] / 5.0
            
            # 4. 价格分数（门票越便宜分数越高）
            max_price = 100  # 假设最高门票为100元
            price_score = 1 - min(poi['ticket_price'] / max_price, 1)
            
            # 计算综合得分
            score = (
                distance_weight * distance_score +
                cultural_weight * cultural_score +
                rating_weight * rating_score +
                price_weight * price_score
            )
            
            poi_scores[poi_id] = {
                'poi': poi,
                'score': score,
                'components': {
                    'distance': distance_score,
                    'cultural': cultural_score,
                    'rating': rating_score,
                    'price': price_score
                }
            }
        
        # 按分数降序排序
        sorted_pois = sorted(
            poi_scores.values(), 
            key=lambda x: x['score'], 
            reverse=True
        )
        
        # 模拟处理时间
        time.sleep(0.2)
        
        # 贪心算法选择POI
        self.selected_pois = []
        total_time = 0
        
        for poi_data in sorted_pois:
            poi = poi_data['poi']
            visit_time = poi['visit_time']
            
            # 考虑交通时间（简化处理，假设每个景点间30分钟）
            if self.selected_pois:
                visit_time += 30
            
            if total_time + visit_time <= self.max_total_time:
                self.selected_pois.append(dict(poi))
                total_time += visit_time
        
        selected_count = len(self.selected_pois)
        
        self.log_step_end("多模态融合排序", start_time)
        return selected_count, sorted_pois[:3]
    
    # 步骤5: 大模型增强生成
    def llm_enhancement(self):
        start_time = self.log_step_start("大模型增强生成")
        
        # 为每个POI生成文化解说
        for poi in self.selected_pois:
            poi['cultural_description'] = generate_cultural_description(poi)
        
        # 记录解说生成的信息
        desc_lengths = [len(poi['cultural_description']) for poi in self.selected_pois]
        avg_length = sum(desc_lengths) / len(desc_lengths) if desc_lengths else 0
        total_tokens = sum(len(desc.split()) for desc in [poi['cultural_description'] for poi in self.selected_pois])
        
        # 模拟LLM处理时间
        time.sleep(0.5)
        
        self.log_step_end("大模型增强生成", start_time)
        return len(self.selected_pois), total_tokens
    
    # 步骤6: 路线规划与可视化
    def route_planning(self):
        start_time = self.log_step_start("路线规划与可视化")
        
        # 按天分组路线
        self.routes = []
        current_day = []
        current_day_time = 0
        
        for poi in self.selected_pois:
            visit_time = poi['visit_time']
            transport_time = 30 if current_day else 0
            
            if current_day_time + visit_time + transport_time <= self.max_time_per_day:
                current_day.append(poi)
                current_day_time += visit_time + transport_time
            else:
                self.routes.append(current_day)
                current_day = [poi]
                current_day_time = poi['visit_time']
        
        if current_day:
            self.routes.append(current_day)
        
        # 计算总游览时间
        total_visit_time = sum(poi['visit_time'] for poi in self.selected_pois)
        # 计算交通时间
        transport_time = 30 * (len(self.selected_pois) - len(self.routes))
        # 总时间
        total_time = total_visit_time + transport_time
        
        # 模拟路线规划处理
        time.sleep(0.3)
        
        self.log_step_end("路线规划与可视化", start_time)
        return len(self.routes), len(self.selected_pois), f"{total_time // 60}小时{total_time % 60}分钟"
    
    # 执行完整RAG流程
    def execute_full_rag_pipeline(self):
        # 记录开始时间
        pipeline_start = time.time()
        
        # 步骤1: 用户输入与空间感知
        query_params = self.process_user_input()
        
        # 步骤2: 空间数据检索
        retrieved_poi_count = self.retrieve_spatial_data()
        
        # 步骤3: 文化语义检索
        tag_count, comment_count = self.retrieve_cultural_semantic()
        
        # 步骤4: 多模态融合排序
        selected_count, top_pois = self.multimodal_fusion_ranking()
        
        # 步骤5: 大模型增强生成
        desc_count, total_tokens = self.llm_enhancement()
        
        # 步骤6: 路线规划与可视化
        days_count, poi_count, total_time = self.route_planning()
        
        # 计算总执行时间
        pipeline_end = time.time()
        total_execution_time = pipeline_end - pipeline_start
        
        # 构建执行结果摘要
        pipeline_summary = {
            "total_execution_time": total_execution_time,
            "step_times": self.execution_times,
            "steps_data": {
                "user_input": {
                    "theme": self.theme,
                    "days": self.days,
                    "energy": self.energy
                },
                "spatial_retrieval": {
                    "retrieved_pois": retrieved_poi_count
                },
                "cultural_semantic": {
                    "tag_count": tag_count,
                    "comment_count": comment_count
                },
                "multimodal_fusion": {
                    "selected_count": selected_count,
                    "top_pois": [p['poi']['name'] for p in top_pois]
                },
                "llm_enhancement": {
                    "description_count": desc_count,
                    "total_tokens": total_tokens
                },
                "route_planning": {
                    "days_count": days_count,
                    "poi_count": poi_count,
                    "total_time": total_time
                }
            },
            "routes": self.routes
        }
        
        return pipeline_summary

    # 计算两点之间的Haversine距离（公里）
    def haversine_distance(self, lat1, lon1, lat2, lon2):
        # 将经纬度转换为弧度
        lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
        
        # Haversine公式
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))
        r = 6371  # 地球平均半径（公里）
        
        return c * r
# 获取RAG流程数据
@app.route('/api/rag_flow', methods=['POST'])
def get_rag_flow():
    data = request.json
    theme = data.get('theme', '茶文化')
    days = int(data.get('days', 1))
    energy = data.get('energy', '中等')
    
    # 创建空间感知RAG实例并执行
    rag = SpatialAwareRAG(theme, days, energy)
    result = rag.execute_full_rag_pipeline()
    
    # 构建前端友好的响应格式
    response = {
        "steps": [
            {
                "name": "用户输入与空间感知",
                "description": f"接收到用户主题：{theme}，{days}天，{energy}强度",
                "status": "completed",
                "time": f"{result['step_times'].get('用户输入与空间感知', 0):.1f}s",
                "data": result["steps_data"]["user_input"]
            },
            {
                "name": "空间数据检索",
                "description": f"从数据库检索相关POI点",
                "status": "completed",
                "time": f"{result['step_times'].get('空间数据检索', 0):.1f}s",
                "data": result["steps_data"]["spatial_retrieval"]
            },
            {
                "name": "文化语义检索",
                "description": "提取文化标签和用户评论",
                "status": "completed",
                "time": f"{result['step_times'].get('文化语义检索', 0):.1f}s",
                "data": result["steps_data"]["cultural_semantic"]
            },
            {
                "name": "多模态融合排序",
                "description": "融合地理和文化数据",
                "status": "completed",
                "time": f"{result['step_times'].get('多模态融合排序', 0):.1f}s",
                "data": result["steps_data"]["multimodal_fusion"]
            },
            {
                "name": "大模型增强生成",
                "description": "生成富有文化深度的讲解",
                "status": "completed",
                "time": f"{result['step_times'].get('大模型增强生成', 0):.1f}s",
                "data": result["steps_data"]["llm_enhancement"]
            },
            {
                "name": "路线规划与可视化",
                "description": "根据时间和体力约束规划路线",
                "status": "completed",
                "time": f"{result['step_times'].get('路线规划与可视化', 0):.1f}s",
                "data": result["steps_data"]["route_planning"]
            }
        ],
        "total_time": f"{result['total_execution_time']:.1f}s",
        "theme": theme,
        "routes": result["routes"]
    }
    
    return jsonify(response)

# 根据文化主题获取路线
@app.route('/api/routes', methods=['POST'])
def get_routes():
    data = request.json
    theme = data.get('theme', '茶文化')  # 默认茶文化主题
    days = data.get('days', 1)  # 默认1天行程
    energy = data.get('energy', '中等')  # 默认中等体力值
    
    # 创建空间感知RAG实例并执行
    rag = SpatialAwareRAG(theme, days, energy)
    result = rag.execute_full_rag_pipeline()
    
    # 返回路线结果
    return jsonify({
        'theme': theme,
        'days': days,
        'energy': energy,
        'routes': result['routes']
    })

def normalize_routes_for_map(routes):
    normalized_routes = []
    points = []

    for day_index, day_route in enumerate(routes or []):
        normalized_day = []
        for poi_index, poi in enumerate(day_route or []):
            try:
                latitude = float(poi.get('latitude'))
                longitude = float(poi.get('longitude'))
            except (TypeError, ValueError):
                continue

            normalized_poi = {
                "id": poi.get('id') or f"{day_index}-{poi_index}",
                "name": str(poi.get('name', '未命名景点')),
                "description": str(poi.get('description', '') or ''),
                "cultural_description": str(poi.get('cultural_description', '') or ''),
                "latitude": latitude,
                "longitude": longitude,
                "day_index": day_index,
                "poi_index": poi_index,
            }
            normalized_day.append(normalized_poi)
            points.append((latitude, longitude))

        if normalized_day:
            normalized_routes.append(normalized_day)

    if points:
        center_lat = sum(lat for lat, _ in points) / len(points)
        center_lng = sum(lng for _, lng in points) / len(points)
        zoom = 13
    else:
        center_lat = 30.2741
        center_lng = 120.1551
        zoom = 12

    return {
        "routes": normalized_routes,
        "center": {
            "latitude": center_lat,
            "longitude": center_lng,
        },
        "zoom": zoom,
        "poi_count": len(points),
    }


def build_folium_map_html(routes):
    normalized = normalize_routes_for_map(routes)
    center = normalized["center"]

    m = folium.Map(
        location=[center["latitude"], center["longitude"]],
        zoom_start=normalized["zoom"],
        tiles=None
    )

    amap_url = 'https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}'
    folium.TileLayer(
        tiles=amap_url,
        attr='&copy; <a href="https://www.amap.com/">高德地图</a>',
        name='高德地图',
        overlay=False,
        control=True
    ).add_to(m)

    amap_satellite_url = 'https://webst01.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}'
    folium.TileLayer(
        tiles=amap_satellite_url,
        attr='&copy; <a href="https://www.amap.com/">高德卫星图</a>',
        name='高德卫星图',
        overlay=False,
        control=True
    ).add_to(m)

    folium.LayerControl().add_to(m)

    colors = ['red', 'blue', 'green', 'purple', 'orange']
    for day_index, day_route in enumerate(normalized["routes"]):
        color = colors[day_index % len(colors)]

        for poi_index, poi in enumerate(day_route):
            popup_content = f"<b>{escape(poi['name'])}</b><br>{escape(poi.get('description', ''))}"
            if poi.get('cultural_description'):
                popup_content += f"<br><br>{escape(poi['cultural_description'])}"

            tooltip_content = f"第{day_index+1}天 - 景点{poi_index+1}: {poi['name']}"

            folium.Marker(
                [poi['latitude'], poi['longitude']],
                popup=popup_content,
                tooltip=tooltip_content,
                icon=folium.Icon(color=color, icon='info-sign')
            ).add_to(m)

            if poi_index > 0:
                prev_poi = day_route[poi_index-1]
                folium.PolyLine(
                    [
                        (prev_poi['latitude'], prev_poi['longitude']),
                        (poi['latitude'], poi['longitude']),
                    ],
                    color=color,
                    weight=3,
                    opacity=0.7,
                    dash_array='5, 10'
                ).add_to(m)

    return m.get_root().render()


def build_baidu_map_html(routes, fallback_map_url: str = ""):
    baidu_ak = get_baidu_map_ak()
    if not baidu_ak:
        raise ValueError("未配置百度地图 AK，无法启用百度地图 JS API。")

    payload = normalize_routes_for_map(routes)
    payload_json = json.dumps(payload, ensure_ascii=False)
    template = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>路线地图</title>
  <style>
    html, body, #baidu-map-root {
      width: 100%;
      height: 100%;
      margin: 0;
      padding: 0;
      background: #f3f6fb;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    .map-watermark {
      position: absolute;
      top: 12px;
      left: 12px;
      z-index: 2;
      display: none;
      align-items: flex-start;
      gap: 10px;
      max-width: min(360px, calc(100% - 24px));
      padding: 10px 12px;
      border-radius: 18px;
      background: rgba(255, 255, 255, 0.92);
      box-shadow: 0 12px 30px rgba(15, 23, 42, 0.14);
      color: #0f172a;
      font-size: 12px;
      backdrop-filter: blur(12px);
    }
    .map-watermark.is-visible {
      display: flex;
    }
    .map-watermark-copy {
      min-width: 0;
    }
    .map-watermark strong {
      display: block;
      font-size: 13px;
    }
    .map-watermark button {
      flex: 0 0 auto;
      width: 24px;
      height: 24px;
      border: none;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.08);
      color: #0f172a;
      font-size: 14px;
      line-height: 24px;
      cursor: pointer;
    }
    .info-window {
      max-width: 280px;
      line-height: 1.6;
      color: #1f2937;
      font-size: 13px;
    }
    .info-window h4 {
      margin: 0 0 8px;
      font-size: 15px;
      color: #111827;
    }
    .info-window p {
      margin: 0;
      color: #4b5563;
    }
    #fallback-map {
      display: none;
      width: 100%;
      height: 100%;
      border: none;
    }
  </style>
</head>
<body>
  <div id="map-watermark" class="map-watermark">
    <div class="map-watermark-copy">
      <strong id="map-provider-name">高德地图兼容模式</strong>
      <span id="map-provider-note">百度地图不可用时，自动回退到底图模式</span>
    </div>
    <button id="map-watermark-close" type="button" aria-label="关闭提示">×</button>
  </div>
  <div id="baidu-map-root"></div>
  <iframe id="fallback-map" title="地图回退"></iframe>
  <script>
    window._BMapSecurityConfig = {
      ...(window._BMapSecurityConfig || {}),
      serviceHost: `${window.location.origin}/baidu_proxy/service`
    };
    const payload = __MAP_PAYLOAD__;
    const baiduScriptUrl = "__BAIDU_SCRIPT_URL__";
    const debugSessionId = "__MAP_DEBUG_SESSION__";
    const colors = ['#2563eb', '#f97316', '#16a34a', '#7c3aed', '#dc2626'];
    const mapWatermark = document.getElementById('map-watermark');
    const mapWatermarkClose = document.getElementById('map-watermark-close');
    const fallbackMap = document.getElementById('fallback-map');
    const fallbackMapUrl = "__FALLBACK_MAP_URL__";
    const mapProviderName = document.getElementById('map-provider-name');
    const mapProviderNote = document.getElementById('map-provider-note');
    let fallbackActivated = false;

    function reportDebug(type, extra = {}) {
      const body = JSON.stringify({
        session_id: debugSessionId,
        type,
        page_url: window.location.href,
        page_referrer: document.referrer,
        has_bmap: !!window.BMap,
        bmap_type: typeof window.BMap,
        bmap_map_type: window.BMap ? typeof window.BMap.Map : 'undefined',
        user_agent: navigator.userAgent,
        timestamp_ms: Date.now(),
        ...extra
      });

      try {
        if (navigator.sendBeacon) {
          const blob = new Blob([body], { type: 'application/json' });
          if (navigator.sendBeacon('/api/map_client_debug', blob)) {
            return;
          }
        }
      } catch (error) {
        console.warn('sendBeacon 调试上报失败:', error);
      }

      fetch('/api/map_client_debug', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        keepalive: true
      }).catch(() => {});
    }

    function loadBaiduScript() {
      return new Promise((resolve, reject) => {
        if (window.BMap && typeof BMap.Map === 'function') {
          reportDebug('script_already_ready');
          resolve();
          return;
        }

        const existing = document.getElementById('baidu-map-sdk');
        if (existing) {
          existing.addEventListener('load', () => {
            if (window.BMap && typeof BMap.Map === 'function') {
              reportDebug('script_existing_loaded');
              resolve();
            } else {
              reportDebug('script_existing_missing_bmap');
              reject(new Error('script_existing_missing_bmap'));
            }
          }, { once: true });
          existing.addEventListener('error', () => {
            reportDebug('script_existing_error');
            reject(new Error('script_existing_error'));
          }, { once: true });
          return;
        }

        const script = document.createElement('script');
        script.id = 'baidu-map-sdk';
        script.src = baiduScriptUrl;
        script.async = true;
        script.defer = true;
        script.onload = () => {
          reportDebug('script_onload');
          if (window.BMap && typeof BMap.Map === 'function') {
            reportDebug('bmap_ready_after_onload');
            resolve();
            return;
          }
          reportDebug('script_loaded_without_bmap');
          reject(new Error('script_loaded_without_bmap'));
        };
        script.onerror = () => {
          reportDebug('script_onerror', { script_src: baiduScriptUrl });
          reject(new Error('script_onerror'));
        };
        document.head.appendChild(script);

        window.setTimeout(() => {
          if (!(window.BMap && typeof BMap.Map === 'function')) {
            reportDebug('script_timeout', { script_src: baiduScriptUrl });
            reject(new Error('script_timeout'));
          }
        }, 10000);
      });
    }

    function activateFallback(reason) {
      if (fallbackActivated) {
        return;
      }
      fallbackActivated = true;
      if (reason) {
        console.warn(reason);
      }
      reportDebug('fallback_activated', { reason });
      document.getElementById('baidu-map-root').style.display = 'none';
      if (mapWatermark) {
        mapWatermark.classList.add('is-visible');
      }
      if (mapProviderName) {
        mapProviderName.textContent = '高德地图兼容模式';
      }
      if (mapProviderNote) {
        mapProviderNote.textContent = '百度地图不可用时，自动回退到底图模式';
      }
      if (fallbackMap && fallbackMapUrl) {
        fallbackMap.style.display = 'block';
        fallbackMap.src = `${fallbackMapUrl}${fallbackMapUrl.includes('?') ? '&' : '?'}ts=${Date.now()}`;
      }
    }

    if (mapWatermarkClose) {
      mapWatermarkClose.addEventListener('click', () => {
        if (mapWatermark) {
          mapWatermark.classList.remove('is-visible');
        }
        reportDebug('fallback_banner_closed');
      });
    }

    window.addEventListener('error', (event) => {
      reportDebug('window_error', {
        message: event.message || '',
        source: event.filename || '',
        lineno: event.lineno || 0,
        colno: event.colno || 0
      });
    });

    window.addEventListener('unhandledrejection', (event) => {
      reportDebug('unhandled_rejection', {
        reason: String(event.reason || '')
      });
    });

    function escapeHtml(value) {
      return String(value || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function chunk(items, size) {
      const result = [];
      for (let index = 0; index < items.length; index += size) {
        result.push(items.slice(index, index + size));
      }
      return result;
    }

    function translatePoints(rawPoints) {
      return new Promise((resolve) => {
        if (!rawPoints.length || !window.BMap || typeof BMap.Convertor !== 'function') {
          resolve(rawPoints);
          return;
        }

        const convertor = new BMap.Convertor();
        const batches = chunk(rawPoints, 10);
        const translated = [];

        const walk = (batchIndex) => {
          if (batchIndex >= batches.length) {
            resolve(translated.length === rawPoints.length ? translated : rawPoints);
            return;
          }

          convertor.translate(batches[batchIndex], 3, 5, function(data) {
            if (data && data.status === 0 && Array.isArray(data.points)) {
              translated.push(...data.points);
            } else {
              translated.push(...batches[batchIndex]);
            }
            walk(batchIndex + 1);
          });
        };

        walk(0);
      });
    }

    function createInfoWindow(poi, dayIndex, poiIndex) {
      const description = escapeHtml(poi.description || poi.cultural_description || '暂无详细介绍');
      const content = `
        <div class="info-window">
          <h4>第${dayIndex + 1}天 · 第${poiIndex + 1}站 · ${escapeHtml(poi.name)}</h4>
          <p>${description}</p>
        </div>
      `;
      return new BMap.InfoWindow(content, { width: 280 });
    }

    async function renderRoutes(map) {
      const flattened = [];
      payload.routes.forEach((dayRoute, dayIndex) => {
        dayRoute.forEach((poi, poiIndex) => {
          flattened.push({ poi, dayIndex, poiIndex });
        });
      });

      if (!flattened.length) {
        return;
      }

      const rawPoints = flattened.map((item) => new BMap.Point(item.poi.longitude, item.poi.latitude));
      const translatedPoints = await translatePoints(rawPoints);
      const allPoints = [];

      let cursor = 0;
      payload.routes.forEach((dayRoute, dayIndex) => {
        const dayPoints = [];

        dayRoute.forEach((poi, poiIndex) => {
          const point = translatedPoints[cursor] || rawPoints[cursor];
          cursor += 1;

          dayPoints.push(point);
          allPoints.push(point);

          const marker = new BMap.Marker(point);
          marker.setTitle(poi.name);
          map.addOverlay(marker);

          const label = new BMap.Label(`${dayIndex + 1}-${poiIndex + 1} ${poi.name}`, {
            position: point,
            offset: new BMap.Size(16, -16)
          });
          label.setStyle({
            color: '#0f172a',
            background: 'rgba(255,255,255,0.92)',
            border: '1px solid rgba(148,163,184,0.35)',
            borderRadius: '999px',
            padding: '4px 10px',
            fontSize: '12px',
            boxShadow: '0 8px 18px rgba(15,23,42,0.12)'
          });
          map.addOverlay(label);

          const infoWindow = createInfoWindow(poi, dayIndex, poiIndex);
          marker.addEventListener('click', () => {
            map.openInfoWindow(infoWindow, point);
          });
        });

        if (dayPoints.length > 1) {
          const polyline = new BMap.Polyline(dayPoints, {
            strokeColor: colors[dayIndex % colors.length],
            strokeWeight: 6,
            strokeOpacity: 0.86
          });
          map.addOverlay(polyline);
        }
      });

      if (allPoints.length === 1) {
        map.centerAndZoom(allPoints[0], 15);
      } else if (allPoints.length > 1) {
        map.setViewport(allPoints);
      }
      reportDebug('render_routes_ok', { poi_count: flattened.length });
    }

    function bootstrapMap() {
      reportDebug('bootstrap_start', { script_src: baiduScriptUrl });
      loadBaiduScript()
        .then(() => {
          const map = new BMap.Map('baidu-map-root');
          const defaultPoint = new BMap.Point(payload.center.longitude, payload.center.latitude);
          map.centerAndZoom(defaultPoint, payload.zoom || 12);
          map.enableScrollWheelZoom(true);
          map.addControl(new BMap.NavigationControl());
          map.addControl(new BMap.ScaleControl());
          reportDebug('map_constructed');

          renderRoutes(map).catch((error) => {
            console.error('百度地图渲染失败:', error);
            reportDebug('render_routes_error', { reason: String(error && error.message ? error.message : error) });
            activateFallback('百度地图路线渲染失败，已静默回退到高德底图。');
          });
        })
        .catch((error) => {
          reportDebug('bootstrap_failed', { reason: String(error && error.message ? error.message : error) });
          activateFallback('百度地图脚本未正确初始化，已静默回退到高德底图。');
        });
    }

    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', bootstrapMap);
    } else {
      bootstrapMap();
    }
  </script>
</body>
</html>
"""

    return (
        template
        .replace("__MAP_PAYLOAD__", payload_json)
        .replace("__BAIDU_SCRIPT_URL__", f"/baidu_proxy/api?v=3.0&ak={baidu_ak}")
        .replace("__MAP_DEBUG_SESSION__", escape(f"map-{int(time.time() * 1000)}-{random.randint(1000, 9999)}", quote=True))
        .replace("__FALLBACK_MAP_URL__", escape(fallback_map_url, quote=True))
    )


def save_map_html(map_html, map_file: str = 'route_map.html'):
    static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
    if not os.path.exists(static_dir):
        os.makedirs(static_dir)

    map_path = os.path.join(static_dir, map_file)
    with open(map_path, 'w', encoding='utf-8') as file:
        file.write(map_html)
    return map_file


@app.route('/map_view/<path:map_file>')
def serve_live_map(map_file):
    allowed_files = {'route_map.html', 'route_map_fallback.html'}
    if map_file not in allowed_files:
        abort(404)

    static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
    response = send_from_directory(static_dir, map_file)
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


@app.route('/baidu_proxy/api')
def baidu_proxy_api():
    query = build_query_string(request.args)
    remote_url = f"https://api.map.baidu.com/api?{query}"
    try:
        body, content_type = fetch_remote_text(remote_url)
    except (HTTPError, URLError, TimeoutError) as error:
        return Response(f"/* baidu proxy api failed: {error} */", status=502, mimetype="text/javascript")

    rewritten = (
        body
        .replace("https://api.map.baidu.com/getscript?", "/baidu_proxy/getscript?")
        .replace("http://api.map.baidu.com/getscript?", "/baidu_proxy/getscript?")
        .replace("//api.map.baidu.com/getscript?", "/baidu_proxy/getscript?")
    )
    response = Response(rewritten, mimetype="text/javascript")
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return response


@app.route('/baidu_proxy/getscript')
def baidu_proxy_getscript():
    query = build_query_string(request.args)
    remote_url = f"https://api.map.baidu.com/getscript?{query}"
    try:
        body, content_type = fetch_remote_text(remote_url)
    except (HTTPError, URLError, TimeoutError) as error:
        return Response(f"/* baidu proxy getscript failed: {error} */", status=502, mimetype="text/javascript")

    response = Response(body, mimetype="text/javascript")
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return response


@app.route('/baidu_proxy/service')
def baidu_proxy_service():
    query = build_query_string(request.args)
    remote_url = f"https://api.map.baidu.com/?{query}"
    try:
        body, content_type = fetch_remote_text(remote_url)
    except (HTTPError, URLError, TimeoutError) as error:
        return Response(f"/* baidu proxy service failed: {error} */", status=502, mimetype="text/javascript")

    response = Response(body, mimetype="text/javascript")
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return response


@app.route('/api/map_config')
def get_map_config():
    provider = get_map_provider()
    return jsonify({
        "provider": provider,
        "requested_provider": get_requested_map_provider(),
        "baidu_ak_configured": bool(get_baidu_map_ak()),
    })


@app.route('/api/map_client_debug', methods=['POST'])
def map_client_debug():
    payload = request.get_json(silent=True) or {}
    event = {
        "received_at": int(time.time()),
        "remote_addr": request.headers.get("X-Forwarded-For", request.remote_addr or ""),
        "referer": request.headers.get("Referer", ""),
        "user_agent": request.headers.get("User-Agent", ""),
        **payload,
    }
    append_map_debug_event(event)
    return jsonify({"ok": True})


@app.route('/api/map_client_debug/latest')
def map_client_debug_latest():
    limit = min(max(int(request.args.get("limit", 30)), 1), 200)
    return jsonify({"events": read_recent_map_debug_events(limit)})


# 生成地图可视化
@app.route('/api/map', methods=['POST'])
def generate_map():
    data = request.json or {}
    routes = data.get('routes', [])
    provider = get_map_provider()
    requested_provider = get_requested_map_provider()

    try:
        if provider == "baidu_js":
            fallback_html = build_folium_map_html(routes)
            fallback_map_file = save_map_html(fallback_html, 'route_map_fallback.html')
            map_html = build_baidu_map_html(routes, f"/map_view/{fallback_map_file}")
        else:
            map_html = build_folium_map_html(routes)

        map_file = save_map_html(map_html)
        return jsonify({
            "map_url": f"/map_view/{map_file}",
            "map_html": map_html,
            "map_provider": provider,
            "requested_provider": requested_provider,
            "baidu_ak_configured": bool(get_baidu_map_ak()),
        })
    except Exception as e:
        print(f"生成地图时出错: {str(e)}")

        if provider == "baidu_js":
            try:
                fallback_html = build_folium_map_html(routes)
                map_file = save_map_html(fallback_html)
                return jsonify({
                    "map_url": f"/map_view/{map_file}",
                    "map_html": fallback_html,
                    "map_provider": "folium_amap",
                    "requested_provider": requested_provider,
                    "baidu_ak_configured": bool(get_baidu_map_ak()),
                    "warning": f"百度地图渲染失败，已自动回退到高德底图: {str(e)}",
                })
            except Exception as fallback_error:
                print(f"百度地图回退也失败: {str(fallback_error)}")

        return jsonify({
            "error": str(e),
            "map_url": "",
            "map_provider": provider,
            "requested_provider": requested_provider,
            "baidu_ak_configured": bool(get_baidu_map_ak()),
        })



# 用于生成文化解说的辅助函数
def generate_cultural_description(poi):
    # 预设文化解说
    preset_descriptions = {
        "西湖断桥": "断桥因《白蛇传》而闻名，是西湖爱情文化的象征。传说许仙与白娘子在此相遇，留下千古佳话。每到冬季，断桥积雪更是形成'断桥残雪'的绝美景观，为西湖十景之一。桥的东侧曾是城郊接壤处，商贸繁荣，至今周边仍有许多历史悠久的杭帮美食小店。",
        "雷峰塔": "雷峰塔建于北宋咸平三年(公元1000年)，是吴越国王钱俶为庆祝夫人黄氏得子而建。塔与《白蛇传》中白娘子被法海压在塔下的故事紧密相连，象征着对自由爱情的追求。现今的雷峰塔是2002年重建的，塔内收藏有大量佛教文物和出土文献，是了解南宋佛教文化和建筑艺术的重要场所。",
        "龙井村": "龙井村是西湖龙井茶的原产地，有'春风满面茶飘香'之美誉。村中最著名的是'十八棵御茶树'，相传为乾隆皇帝游览西湖时亲自册封的贡茶树。每年春季，这里举行传统茶文化活动，游客可以参与采茶、炒茶等体验，深入了解中国茶道文化的精髓，感受'一览众山小'的茶园风光。"
    }
    
    name = poi['name']
    description = poi['description']
    
    # 获取景点文化标签
    conn = get_db_connection()
    cursor = conn.execute('''
        SELECT tag FROM cultural_tags 
        WHERE poi_id = ?
    ''', (poi['id'],))
    tags = [row['tag'] for row in cursor.fetchall()]
    conn.close()
    
    # 如果有预设描述，则使用预设；否则生成一个通用描述
    return preset_descriptions.get(name, f"{name}是杭州著名的{poi['category']}景点，{description}。这里蕴含着丰富的{', '.join(tags)}等文化元素，是了解杭州历史文化的重要窗口。游览时可以深入体验当地特色，感受杭州的独特魅力。建议花费{poi['visit_time']}分钟细细品味这里的文化底蕴。")

# 分析评论关键词
@app.route('/api/analyze_comments')
def analyze_comments():
    # 手动指定5个热门杭州景点及其热度
    top_attractions = [
        ("西湖", 10),           # 最热门
        ("灵隐寺", 8),
        ("西湖断桥", 7),
        ("雷峰塔", 6),
        ("龙井村", 5)
    ]
    
    return jsonify({
        "keywords": [{"keyword": k, "count": c} for k, c in top_attractions]
    })

# ====================== 知识图谱API ======================

# 读取POI数据
def load_pois_for_graph():
    # 从数据库读取POI数据
    conn = get_db_connection()
    pois = conn.execute('SELECT *, category_type FROM pois').fetchall()
    pois = [dict(poi) for poi in pois]
    
    # 为每个POI添加额外属性
    for poi in pois:
        # 添加默认值
        poi["reviews"] = random.randint(100, 1000)
        poi["popularity"] = random.randint(60, 95)
        poi["address"] = f"浙江省杭州市西湖区{poi['name']}附近"
        poi["opening_hours"] = "全天开放" if poi["ticket_price"] == 0 else "08:30-17:30"
        poi["best_season"] = "四季皆宜"
        poi["historical_significance"] = f"{poi['name']}有着丰富的历史文化背景，是杭州著名的{poi['category']}。"
        poi["image"] = f"static/images/{poi['id']}.jpg"
        poi["year"] = 2010 + random.randint(0, 10)
    
    # 增加分类信息
    categories = [
        {"name": "自然景观", "color": "#2c7bb6", "icon": "tree"},
        {"name": "历史古迹", "color": "#d7191c", "icon": "landmark"},
        {"name": "文化场所", "color": "#fdae61", "icon": "museum"},
        {"name": "购物区域", "color": "#abd9e9", "icon": "store"},
        {"name": "美食街区", "color": "#66bd63", "icon": "utensils"},
        {"name": "景点", "color": "#2c7bb6", "icon": "tree"},
        {"name": "古迹", "color": "#d7191c", "icon": "landmark"},
        {"name": "文化体验", "color": "#fdae61", "icon": "museum"},
        {"name": "历史遗址", "color": "#66bd63", "icon": "archway"},
        {"name": "博物馆", "color": "#fdae61", "icon": "museum"},
        {"name": "茶馆", "color": "#fee08b", "icon": "coffee"},
        {"name": "历史建筑", "color": "#f46d43", "icon": "home"},
        {"name": "寺庙", "color": "#d73027", "icon": "place-of-worship"}
    ]
    
    conn.close()
    return pois, categories

# 使用DeepSeek LLM对POI实体进行分类
@app.route('/api/classify_pois', methods=['POST'])
def classify_pois():
    try:
        # 获取所有POI数据
        conn = get_db_connection()
        pois = conn.execute('SELECT id, name, description, category FROM pois').fetchall()
        pois = [dict(poi) for poi in pois]
        
        # 预定义的分类列表
        valid_categories = [
            "景点", "古迹", "文化体验", "历史古迹", "历史遗址", 
            "自然景观", "博物馆", "茶馆", "历史建筑", "寺庙"
        ]
        
        # 已分类和待分类的POIs
        already_classified = []
        to_be_classified = []
        
        # 检查哪些POI需要重新分类
        for poi in pois:
            if poi['category'] in valid_categories and poi['category'] != "景点":
                already_classified.append(poi)
            else:
                to_be_classified.append(poi)
        
        # 如果没有需要分类的POI，直接返回结果
        if not to_be_classified:
            return jsonify({
                "status": "success",
                "message": "所有POI已经有正确的分类",
                "classified_count": 0,
                "already_classified": len(already_classified)
            })
        
        # 构建系统提示
        system_prompt = f"""
        你是一个旅游数据分析专家。请根据POI的名称和描述，将其分类到以下预定义的类别之一：
        {', '.join(valid_categories)}
        
        每次只返回一个最合适的类别名称，不需要解释。请确保分类准确，考虑中国传统文化和旅游特点。
        """
        
        # 逐个调用LLM对每个POI进行分类
        classified_count = 0
        for poi in to_be_classified:
            # 构建用户提示
            user_prompt = f"POI名称：{poi['name']}\n描述：{poi['description']}\n请从预定义类别中为这个POI选择一个最合适的类别。"
            
            try:
                # 调用LLM API
                response = client.chat.completions.create(
                    model="deepseek-r1-distill-qwen-32b-250120",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    stream=False
                )
                
                # 从响应中提取分类结果
                content = response.choices[0].message.content.strip()
                
                # 确保分类结果在有效类别中
                if content in valid_categories:
                    category = content
                else:
                    # 如果返回的不是预定义类别，尝试匹配最相近的
                    for valid_cat in valid_categories:
                        if valid_cat in content:
                            category = valid_cat
                            break
                    else:
                        # 如果没有匹配，使用默认类别
                        category = "景点"
                
                # 更新数据库
                conn.execute(
                    "UPDATE pois SET category = ? WHERE id = ?",
                    (category, poi['id'])
                )
                
                print(f"将POI '{poi['name']}' 分类为 '{category}'")
                classified_count += 1
                
            except Exception as e:
                print(f"分类 '{poi['name']}' 时出错: {str(e)}")
                continue
        
        # 提交所有更改
        conn.commit()
        conn.close()
        
        return jsonify({
            "status": "success",
            "message": f"成功为 {classified_count} 个POI分类",
            "classified_count": classified_count,
            "already_classified": len(already_classified)
        })
        
    except Exception as e:
        print(f"POI分类过程中出错: {str(e)}")
        return jsonify({
            "status": "error",
            "message": f"分类过程出错: {str(e)}"
        }), 500

# 生成POI之间的连接关系
def generate_links(pois, categories):
    links = []
    
    # 同类别间的连接
    for category in categories:
        category_pois = [poi for poi in pois if poi["category"] == category["name"]]
        
        # 连接同类别中的一些节点
        for i in range(len(category_pois) - 1):
            if random.random() > 0.3:  # 70%概率创建连接
                links.append({
                    "source": category_pois[i]["id"],
                    "target": category_pois[i + 1]["id"],
                    "strength": 0.7,
                    "type": "same-category"
                })
    
    # 跨类别连接
    for poi in pois:
        for i in range(2):  # 每个POI平均连接到2个其他随机POI
            target_poi = pois[math.floor(random.random() * len(pois))]
            if (target_poi["id"] != poi["id"] and 
                not any(link["source"] == poi["id"] and link["target"] == target_poi["id"] for link in links) and
                not any(link["source"] == target_poi["id"] and link["target"] == poi["id"] for link in links)):
                links.append({
                    "source": poi["id"],
                    "target": target_poi["id"],
                    "strength": 0.3,
                    "type": "cross-category"
                })
    
    # 热门地点之间的连接
    popular_pois = [poi for poi in pois if poi.get("popularity", 0) > 80]
    for poi in popular_pois:
        for target_poi in [p for p in pois if p["id"] != poi["id"] and p.get("popularity", 0) > 75]:
            if not any(link["source"] == poi["id"] and link["target"] == target_poi["id"] for link in links) and not any(link["source"] == target_poi["id"] and link["target"] == poi["id"] for link in links):
                links.append({
                    "source": poi["id"],
                    "target": target_poi["id"],
                    "strength": 0.5,
                    "type": "popular-connection"
                })
    
    return links

@app.route('/api/graph_data')
def get_graph_data():
    pois, categories = load_pois_for_graph()
    links = generate_links(pois, categories)
    
    # 生成节点数据
    nodes = []
    for poi in pois:
        # 优先使用category_type字段，如果为空则回退到category字段
        category = poi.get('category_type') or poi['category']
        color = None
        for cat in categories:
            if cat['name'] == category:
                color = cat['color']
                break
        
        if not color:
            color = "#607D8B"  # 默认颜色

        node = {
            "id": poi['id'],
            "name": poi['name'],
            "category": category,
            "color": color,
            "highlighted": False,  # 默认不高亮
            "rating": poi['rating'],
            "description": poi['description'],
            "image": poi.get('image', ''),
            "coordinates": [poi['latitude'], poi['longitude']],
            "properties": {
                "price": poi['ticket_price'],
                "visit_time": poi['visit_time']
            }
        }
        nodes.append(node)
    
    # 获取所有使用的类别
    used_categories = set(node['category'] for node in nodes)
    
    # 过滤出实际在POI中使用的类别
    filtered_categories = [
        {"name": cat['name'], "color": cat['color']} 
        for cat in categories 
        if cat['name'] in used_categories
    ]
    
    return jsonify({
        "nodes": nodes,
        "links": links,
        "categories": filtered_categories
    })

# 为graph页面提供的数据API
@app.route('/api/data')
def get_data():
    # 从graph/poi.py的函数导入实现
    from graph.poi import load_pois, generate_links
    
    pois, categories = load_pois()
    links = generate_links(pois, categories)
    
    return jsonify({
        "nodes": pois,
        "links": links,
        "categories": categories
    })

# ====================== 智能问答API ======================

# 转义文本中的特殊字符，使其在JSON中安全
def escape_for_json(text):
    return json.dumps(text)[1:-1]


def make_sse_response(generator):
    response = Response(generator, mimetype='text/event-stream')
    response.headers['Cache-Control'] = 'no-cache, no-transform'
    response.headers['X-Accel-Buffering'] = 'no'
    response.headers['Connection'] = 'keep-alive'
    return response

@app.route('/api/chat', methods=['GET', 'POST'])
def chat_api():
    if request.method == 'POST':
        data = request.json or {}
        prompt = data.get('message', '')
        if not prompt:
            prompt = data.get('prompt', '')
        extract_preferences = data.get('extract_preferences', False)
        raw_messages = data.get('messages')
    else:  # GET 方法
        prompt = request.args.get('prompt', '')
        extract_preferences = request.args.get('extract_preferences', 'false').lower() == 'true'
        raw_messages = None
    
    backend = get_chat_backend()
    print(f"处理API请求: '{prompt}', 提取偏好: {extract_preferences}, 后端: {backend}")
    
    if not prompt:
        return jsonify({"error": "没有提供问题内容"}), 400
    
    messages = normalize_chat_messages(raw_messages)
    if not messages:
        messages = [{"role": "user", "content": prompt}]
    elif not prompt:
        for item in reversed(messages):
            if item.get("role") == "user":
                prompt = item.get("content", "")
                break

    try:
        # 如果需要提取旅行偏好
        if extract_preferences:
            # 添加系统指令，让模型分析旅行偏好
            system_message = {
                "role": "system", 
                "content": """
                分析用户的旅行需求，提取以下信息：
                1. 旅行主题/兴趣 (如历史文化、自然风光、茶文化、美食体验等)
                2. 行程天数 (默认为1天)
                3. 体力/强度水平 (高、中等、低)
                以JSON格式返回，不要有任何其他解释内容:
                {
                  "theme": "主题",
                  "days": 数字,
                  "energy": "高/中等/低"
                }
                """
            }
            messages.insert(0, system_message)
            
            print(f"提取旅行偏好中，用户输入: {prompt}")
            
            try:
                # 调用LLM，非流式响应
                response = client.chat.completions.create(
                    model="deepseek-r1-distill-qwen-32b-250120",
                    messages=messages,
                    stream=False,
                )
                
                try:
                    # 尝试解析LLM返回的JSON
                    content = response.choices[0].message.content
                    print(f"LLM返回内容: {content}")
                    
                    # 使用健壮的JSON提取函数
                    result = extract_json_from_text(content)
                    
                    if result and all(k in result for k in ['theme', 'days', 'energy']):
                        print(f"成功提取旅行偏好: {result}")
                        return jsonify(result)
                except Exception as e:
                    print(f"JSON解析失败: {e}, 使用备用方法提取偏好")
                    # JSON解析失败，回退到备用方法
                
                # 如果LLM响应不可用或JSON解析失败，使用备用方法
                print("LLM提取偏好失败，使用备用提取方法")
                result = extract_preferences_from_text(prompt)
                return jsonify(result)
                
            except Exception as e:
                print(f"提取旅行偏好时出错: {e}, 使用备用方法")
                # 使用备用方法从文本中提取偏好
                result = extract_preferences_from_text(prompt)
                return jsonify(result)
        
        # 常规对话流式响应
        print(f"处理用户常规对话: {prompt}")

        if backend == 'nanobot':
            nanobot_prompt = build_nanobot_prompt_from_messages(messages) or prompt
            return make_sse_response(generate_nanobot_stream_response(nanobot_prompt))
        
        # 添加系统提示，要求LLM以结构化方式输出旅游路线规划
        system_message = {
            "role": "system",
            "content": (
                "你是 YouLing，一位专业的中国国内旅游顾问。请提供准确、实用、结构清晰的旅游建议。\n\n"
                f"{STRUCTURED_TRAVEL_RESPONSE_RULES}\n\n"
                "补充要求：\n"
                "1. 保持礼貌友好，但不要过度客套。\n"
                "2. 优先给出用户可直接执行的建议，而不是泛泛介绍。\n"
                "3. 如果涉及路线安排，请把每天内容拆开，避免把多段信息挤在同一段落里。\n"
                "4. 无论如何，都要专注于旅游领域，内容必须安全、真实、可理解。"
            )
        }
        
        conversation_messages = [msg for msg in messages if msg.get("role") in {"user", "assistant"}]
        if not conversation_messages:
            conversation_messages = [{"role": "user", "content": prompt}]

        # 将系统提示添加到消息列表的开头
        messages = [system_message] + conversation_messages
        
        # 流式响应逻辑
        def generate_stream_response():
            yield ": keep-alive\n\n"
            # 尝试调用真实LLM API
            try:
                print("尝试使用真实LLM API...")
                response = client.chat.completions.create(
                    model="deepseek-r1-distill-qwen-32b-250120",
                    messages=messages,
                    stream=True,
                )
                
                is_reasoning = True
                
                for chunk in response:
                    if not chunk.choices or len(chunk.choices) == 0:
                        continue
                        
                    delta = chunk.choices[0].delta
                    if hasattr(delta, 'reasoning_content') and delta.reasoning_content:
                        # 处理特殊字符
                        content = delta.reasoning_content
                        content = escape_for_json(content)
                        yield f"data: {{\"type\": \"reasoning\", \"content\": \"{content}\"}}\n\n"
                    elif hasattr(delta, 'content') and delta.content:
                        if is_reasoning:
                            yield "data: {\"type\": \"separator\"}\n\n"
                            is_reasoning = False
                        # 处理特殊字符
                        content = delta.content
                        content = escape_for_json(content)
                        yield f"data: {{\"type\": \"content\", \"content\": \"{content}\"}}\n\n"
                    # 如果是分隔标记（delta为空但有choices）
                    elif is_reasoning and len(chunk.choices) > 0:
                        yield "data: {\"type\": \"separator\"}\n\n"
                        is_reasoning = False
                
                # 通知客户端流结束
                yield "data: {\"type\": \"end\"}\n\n"
                
            except Exception as e:
                # 如果真实API调用失败，使用模拟响应
                print(f"真实API调用失败: {e}，使用模拟响应...")
                
                # 模拟思考过程和回答
                reasoning = f"""
                分析用户问题: "{prompt}"
                
                1. 提取关键信息:
                   - 用户可能关注的景点: {'未明确指定'}
                   - 旅行主题: {'一般文化体验'}
                   
                2. 旅行建议思路:
                   - 根据用户兴趣推荐相关景点
                   - 提供合理的行程安排
                   - 考虑交通和游览时间
                """
                
                # 生成结构化的答案
                answer = """## 推荐1天杭州文化体验路线

### 第1天路线

1. **西湖景区**
   杭州标志性景点，包含断桥残雪、平湖秋月、苏堤春晓等十景，环境优美，充满诗情画意。

2. **灵隐寺**
   著名佛教寺庙，始建于东晋，可搭配飞来峰石窟一起游览，感受佛教文化的庄严与宁静。

3. **龙井村**
   中国著名的茶文化发源地之一，可品尝正宗龙井茶，了解传统制茶工艺。

4. **河坊街/南宋御街**
   古色古香的传统商业街区，可品尝杭州特色小吃，购买丝绸等特色商品。

5. **西溪湿地**
   城市中的"绿肺"，有"宋代雅致"的水乡风光，适合傍晚时分游览，欣赏日落美景。

### 旅行建议

- 最佳游览时间：8:00-17:00
- 交通方式：公交、地铁、步行或打车
- 建议携带：舒适的鞋子、相机、遮阳伞
- 天气提醒：天气适宜，按计划游览即可，景色会很棒！

杭州公共交通便利，景点间距离适中。西湖景区大部分景点免费，只有雷峰塔、岳王庙等少数景点收费。"""

                # 首先发送思考过程
                for line in reasoning.strip().split('\n'):
                    if line.strip():
                        content = escape_for_json(line + "\n")
                        print(f"发送推理内容: {content[:30]}...")
                        yield f"data: {{\"type\": \"reasoning\", \"content\": \"{content}\"}}\n\n"
                        time.sleep(0.05)  # 添加小延迟，模拟真实流式响应
                
                # 发送分隔符
                print("发送分隔符，标记推理过程结束")
                yield "data: {\"type\": \"separator\"}\n\n"
                time.sleep(0.2)  # 添加延迟，让前端有时间处理分隔符
                
                # 发送回答内容
                for line in answer.split('\n'):
                    content = escape_for_json(line + "\n")
                    print(f"发送回答内容: {content[:30]}...")
                    yield f"data: {{\"type\": \"content\", \"content\": \"{content}\"}}\n\n"
                    time.sleep(0.05)  # 添加小延迟，模拟真实流式响应
                
                # 通知客户端流结束
                print("发送结束标记")
                yield "data: {\"type\": \"end\"}\n\n"
        
        # 使用Stream响应
        return make_sse_response(generate_stream_response())
            
    except Exception as e:
        print(f"Chat API error: {e}")
        # 返回错误信息
        return jsonify({"error": f"处理请求时出错: {str(e)}"}), 500


def _safe_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _safe_float(value):
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return numeric if math.isfinite(numeric) else None


def normalize_realtime_trip_context(data):
    current_time_raw = str(data.get("currentTime", "")).strip()
    current_time = None
    if current_time_raw:
        try:
            current_time = datetime.fromisoformat(current_time_raw.replace("Z", "+00:00"))
        except ValueError:
            current_time = None

    current_weather = data.get("currentWeather") if isinstance(data.get("currentWeather"), dict) else {}
    next_stop = data.get("nextStop") if isinstance(data.get("nextStop"), dict) else {}
    remaining_route = data.get("remainingRoute") if isinstance(data.get("remainingRoute"), list) else []
    current_position = data.get("currentPosition") if isinstance(data.get("currentPosition"), dict) else {}

    return {
        "current_time": current_time or datetime.now(),
        "current_time_label": str(data.get("currentTimeLabel", "")).strip() or (current_time.strftime("%H:%M") if current_time else datetime.now().strftime("%H:%M")),
        "weather_text": str(current_weather.get("text", "") or data.get("weatherText", "")).strip() or "天气同步中",
        "temperature": _safe_float(current_weather.get("temperature")),
        "current_position_label": str(data.get("currentPositionLabel", "")).strip() or ("已获取实时定位" if current_position else "暂未获取实时定位"),
        "current_position": {
            "lat": _safe_float(current_position.get("lat")),
            "lng": _safe_float(current_position.get("lng")),
        } if current_position else None,
        "next_stop": {
            "id": next_stop.get("id"),
            "name": str(next_stop.get("name", "下一站")).strip() or "下一站",
            "description": str(next_stop.get("description", "")).strip(),
            "visit_time": _safe_int(next_stop.get("visitTime")) or 90,
        },
        "distance_meters": _safe_float(data.get("distanceToNextStopMeters")),
        "eta_minutes": _safe_int(data.get("etaMinutes")),
        "remaining_route": [
            str(item.get("name", "")).strip()
            for item in remaining_route
            if isinstance(item, dict) and str(item.get("name", "")).strip()
        ],
        "remaining_time_minutes": _safe_int(data.get("remainingTimeMinutes")) or 0,
        "persona": str(data.get("persona", "guide")).strip().lower() or "guide",
        "question": str(data.get("question", "")).strip(),
        "reason": str(data.get("reason", "auto")).strip() or "auto",
        "action": str(data.get("action", "")).strip(),
    }


def build_realtime_trip_suggestion(context):
    weather_text = context["weather_text"]
    time_label = context["current_time_label"]
    current_time = context["current_time"]
    distance_meters = context["distance_meters"]
    eta_minutes = context["eta_minutes"] or (max(int(distance_meters / 72), 3) if distance_meters else None)
    remaining_route = context["remaining_route"]
    remaining_count = max(len(remaining_route) - 1, 0)
    remaining_time_minutes = context["remaining_time_minutes"]
    next_stop_name = context["next_stop"]["name"]
    visit_time = context["next_stop"]["visit_time"]
    question = context["question"]
    action = context["action"]

    hour = current_time.hour
    weather_is_rainy = any(keyword in weather_text for keyword in ["雨", "雷", "阵雨"])
    weather_is_hot = any(keyword in weather_text for keyword in ["晴", "多云"]) and (context["temperature"] or 0) >= 28
    near_stop = distance_meters is not None and distance_meters <= 500
    meal_window = hour in {11, 12, 13, 17, 18, 19}

    context_summary = f"现在 {time_label}，{weather_text}，下一站是 {next_stop_name}。"
    if eta_minutes:
        context_summary += f" 预计约 {eta_minutes} 分钟到达。"
    if remaining_count > 0:
        context_summary += f" 后面还有 {remaining_count} 站待走。"

    current_advice = f"先按原计划前往 {next_stop_name}，到了优先看核心区域，再决定是否延长停留。"
    reason = "当前天气和距离都还算稳定，先保持路线节奏最省心。"
    route_note = f"建议在 {next_stop_name} 先预留 {visit_time} 分钟。"
    action_items = [
        f"到站后先看 {next_stop_name} 的主体区域。",
        "根据天气和体力决定是否延长停留。",
        "离开前再判断要不要补充拍照或餐饮点。"
    ]

    if weather_is_rainy:
        current_advice = f"建议到 {next_stop_name} 后优先处理室内或有遮挡的区域，室外拍照和慢逛可以压缩。"
        reason = "当前天气偏雨，先把最容易受天气影响的环节调整掉，会比硬撑着逛更稳。"
        route_note = f"{next_stop_name} 建议优先走室内/檐下区域，整体停留可控制在 {max(45, visit_time - 20)} 至 {visit_time} 分钟。"
        action_items = [
            "先准备雨具，室外停留控制在短时段。",
            "把拍照放到有遮挡或反光更好的点位。",
            "如果雨势继续变大，优先考虑下一站之后的补给休息。"
        ]
    elif weather_is_hot:
        current_advice = f"建议先前往 {next_stop_name}，但把高温暴晒时段的停留压短，拍照放到光线更柔和的时候。"
        reason = "现在温度偏高，先把长时间暴露在太阳下的动作收一收，体验会更舒服。"
        route_note = f"{next_stop_name} 可先看阴凉或室内区域，核心停留控制在 {max(50, visit_time - 15)} 分钟左右。"
        action_items = [
            "优先补水和找阴凉点。",
            "正午先逛主体区域，拍照留到光线更柔和时。",
            "如果体力下降，后面的可选点位可以适当删减。"
        ]

    if meal_window and (near_stop or (eta_minutes is not None and eta_minutes <= 12)):
        current_advice = f"可以先到 {next_stop_name} 附近，再顺路解决一顿简餐，不用在路上额外折返。"
        reason = "现在正好卡在适合补给的时间段，顺路吃饭比中途专门拐出去更省体力。"
        route_note = f"建议把 {next_stop_name} 的核心停留和就近用餐打成一个连续动作。"
        action_items = [
            "先到站，再在周边找顺路餐厅。",
            "如果人多排队，优先选上菜快的店。",
            "吃完再决定是否补拍或继续下一站。"
        ]

    if action == "meal":
        current_advice = f"现在更建议把吃饭放到 {next_stop_name} 附近解决，这样不会打断整体动线。"
        reason = "下一站已经不远了，先到站再吃，通常比现在临时折返更顺。"
    elif action == "photo":
        if weather_is_rainy:
            current_advice = f"下雨天仍然可以拍，但更适合在 {next_stop_name} 找有檐廊、桥面反光或树荫遮挡的位置。"
            reason = "雨天最适合利用反光、雾气和近景细节，而不是硬拍大全景。"
        else:
            current_advice = f"可以继续前往 {next_stop_name}，到了先看主轴和高点，再补拍环境和人物。"
            reason = "先建立空间感，再补细节，会比一到站就零碎拍更出片。"
    elif action == "shelter":
        current_advice = f"建议把 {next_stop_name} 的室内段或有遮挡区域放在前面，必要时把室外部分压缩。"
        reason = "先把天气影响最大的部分处理掉，后面的节奏会更稳。"
    elif action == "continue":
        current_advice = f"可以继续按当前节奏前往 {next_stop_name}，但到站后先抓最有代表性的主体区域。"
        reason = "目前没有必要大改路线，稳住主线体验最划算。"

    lowered_question = question.lower()
    if question:
        if any(keyword in lowered_question for keyword in ["吃", "饭", "餐", "补给"]):
            current_advice = f"如果你现在已经饿了，建议把吃饭放到 {next_stop_name} 附近解决；如果还撑得住，就先到站再吃。"
            reason = "这样既不容易打断动线，也能根据现场排队和天气灵活调整。"
            route_note = f"{next_stop_name} 前后建议预留 40 到 60 分钟给用餐和休息。"
        elif any(keyword in lowered_question for keyword in ["拍照", "出片", "摄影", "机位"]):
            if weather_is_rainy:
                current_advice = f"下雨天仍适合拍照，但建议把重点放在 {next_stop_name} 的近景、檐下和反光位。"
                reason = "雨天不适合硬拍大景，但很适合做情绪感和层次感。"
            else:
                current_advice = f"{next_stop_name} 适合先逛后拍，先找高点或主轴位，再补特写和人物。"
                reason = "先确认空间关系，后面拍出来的层次会更完整。"
        elif any(keyword in lowered_question for keyword in ["多久", "待多久", "停留", "花多久"]):
            current_advice = f"{next_stop_name} 建议先预留 {visit_time} 分钟，若天气稳定且体力允许，可以再加 15 到 20 分钟。"
            reason = "这个时长能先保证主体体验完整，再根据现场人流决定是否拉长。"
        elif any(keyword in lowered_question for keyword in ["周边", "还有什么", "可逛", "顺路"]):
            if remaining_route[1:3]:
                nearby_text = "、".join(remaining_route[1:3])
                current_advice = f"除了 {next_stop_name}，后面顺路还可以重点看 {nearby_text}。"
                reason = "这几个点在当前路线里衔接更自然，不需要整条路线重排。"
            else:
                current_advice = f"这段路线更适合把 {next_stop_name} 逛完整，再决定是否临时补一个轻量停留点。"
                reason = "后面可选站点不多，先保住主线体验更稳。"
        elif any(keyword in lowered_question for keyword in ["休息", "太累", "体力"]):
            current_advice = f"如果你已经有点累，建议在 {next_stop_name} 附近先留一段坐下来的缓冲时间，再决定后面是否减一站。"
            reason = "把节奏放慢一点，比硬撑着走完全程更不容易影响后面体验。"
            route_note = f"剩余行程约 {remaining_time_minutes} 分钟，可按体力适当压缩非核心停留。"

    quick_questions = [
        "现在要不要先去吃饭？",
        "下雨了还适合拍照吗？",
        f"{next_stop_name} 值得待多久？",
        "周边还有什么可逛？"
    ]

    return {
        "title": f"前往 {next_stop_name} 的途中建议",
        "contextSummary": context_summary,
        "currentAdvice": current_advice,
        "reason": reason,
        "actionItems": action_items,
        "quickQuestions": quick_questions,
        "nextStopNote": f"下一站：{next_stop_name}",
        "routeNote": route_note,
        "remainingTimeHint": f"剩余约 {remaining_time_minutes} 分钟行程",
        "source": "heuristic",
    }


@app.route('/api/realtime_trip_suggestion', methods=['POST'])
def realtime_trip_suggestion_api():
    data = request.get_json(silent=True) or {}
    context = normalize_realtime_trip_context(data)
    if not context["next_stop"]["name"]:
        return jsonify({"error": "缺少下一站信息"}), 400
    return jsonify(build_realtime_trip_suggestion(context))


@app.route('/api/destination_companion', methods=['POST'])
def destination_companion_api():
    data = request.get_json(silent=True) or {}
    stop_name = str(data.get('stop_name', '')).strip()
    persona = str(data.get('persona', 'guide')).strip().lower() or 'guide'
    weather_text = str(data.get('weather_text', '')).strip()
    description = str(data.get('description', '')).strip()

    if not stop_name:
        return jsonify({"error": "缺少景点名称"}), 400

    fallback_payload = build_destination_companion_fallback(stop_name, persona, weather_text)

    try:
        raw_response = run_nanobot_raw_chat(
            build_destination_companion_prompt(
                stop_name=stop_name,
                persona=persona,
                weather_text=weather_text,
                description=description,
            )
        )
        parsed = extract_json_from_text(raw_response) or {}
    except Exception as exc:
        payload = dict(fallback_payload)
        payload["fallback"] = True
        payload["source"] = "fallback"
        payload["reason"] = str(exc)
        return jsonify(payload)

    route_steps = parsed.get("route_steps")
    summary = str(parsed.get("summary", "")).strip()
    stay_duration = str(parsed.get("stayDuration", "")).strip()
    intro = str(parsed.get("intro", "")).strip()
    history = str(parsed.get("history", "")).strip()
    play_advice = str(parsed.get("playAdvice", "")).strip()
    tips = parsed.get("tips")
    pitfalls = parsed.get("pitfalls")

    normalized_steps = []
    if isinstance(route_steps, list):
        for item in route_steps[:3]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            desc = str(item.get("desc", "")).strip()
            if title and desc:
                normalized_steps.append({"title": title, "desc": desc})

    narration_parts = [intro, history, play_advice]
    narration = " ".join([part for part in narration_parts if part]).strip()
    if not narration:
        narration = fallback_payload["narration"]

    payload = {
        "summary": summary or fallback_payload["summary"],
        "stayDuration": stay_duration or fallback_payload["stayDuration"],
        "intro": intro or fallback_payload["intro"],
        "history": history or fallback_payload["history"],
        "playAdvice": play_advice or fallback_payload["playAdvice"],
        "route_steps": normalized_steps or fallback_payload["route_steps"],
        "narration": narration,
        "tips": [str(item).strip() for item in tips[:3]] if isinstance(tips, list) and tips else fallback_payload["tips"],
        "pitfalls": [str(item).strip() for item in pitfalls[:2]] if isinstance(pitfalls, list) and pitfalls else fallback_payload["pitfalls"],
        "fallback": not bool(normalized_steps and intro and history and play_advice),
        "source": "nanobot" if bool(normalized_steps and intro and history and play_advice) else "fallback",
    }
    return jsonify(payload)


TRAVEL_NOTE_STYLE_LABELS = {
    "diary": "清新日记风",
    "guide": "攻略分享风",
    "xhs": "小红书种草风",
    "documentary": "旅行纪实风",
}


def normalize_travel_note_materials(data):
    routes = []
    for day_index, day_route in enumerate(data.get("routes") or []):
        normalized_day = []
        for stop_index, poi in enumerate(day_route or []):
            if not isinstance(poi, dict):
                continue
            normalized_day.append({
                "id": poi.get("id"),
                "name": str(poi.get("name", "")).strip() or f"景点 {stop_index + 1}",
                "description": str(
                    poi.get("description")
                    or poi.get("cultural_description")
                    or poi.get("historical_significance")
                    or ""
                ).strip(),
                "dayIndex": day_index,
                "stopIndex": stop_index,
            })
        if normalized_day:
            routes.append(normalized_day)

    messages = []
    for message in data.get("messages") or []:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role", "")).strip()
        content = str(message.get("content", "")).strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})

    def _normalize_entries(items, stop_key="stopName"):
        normalized = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            normalized.append({
                "title": str(item.get("title", "")).strip(),
                "desc": str(item.get("desc", "")).strip(),
                "stopName": str(item.get(stop_key, "")).strip(),
                "rating": str(item.get("rating", "")).strip(),
                "bestTime": str(item.get("bestTime", "")).strip(),
            })
        return [item for item in normalized if item["title"]]

    def _normalize_named_notes(items, title_key="title"):
        normalized = []
        for item in items or []:
            if isinstance(item, str):
                text = item.strip()
                if text:
                    normalized.append({title_key: text, "note": ""})
                continue
            if not isinstance(item, dict):
                continue
            title = str(item.get(title_key) or item.get("name") or item.get("title") or "").strip()
            note = str(item.get("note") or item.get("desc") or item.get("summary") or "").strip()
            if title:
                normalized.append({title_key: title, "note": note})
        return normalized

    travel_profile = data.get("travelProfile") if isinstance(data.get("travelProfile"), dict) else {}
    budget_range = travel_profile.get("budgetRange") if isinstance(travel_profile.get("budgetRange"), dict) else {}
    experience_content = data.get("experienceContent") if isinstance(data.get("experienceContent"), dict) else {}
    uploaded_source = str(experience_content.get("uploadedSource", "")).strip()
    user_id = str(data.get("userId") or experience_content.get("userId") or "").strip()

    return {
        "userId": user_id,
        "city": str(data.get("city") or travel_profile.get("city") or "杭州").strip() or "杭州",
        "destination": str(data.get("destination") or travel_profile.get("destination") or "杭州").strip() or "杭州",
        "travelProfile": {
            "duration": travel_profile.get("duration"),
            "travelersCount": travel_profile.get("travelersCount"),
            "interests": [
                str(item).strip() for item in (travel_profile.get("interests") or []) if str(item).strip()
            ],
            "travelStyle": str(travel_profile.get("travelStyle", "")).strip(),
            "specialConstraints": str(travel_profile.get("specialConstraints", "")).strip(),
            "budgetRange": {
                "min": budget_range.get("min"),
                "max": budget_range.get("max"),
                "label": str(budget_range.get("label", "")).strip(),
            },
        },
        "preferences": data.get("preferences") if isinstance(data.get("preferences"), dict) else {},
        "routes": routes,
        "messages": messages,
        "foodRecords": _normalize_entries(data.get("foodRecords")),
        "photoSpots": _normalize_entries(data.get("photoSpots")),
        "recommendations": [str(item).strip() for item in (data.get("recommendations") or []) if str(item).strip()],
        "experienceContent": {
            "overview": str(experience_content.get("overview", "")).strip(),
            "extraNotes": str(experience_content.get("extraNotes", "")).strip(),
            "uploadedText": str(experience_content.get("uploadedText", "")).strip(),
            "uploadedSource": uploaded_source,
            "scenicSpots": _normalize_named_notes(experience_content.get("scenicSpots"), title_key="name"),
            "foodNotes": _normalize_named_notes(experience_content.get("foodNotes"), title_key="title"),
            "photoNotes": _normalize_named_notes(experience_content.get("photoNotes"), title_key="title"),
        },
    }


def build_travel_note_markdown(draft):
    sections = draft.get("sections") or []
    lines = [f"# {draft.get('title', '旅行游记')}", ""]
    summary = str(draft.get("summary", "")).strip()
    if summary:
        lines.append(summary)
        lines.append("")

    for section in sections:
        heading = str(section.get("heading", "")).strip()
        body = str(section.get("body", "")).strip()
        if heading:
            lines.append(f"## {heading}")
        if body:
            lines.append(body)
        lines.append("")

    tags = [str(item).strip() for item in (draft.get("tags") or []) if str(item).strip()]
    if tags:
        lines.append("## 关键词")
        lines.append(" ".join([f"#{tag}" for tag in tags]))
        lines.append("")

    return "\n".join(lines).strip()


def build_travel_note_drafts(materials):
    routes = materials["routes"]
    flattened_stops = [stop for day_route in routes for stop in day_route]
    stop_names = [stop["name"] for stop in flattened_stops]
    route_overview = [
        f"第 {day_index + 1} 天：{' -> '.join(stop['name'] for stop in day_route)}"
        for day_index, day_route in enumerate(routes)
        if day_route
    ]
    highlight_names = stop_names[:6]
    foods = materials["foodRecords"][:6]
    photos = materials["photoSpots"][:6]
    recommendations = materials["recommendations"][:6]
    experience = materials.get("experienceContent") or {}
    scenic_notes = experience.get("scenicSpots") or []
    food_notes = experience.get("foodNotes") or []
    photo_notes = experience.get("photoNotes") or []
    overview = str(experience.get("overview", "")).strip()
    extra_notes = str(experience.get("extraNotes", "")).strip()
    uploaded_text = str(experience.get("uploadedText", "")).strip()
    dialogue_highlights = []
    for message in materials["messages"][-8:]:
        prefix = "我" if message["role"] == "user" else "伴游"
        dialogue_highlights.append(f"{prefix}：{message['content']}")

    traveler_count = materials["travelProfile"].get("travelersCount") or "未特别说明"
    duration = materials["travelProfile"].get("duration") or max(len(routes), 1)
    interests = "、".join(materials["travelProfile"].get("interests") or []) or "城市漫游"
    travel_style = materials["travelProfile"].get("travelStyle") or "自在慢游"
    budget_label = materials["travelProfile"]["budgetRange"].get("label") or "预算弹性安排"
    destination = materials["destination"]

    def _dedup_items(items, title_key):
        normalized = []
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            title = str(item.get(title_key, "")).strip()
            if not title or title in seen:
                continue
            seen.add(title)
            normalized.append({
                title_key: title,
                "note": str(item.get("note") or item.get("desc") or "").strip(),
            })
        return normalized[:8]

    scenic_spots = _dedup_items(
        scenic_notes + [{"name": stop_name, "note": ""} for stop_name in highlight_names],
        "name",
    )
    foods_structured = _dedup_items(
        food_notes
        + [
            {
                "title": item["title"],
                "note": f"{item['desc']}{'（评分 ' + item['rating'] + '）' if item['rating'] else ''}",
            }
            for item in foods
        ],
        "title",
    )
    photo_moments = _dedup_items(
        photo_notes
        + [
            {
                "title": item["title"],
                "note": f"{item['desc']}{'（' + item['bestTime'] + '）' if item['bestTime'] else ''}",
            }
            for item in photos
        ],
        "title",
    )

    foods_line = "；".join(
        [
            f"{item['title']}{('（' + item['rating'] + '）') if item['rating'] else ''}：{item['desc']}"
            for item in foods
        ]
    ) or "这次没有额外记录具体美食，就把顺路补给和本地风味当成了重要体验。"
    photos_line = "；".join(
        [
            f"{item['title']}{('（' + item['bestTime'] + '）') if item['bestTime'] else ''}：{item['desc']}"
            for item in photos
        ]
    ) or "这次没有单独上传照片素材，建议按行程里的观景点和入口主轴去补拍。"
    rec_line = "；".join(recommendations) or "旅途中主要建议围绕节奏控制、顺路补给和重点景点的停留安排。"
    dialogue_line = "\n".join(dialogue_highlights[:4]) or "这次旅途中没有保留太多对话片段，就以行程节点和推荐内容为主来整理。"
    route_line = "\n".join(route_overview) or "当前还没有完整路线记录。"
    uploaded_line = overview or uploaded_text or "用户暂时没有补充额外的旅途体验。"
    extra_line = extra_notes or "如果后面还有想补充的细节，可以继续在编辑区完善。"
    base_tags = list(dict.fromkeys([destination, materials["city"], travel_style, *highlight_names[:3]]))

    style_specs = {
        "diary": {
            "title": f"{destination}{duration}天慢慢走过的日子",
            "summary": f"这是一篇偏日记口吻的整理，记录了我在 {destination} 的 {duration} 天里，和 {traveler_count} 位同行伙伴一起慢慢走、慢慢看的感受。",
            "sections": [
                ("出发前的小期待", f"这次把目的地定在 {destination}，想要的不是打满日程，而是围绕 {interests} 和 {travel_style}，把节奏过得舒服一点。预算上按“{budget_label}”来想，重点是把值得记住的时刻留住。"),
                ("这次怎么走", route_line),
                ("我想留下来的旅行体验", uploaded_line),
                ("路上最喜欢的部分", f"一路上最打动我的还是这些地方：{'、'.join(highlight_names) if highlight_names else destination}。{rec_line}"),
                ("吃到和拍到的瞬间", f"美食记录：{foods_line}\n\n拍照/出片点：{photos_line}"),
                ("旅途里的对话和提醒", f"{dialogue_line}\n\n补充备注：{extra_line}"),
            ],
        },
        "guide": {
            "title": f"{destination}{duration}天路线复盘：照着玩更顺",
            "summary": f"这是一版偏攻略分享的整理，适合把这次 {destination} 行程快速复用给下一次出发。核心信息包括路线顺序、适合人群、补给建议和拍照点位。",
            "sections": [
                ("适合谁参考", f"适合 {traveler_count} 人左右、偏 {travel_style}、兴趣集中在 {interests} 的游客参考。预算建议按“{budget_label}”准备，并预留一点弹性给临时补给。"),
                ("推荐路线顺序", route_line),
                ("用户补充的体验重点", uploaded_line),
                ("这条路线为什么顺", rec_line),
                ("沿线值得补的美食和拍照点", f"顺路美食：{foods_line}\n\n拍照点：{photos_line}"),
                ("实用提醒", f"{dialogue_line}\n\n额外备注：{extra_line}"),
            ],
        },
        "xhs": {
            "title": f"{destination}{duration}天这样玩，真的很出片",
            "summary": f"这是一版偏种草分享的整理，重点放在氛围感、出片点、美食顺路感和整体体验值上，适合发给朋友或者直接做社交平台草稿。",
            "sections": [
                ("这趟的整体感受", f"{destination} 这条线真的很适合 {travel_style} 玩法，尤其如果你也喜欢 {interests}，基本一路都能找到记忆点。"),
                ("最值得种草的路线", route_line),
                ("我会重点分享的体验", uploaded_line),
                ("最加分的美食和拍照点", f"这次最推荐安利的美食：{foods_line}\n\n最容易出片的位置：{photos_line}"),
                ("旅途中那些会让人觉得值回票价的时刻", rec_line),
                ("如果你也想照着玩", f"{dialogue_line}\n\n补充：{extra_line}"),
            ],
        },
        "documentary": {
            "title": f"{destination}行程记录：一段按节奏展开的城市漫游",
            "summary": f"这是一版偏纪实口吻的旅行记录，按时间和路线复原这次旅途中的景点、美食、交流和途中建议，更强调过程感和现场感。",
            "sections": [
                ("旅程背景", f"本次行程发生在 {destination}，共 {duration} 天，同行人数为 {traveler_count}。旅行主轴围绕 {interests} 展开，整体风格偏 {travel_style}。"),
                ("路线推进过程", route_line),
                ("用户补充素材", uploaded_line),
                ("现场观察与推荐", rec_line),
                ("美食与拍照素材", f"美食部分：{foods_line}\n\n拍照部分：{photos_line}"),
                ("对话记录与体感总结", f"{dialogue_line}\n\n备注：{extra_line}"),
            ],
        },
    }

    drafts = []
    for style, spec in style_specs.items():
        draft = {
            "style": style,
            "styleLabel": TRAVEL_NOTE_STYLE_LABELS[style],
            "title": spec["title"],
            "summary": spec["summary"],
            "sections": [
                {
                    "id": f"{style}-section-{index + 1}",
                    "heading": heading,
                    "body": body,
                }
                for index, (heading, body) in enumerate(spec["sections"])
            ],
            "tags": base_tags,
            "scenic_spots": scenic_spots,
            "foods": foods_structured,
            "photo_moments": photo_moments,
        }
        draft["editable_markdown"] = build_travel_note_markdown(draft)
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
        drafts.append(draft)

    return {
        "destination": destination,
        "drafts": drafts,
        "source": "heuristic",
        "summary": f"已根据 {len(flattened_stops)} 个景点、{len(foods_structured)} 条美食素材、{len(photo_moments)} 个拍照素材和 {len(materials['messages'])} 条对话整理出 4 种风格的游记草稿。",
        "selected_memory": [],
        "trip_context": "",
    }


@app.route('/api/travel_note_draft', methods=['POST'])
def travel_note_draft_api():
    data = request.get_json(silent=True) or {}
    materials = normalize_travel_note_materials(data)
    has_uploaded_content = bool(
        materials.get("experienceContent", {}).get("overview")
        or materials.get("experienceContent", {}).get("extraNotes")
        or materials.get("experienceContent", {}).get("uploadedText")
        or materials.get("experienceContent", {}).get("scenicSpots")
        or materials.get("experienceContent", {}).get("foodNotes")
        or materials.get("experienceContent", {}).get("photoNotes")
    )
    if not materials["routes"] and not materials["messages"] and not has_uploaded_content:
        return jsonify({"error": "缺少可用于整理游记的行程或对话内容"}), 400

    fallback_payload = build_travel_note_drafts(materials)
    trip_summary = run_summarize_trip_skill(
        user_id=materials.get("userId", ""),
        nanobot_root=DEFAULT_NANOBOT_ROOT,
        nanobot_python=_resolve_nanobot_python(DEFAULT_NANOBOT_ROOT),
    )

    try:
        payload = generate_travel_note_drafts_with_nanobot(
            materials=materials,
            trip_summary=trip_summary,
            fallback_payload=fallback_payload,
            run_nanobot_raw_chat=run_nanobot_raw_chat,
            build_markdown=build_travel_note_markdown,
        )
        return jsonify(payload)
    except Exception as exc:
        fallback_payload["trip_context"] = trip_summary.get("context", "")
        fallback_payload["selected_memory"] = trip_summary.get("selected_memory") or []
        fallback_payload["summary"] = (
            fallback_payload["summary"]
            + f" 当前已回退到本地整理流程，原因：{str(exc).strip() or 'nanobot 暂不可用'}。"
        )
        return jsonify(fallback_payload)

# 从文本中提取旅行偏好的辅助函数
def extract_preferences_from_text(text):
    # 提取主题
    theme = "文化体验"  # 默认主题
    
    # 更全面的主题检测
    if "西湖" in text or "断桥" in text or "雷峰塔" in text or "白堤" in text or "苏堤" in text:
        theme = "西湖景区"
    elif "灵隐寺" in text or "佛教" in text or "飞来峰" in text or "法喜" in text:
        theme = "佛教文化"
    elif "茶" in text or "龙井" in text or "茶园" in text or "茶艺" in text:
        theme = "茶文化"
    elif "历史" in text or "博物馆" in text or "古迹" in text or "文物" in text or "宋朝" in text:
        theme = "历史文化"
    elif "美食" in text or "饮食" in text or "小吃" in text or "餐厅" in text or "菜" in text:
        theme = "美食体验"
    elif "自然" in text or "风景" in text or "山" in text or "徒步" in text or "湿地" in text:
        theme = "自然风光"
    elif "购物" in text or "市场" in text or "商场" in text or "特产" in text:
        theme = "购物体验"
    
    # 提取天数
    days = 1  # 默认1天
    if "1天" in text or "一天" in text or "1日" in text:
        days = 1
    elif "2天" in text or "两天" in text or "二天" in text or "2日" in text:
        days = 2
    elif "3天" in text or "三天" in text or "3日" in text:
        days = 3
    elif "4天" in text or "四天" in text or "4日" in text:
        days = 4
    elif "5天" in text or "五天" in text or "5日" in text:
        days = 5
    elif "多天" in text or "长期" in text or "一周" in text:
        days = 5
        
    # 提取体力水平/强度
    energy = "中等"  # 默认中等强度
    if "轻松" in text or "休闲" in text or "缓慢" in text or "慢节奏" in text or "悠闲" in text:
        energy = "低"
    elif "高强度" in text or "快节奏" in text or "紧凑" in text or "充实" in text or "体力" in text:
        energy = "高"
    
    print(f"从文本中提取的旅行偏好: 主题={theme}, 天数={days}, 强度={energy}")
    
    # 确保返回一个有效的偏好字典
    return {
        "theme": theme,
        "days": days,
        "energy": energy
    }


PRETRIP_FIELD_LABELS = {
    "duration": "时间安排",
    "travelersCount": "同行人数",
    "interests": "兴趣偏好",
    "budgetRange": "预算范围",
    "travelStyle": "旅游风格",
}


INTEREST_KEYWORDS = {
    "历史文化": ["历史", "文化", "古迹", "人文", "遗址", "古建", "宋韵"],
    "茶文化": ["茶", "龙井", "茶园", "茶文化", "喝茶", "茶馆", "采茶"],
    "美食体验": ["美食", "吃", "小吃", "餐厅", "杭帮菜", "甜品", "夜宵"],
    "拍照打卡": ["拍照", "打卡", "出片", "摄影", "机位", "拍片", "写真"],
    "自然风光": ["自然", "风景", "西湖", "湿地", "徒步", "山水", "公园"],
    "寺庙古建": ["寺", "庙", "佛", "灵隐", "法喜", "禅意", "古建"],
    "亲子体验": ["亲子", "小朋友", "孩子", "家庭", "遛娃"],
    "博物馆": ["博物馆", "展览", "馆藏", "美术馆", "非遗"],
}


TRAVEL_STYLE_KEYWORDS = {
    "打卡拍照型": ["打卡", "拍照", "出片", "摄影", "机位", "写真"],
    "深度文化型": ["文化", "历史", "深度", "人文", "古迹", "博物馆", "慢慢逛"],
    "美食优先型": ["美食", "吃", "小吃", "餐厅", "探店", "夜宵"],
}


OPTION_LABELS = {
    "budget": "经济开销型",
    "optimal": "最优路线型",
    "experience": "体验感最强型",
    "culture": "深度文化型",
}


def empty_pretrip_profile():
    return {
        "destination": "杭州",
        "city": "杭州",
        "startDate": "",
        "endDate": "",
        "duration": None,
        "travelersCount": None,
        "interests": [],
        "budgetRange": {
            "min": None,
            "max": None,
            "label": "",
        },
        "travelStyle": "",
        "specialConstraints": "",
    }


def normalize_budget_range(raw_budget):
    budget = {"min": None, "max": None, "label": ""}
    if isinstance(raw_budget, (int, float)) and float(raw_budget) > 0:
        raw_budget = {"min": int(float(raw_budget)), "max": int(float(raw_budget))}
    elif isinstance(raw_budget, str) and raw_budget.strip():
        raw_budget = extract_budget_from_text(raw_budget.strip()) or {"label": raw_budget.strip()}
    if not isinstance(raw_budget, dict):
        return budget

    for key in ("min", "max"):
        value = raw_budget.get(key)
        try:
            numeric = int(float(value))
        except (TypeError, ValueError):
            numeric = None
        budget[key] = numeric if numeric and numeric > 0 else None

    if budget["min"] and budget["max"] and budget["min"] > budget["max"]:
        budget["min"], budget["max"] = budget["max"], budget["min"]

    label = str(raw_budget.get("label", "")).strip()
    if not label:
        if budget["min"] and budget["max"] and budget["min"] == budget["max"]:
            label = f"{budget['min']}元左右"
        elif budget["min"] and budget["max"]:
            label = f"{budget['min']}-{budget['max']}元"
        elif budget["max"]:
            label = f"{budget['max']}元以内"
        elif budget["min"]:
            label = f"{budget['min']}元以上"
    budget["label"] = label
    return budget


def normalize_pretrip_profile(raw_profile):
    profile = empty_pretrip_profile()
    if not isinstance(raw_profile, dict):
        return profile

    destination = str(raw_profile.get("destination", "")).strip()
    city = str(raw_profile.get("city", "")).strip()
    profile["destination"] = destination or city or "杭州"
    profile["city"] = city or destination or "杭州"
    profile["startDate"] = str(raw_profile.get("startDate", "")).strip()
    profile["endDate"] = str(raw_profile.get("endDate", "")).strip()

    try:
        duration = int(raw_profile.get("duration"))
    except (TypeError, ValueError):
        duration = None
    profile["duration"] = duration if duration and duration > 0 else None

    try:
        travelers_count = int(raw_profile.get("travelersCount"))
    except (TypeError, ValueError):
        travelers_count = None
    profile["travelersCount"] = travelers_count if travelers_count and travelers_count > 0 else None

    interests = raw_profile.get("interests")
    if isinstance(interests, list):
        profile["interests"] = list(dict.fromkeys(
            [str(item).strip() for item in interests if str(item).strip()]
        ))

    profile["budgetRange"] = normalize_budget_range(raw_profile.get("budgetRange"))
    profile["travelStyle"] = str(raw_profile.get("travelStyle", "")).strip()
    profile["specialConstraints"] = str(raw_profile.get("specialConstraints", "")).strip()
    return profile


def parse_chinese_number(raw_value):
    mapping = {
        "一": 1,
        "二": 2,
        "两": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "七": 7,
        "八": 8,
        "九": 9,
        "十": 10,
    }
    text = str(raw_value or "").strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    if text in mapping:
        return mapping[text]
    if len(text) == 2 and text.endswith("十") and text[0] in mapping:
        return mapping[text[0]] * 10
    if len(text) == 2 and text.startswith("十") and text[1] in mapping:
        return 10 + mapping[text[1]]
    if len(text) == 3 and text[1] == "十" and text[0] in mapping and text[2] in mapping:
        return mapping[text[0]] * 10 + mapping[text[2]]
    return None


def extract_duration_from_text(text):
    match = re.search(r'([一二两三四五六七八九十\d]+)\s*(?:天|日)(?:游|行程)?', text)
    if match:
        return parse_chinese_number(match.group(1))

    if "周末" in text:
        return 2
    if "一天" in text or "一日游" in text:
        return 1
    if "两天一夜" in text:
        return 2
    return None


def extract_travelers_from_text(text):
    patterns = [
        r'([一二两三四五六七八九十\d]+)\s*个?\s*人',
        r'共\s*([一二两三四五六七八九十\d]+)\s*人',
        r'同行(?:人数)?\s*([一二两三四五六七八九十\d]+)\s*人?',
        r'([一二两三四五六七八九十\d]+)\s*位',
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return parse_chinese_number(match.group(1))

    phrases = {
        "独自": 1,
        "一个人": 1,
        "单人": 1,
        "情侣": 2,
        "我和朋友": 2,
        "我跟朋友": 2,
        "我和对象": 2,
        "两个人": 2,
        "一家三口": 3,
        "一家四口": 4,
    }
    for phrase, count in phrases.items():
        if phrase in text:
            return count
    return None


def extract_interests_from_text(text):
    matches = []
    lowered = str(text or "").lower()
    for label, keywords in INTEREST_KEYWORDS.items():
        if any(keyword.lower() in lowered for keyword in keywords):
            matches.append(label)
    return matches


def extract_style_from_text(text, interests):
    lowered = str(text or "").lower()
    for label, keywords in TRAVEL_STYLE_KEYWORDS.items():
        if any(keyword.lower() in lowered for keyword in keywords):
            return label

    interest_set = set(interests or [])
    if "拍照打卡" in interest_set:
        return "打卡拍照型"
    if {"历史文化", "茶文化", "寺庙古建", "博物馆"} & interest_set:
        return "深度文化型"
    if "美食体验" in interest_set:
        return "美食优先型"
    return ""


def extract_budget_from_text(text):
    content = str(text or "").strip()
    if not content:
        return None

    normalized = re.sub(r'[，,、]', '', content)

    range_match = re.search(r'(\d{2,5})\s*(?:元)?\s*(?:-|到|至|~|～)\s*(\d{2,5})\s*元?', normalized)
    if range_match:
        low = int(range_match.group(1))
        high = int(range_match.group(2))
        if low > high:
            low, high = high, low
        return normalize_budget_range({
            "min": low,
            "max": high,
        })

    within_match = re.search(
        r'(?:预算(?:想)?(?:控制在)?|花费|控制在|大概|大约)?\s*(\d{2,5})\s*元?\s*(?:以内|之内)',
        normalized,
    )
    if within_match:
        high = int(within_match.group(1))
        return normalize_budget_range({
            "min": None,
            "max": high,
        })

    around_match = re.search(
        r'(?:预算(?:想)?(?:控制在)?|花费|控制在|大概|大约)?\s*(\d{2,5})\s*元?\s*(?:左右)',
        normalized,
    )
    if around_match:
        target = int(around_match.group(1))
        return normalize_budget_range({
            "min": target,
            "max": target,
        })

    contextual_single_match = re.search(
        r'(?:预算(?:想)?(?:控制在)?|花费|人均|预算为|预算是)\s*(\d{2,5})\s*元?(?!\s*(?:天|日|人|位))',
        normalized,
    )
    if contextual_single_match:
        target = int(contextual_single_match.group(1))
        return normalize_budget_range({
            "min": target,
            "max": target,
        })

    suffix_budget_match = re.search(r'(\d{2,5})\s*元?\s*预算', normalized)
    if suffix_budget_match:
        target = int(suffix_budget_match.group(1))
        return normalize_budget_range({
            "min": target,
            "max": target,
        })

    bare_budget_match = re.fullmatch(r'(\d{2,5})\s*元?(?:左右|预算)?', normalized)
    if bare_budget_match:
        target = int(bare_budget_match.group(1))
        return normalize_budget_range({
            "min": target,
            "max": target,
        })

    single_match = re.search(r'(?:预算|花费|人均)\s*(\d{2,5})\s*元?', normalized)
    if single_match:
        target = int(single_match.group(1))
        return normalize_budget_range({
            "min": target,
            "max": target,
        })

    if "穷游" in normalized:
        return normalize_budget_range({"min": None, "max": 500})
    return None


def extract_special_constraints(text):
    hints = []
    for keyword in ["不想太累", "轻松一点", "带老人", "带小孩", "亲子", "不要爬山", "不要太赶"]:
        if keyword in text:
            hints.append(keyword)
    return "；".join(hints)


def extract_pretrip_profile_updates(text):
    updates = {}
    content = str(text or "").strip()
    if not content:
        return updates

    if "杭州" in content:
        updates["destination"] = "杭州"
        updates["city"] = "杭州"

    duration = extract_duration_from_text(content)
    if duration:
        updates["duration"] = duration

    travelers_count = extract_travelers_from_text(content)
    if travelers_count:
        updates["travelersCount"] = travelers_count

    interests = extract_interests_from_text(content)
    if interests:
        updates["interests"] = interests

    budget = extract_budget_from_text(content)
    if budget:
        updates["budgetRange"] = budget

    style = extract_style_from_text(content, interests)
    if style:
        updates["travelStyle"] = style

    constraints = extract_special_constraints(content)
    if constraints:
        updates["specialConstraints"] = constraints

    return updates


def merge_pretrip_profile(current_profile, updates):
    profile = normalize_pretrip_profile(current_profile)
    if not isinstance(updates, dict):
        return profile

    if updates.get("destination"):
        profile["destination"] = str(updates["destination"]).strip()
    if updates.get("city"):
        profile["city"] = str(updates["city"]).strip()
    if updates.get("startDate"):
        profile["startDate"] = str(updates["startDate"]).strip()
    if updates.get("endDate"):
        profile["endDate"] = str(updates["endDate"]).strip()
    if updates.get("duration"):
        profile["duration"] = int(updates["duration"])
    if updates.get("travelersCount"):
        profile["travelersCount"] = int(updates["travelersCount"])
    if isinstance(updates.get("interests"), list):
        merged_interests = profile["interests"] + [
            str(item).strip() for item in updates["interests"] if str(item).strip()
        ]
        profile["interests"] = list(dict.fromkeys(merged_interests))
    if isinstance(updates.get("budgetRange"), dict):
        profile["budgetRange"] = normalize_budget_range(updates["budgetRange"])
    if updates.get("travelStyle"):
        profile["travelStyle"] = str(updates["travelStyle"]).strip()
    if updates.get("specialConstraints"):
        profile["specialConstraints"] = str(updates["specialConstraints"]).strip()

    if not profile["destination"]:
        profile["destination"] = profile["city"] or "杭州"
    if not profile["city"]:
        profile["city"] = profile["destination"] or "杭州"
    return profile


def get_missing_pretrip_fields(profile):
    missing_fields = []
    normalized = normalize_pretrip_profile(profile)

    if not normalized.get("duration") and not (normalized.get("startDate") and normalized.get("endDate")):
        missing_fields.append("duration")
    if not normalized.get("travelersCount"):
        missing_fields.append("travelersCount")
    if not normalized.get("interests"):
        missing_fields.append("interests")
    budget = normalized.get("budgetRange") or {}
    if not (budget.get("label") or budget.get("min") or budget.get("max")):
        missing_fields.append("budgetRange")
    if not normalized.get("travelStyle"):
        missing_fields.append("travelStyle")
    return missing_fields


def summarize_pretrip_profile(profile):
    normalized = normalize_pretrip_profile(profile)
    summary = []
    if normalized.get("duration"):
        summary.append(f"{normalized['duration']} 天")
    if normalized.get("travelersCount"):
        summary.append(f"{normalized['travelersCount']} 人同行")
    if normalized.get("interests"):
        summary.append("偏好 " + " / ".join(normalized["interests"][:3]))
    if normalized.get("budgetRange", {}).get("label"):
        summary.append(f"预算 {normalized['budgetRange']['label']}")
    if normalized.get("travelStyle"):
        summary.append(normalized["travelStyle"])
    return "，".join(summary)


def build_pretrip_followup_message(profile, missing_fields):
    normalized = normalize_pretrip_profile(profile)
    summary = summarize_pretrip_profile(normalized)
    prompts = {
        "duration": "这次准备玩几天，或者大概安排哪几天出发？",
        "travelersCount": "这次一共几个人同行？",
        "interests": "更偏向什么兴趣，比如茶文化、历史人文、美食或拍照？",
        "budgetRange": "大概预算想控制在什么范围？",
        "travelStyle": "更偏打卡拍照型、深度文化型，还是美食优先型？",
    }
    missing_labels = "、".join(PRETRIP_FIELD_LABELS[field] for field in missing_fields)
    lead = f"我先帮你整理到这里：{summary}。" if summary else "我先帮你启动杭州行前规划。"
    questions = [prompts[field] for field in missing_fields[:3]]
    return f"{lead} 但要给你做出更贴合的多套方案，还差 {missing_labels}。{' '.join(questions)}"


def choose_theme_from_profile(profile, option_type="optimal"):
    interests = set(profile.get("interests") or [])
    style = profile.get("travelStyle", "")

    if option_type == "culture" or style == "深度文化型":
        if "茶文化" in interests:
            return "茶文化"
        if "寺庙古建" in interests:
            return "佛教文化"
        return "历史文化"
    if option_type == "budget":
        if "美食体验" in interests:
            return "美食体验"
        return "文化体验"
    if option_type == "experience":
        if "拍照打卡" in interests or style == "打卡拍照型":
            return "西湖景区"
        if "自然风光" in interests:
            return "自然风光"

    if "茶文化" in interests:
        return "茶文化"
    if "美食体验" in interests or style == "美食优先型":
        return "美食体验"
    if {"历史文化", "寺庙古建", "博物馆"} & interests:
        return "历史文化"
    if {"拍照打卡", "自然风光"} & interests:
        return "西湖景区"
    return "文化体验"


def estimate_trip_budget(routes, travelers_count, option_type, duration):
    safe_travelers = max(int(travelers_count or 1), 1)
    safe_days = max(int(duration or len(routes) or 1), 1)
    ticket_total = 0
    stop_count = 0

    for day_route in routes or []:
        for poi in day_route or []:
            stop_count += 1
            try:
                ticket_total += max(float(poi.get("ticket_price") or 0), 0)
            except (TypeError, ValueError):
                continue

    meal_base = {
        "budget": 70,
        "optimal": 110,
        "experience": 160,
        "culture": 120,
    }.get(option_type, 100)
    transport_base = {
        "budget": 20,
        "optimal": 35,
        "experience": 45,
        "culture": 30,
    }.get(option_type, 30)
    buffer_base = {
        "budget": 30,
        "optimal": 50,
        "experience": 80,
        "culture": 60,
    }.get(option_type, 40)

    per_person = int(ticket_total + safe_days * (meal_base + transport_base + buffer_base))
    total_budget = per_person * safe_travelers
    label = f"约 {total_budget} 元（{safe_travelers} 人合计）"
    if safe_travelers == 1:
        label = f"约 {per_person} 元"

    return {
        "perPerson": per_person,
        "total": total_budget,
        "label": label,
        "stopCount": stop_count,
    }


def build_plan_highlights(routes, option_type):
    stop_names = [poi.get("name", "未命名景点") for day_route in routes for poi in (day_route or [])]
    highlights = stop_names[:3]
    if option_type == "budget":
        highlights.append("优先安排免费或低门票景点，整体开销更稳。")
    elif option_type == "optimal":
        highlights.append("整体动线更顺，减少来回折返。")
    elif option_type == "experience":
        highlights.append("优先保留代表性强、体验感更完整的景点。")
    else:
        highlights.append("会把文化密度更高的景点留出完整停留时间。")
    return highlights[:4]


def build_plan_notes(profile, option_type):
    notes = []
    if option_type == "budget":
        notes.append("餐饮和交通尽量顺路安排，预算更容易控制。")
    if option_type == "experience":
        notes.append("节奏相对更满，建议穿舒适的鞋并预留补水时间。")
    if option_type == "culture":
        notes.append("适合愿意慢慢看展、听讲解、看建筑细节的游客。")
    if profile.get("travelersCount", 1) >= 4:
        notes.append("多人出行建议提前确定集合点，避免现场走散。")
    if profile.get("specialConstraints"):
        notes.append(f"已参考你的额外限制：{profile['specialConstraints']}。")
    if not notes:
        notes.append("建议出发前再核对天气、门票和开放时间。")
    return notes[:3]


def serialize_day_routes(routes):
    serialized = []
    for day_index, day_route in enumerate(routes or []):
        serialized.append({
            "dayLabel": f"第 {day_index + 1} 天",
            "stops": [
                {
                    "id": poi.get("id"),
                    "name": poi.get("name", "未命名景点"),
                    "description": poi.get("description") or poi.get("cultural_description") or "",
                }
                for poi in (day_route or [])
            ],
        })
    return serialized


def build_trip_plan_option(profile, option_type, title, energy):
    duration = max(int(profile.get("duration") or 1), 1)
    theme = choose_theme_from_profile(profile, option_type)

    rag = SpatialAwareRAG(theme, duration, energy)
    result = rag.execute_full_rag_pipeline()
    routes = result.get("routes") or []
    highlighted_ids = [poi.get("id") for day_route in routes for poi in (day_route or []) if poi.get("id") is not None]
    graph_data = get_graph_data_with_highlights(highlighted_ids)
    budget = estimate_trip_budget(routes, profile.get("travelersCount") or 1, option_type, duration)

    style = profile.get("travelStyle") or "偏好未完全指定"
    interests = "、".join(profile.get("interests") or ["城市漫游"])

    summaries = {
        "budget": f"这套方案优先控制预算，围绕 {theme} 展开，适合想稳稳玩杭州、又不想把行程排得太满的用户。",
        "optimal": f"这套方案更强调动线顺畅和景点衔接，适合 {duration} 天内高效完成杭州核心体验。",
        "experience": f"这套方案优先保留体验感更强的代表性点位，适合希望把杭州玩得更尽兴的一次出行。",
        "culture": f"这套方案会把 {theme} 相关景点串得更深，适合想慢下来感受文化层次的旅行者。",
    }
    audience = {
        "budget": f"适合预算敏感、{style} 或多人同行的游客",
        "optimal": f"适合第一次来杭州、希望路线顺手的 {profile.get('travelersCount') or 1} 人出行",
        "experience": f"适合重视体验完整度、喜欢 {interests} 的游客",
        "culture": "适合愿意为讲解、历史和停留体验多花时间的游客",
    }

    return {
        "optionId": option_type,
        "optionType": option_type,
        "title": title,
        "suitableFor": audience.get(option_type, "适合杭州城市漫游"),
        "summary": summaries.get(option_type, summaries["optimal"]),
        "budgetOverview": budget,
        "highlights": build_plan_highlights(routes, option_type),
        "notes": build_plan_notes(profile, option_type),
        "dayRoutes": serialize_day_routes(routes),
        "routes": routes,
        "graphData": graph_data,
        "preferences": {
            "theme": theme,
            "days": duration,
            "energy": energy,
        },
    }


def generate_pretrip_plan_options(profile):
    duration = max(int(profile.get("duration") or 1), 1)
    option_specs = [
        ("budget", OPTION_LABELS["budget"], "低"),
        ("optimal", OPTION_LABELS["optimal"], "中等"),
        ("experience", OPTION_LABELS["experience"], "高" if duration <= 2 else "中等"),
    ]

    if profile.get("travelStyle") == "深度文化型" or {"历史文化", "茶文化", "寺庙古建", "博物馆"} & set(profile.get("interests") or []):
        option_specs.append(("culture", OPTION_LABELS["culture"], "中等"))

    return [build_trip_plan_option(profile, option_type, title, energy) for option_type, title, energy in option_specs]


@app.route('/api/pretrip_plan', methods=['POST'])
def pretrip_plan_api():
    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt", "")).strip()
    current_profile = normalize_pretrip_profile(data.get("profile"))

    updated_profile = merge_pretrip_profile(current_profile, extract_pretrip_profile_updates(prompt))
    missing_fields = get_missing_pretrip_fields(updated_profile)

    if missing_fields:
        return jsonify({
            "status": "collecting",
            "profile": updated_profile,
            "missing_fields": missing_fields,
            "assistant_message": build_pretrip_followup_message(updated_profile, missing_fields),
            "planning_summary": "",
            "plan_options": [],
        })

    try:
        plan_options = generate_pretrip_plan_options(updated_profile)
    except Exception as exc:
        print(f"生成行前方案失败: {exc}")
        return jsonify({
            "error": f"生成行前方案时出错: {str(exc)}"
        }), 500

    summary = (
        f"已根据 {summarize_pretrip_profile(updated_profile)} 整理出 {len(plan_options)} 套杭州行前方案。"
        " 你可以先对比预算、动线和体验重点，再选择一套继续展开。"
    )

    return jsonify({
        "status": "ready",
        "profile": updated_profile,
        "missing_fields": [],
        "assistant_message": summary,
        "planning_summary": summary,
        "plan_options": plan_options,
    })

# 新增用于同时返回路线和知识图谱高亮数据的API
@app.route('/api/unified_data', methods=['POST'])
def unified_data():
    try:
        data = request.json
        theme = data.get('theme', '文化体验')
        days = int(data.get('days', 1))
        energy = data.get('energy', '中等')
        
        print(f"处理统一数据请求: 主题={theme}, 天数={days}, 强度={energy}")
        
        # 创建空间感知RAG实例并执行
        rag = SpatialAwareRAG(theme, days, energy)
        result = rag.execute_full_rag_pipeline()
        
        # 找到被选中的POI
        selected_poi_ids = []
        for day in result['routes']:
            for poi in day:
                selected_poi_ids.append(poi['id'])
        
        print(f"选中的POI点: {selected_poi_ids}")
        
        # 构建知识图谱数据，并标记选中的节点
        graph_data = get_graph_data_with_highlights(selected_poi_ids)
        
        response_data = {
            'theme': theme,
            'days': days,
            'energy': energy,
            'routes': result['routes'],
            'graph_data': graph_data
        }
        
        print(f"统一数据生成完成，共{len(selected_poi_ids)}个POI点，{len(result['routes'])}天行程")
        return jsonify(response_data)
    except Exception as e:
        print(f"统一数据API错误: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"处理请求时出错: {str(e)}"}), 500

# 辅助函数：生成带有高亮标记的知识图谱数据
def get_graph_data_with_highlights(highlighted_poi_ids):
    try:
        # 从数据库加载POI数据
        pois, categories_list = load_pois_for_graph()
        
        # 创建类别颜色映射
        category_colors = {}
        for category in categories_list:
            category_colors[category['name']] = category['color']
        
        # 生成节点数据
        nodes = []
        for poi in pois:
            # 检查是否为高亮节点
            is_highlighted = poi['id'] in highlighted_poi_ids
            
            # 优先使用category_type字段，如果为空则回退到category字段
            category = poi.get('category_type') or poi['category']
            color = category_colors.get(category, "#607D8B")  # 默认颜色
            
            node = {
                "id": poi['id'],
                "name": poi['name'],
                "category": category,
                "color": color,
                "highlighted": is_highlighted,  # 添加高亮标记
                "rating": poi['rating'],
                "description": poi['description'],
                "image": poi.get('image', ''),
                "coordinates": [poi['latitude'], poi['longitude']],
                "properties": {
                    "price": poi['ticket_price'],
                    "visit_time": poi['visit_time']
                }
            }
            nodes.append(node)
        
        # 生成连接
        links = generate_links(pois, categories_list)
        
        # 获取所有使用的类别
        used_categories = set(node['category'] for node in nodes)
        
        # 过滤出实际在POI中使用的类别
        filtered_categories = [
            {"name": cat['name'], "color": cat['color']} 
            for cat in categories_list 
            if cat['name'] in used_categories
        ]
        
        return {
            "nodes": nodes,
            "links": links,
            "categories": filtered_categories
        }
    
    except Exception as e:
        print(f"生成知识图谱数据时出错: {e}")
        import traceback
        traceback.print_exc()
        return {"nodes": [], "links": [], "categories": []}

# 静态文件路由
@app.route('/static/<path:path>')
def send_static(path):
    return send_from_directory('static', path)

# 天气API端点
@app.route('/api/weather')
def weather_api():
    location = request.args.get('location', '杭州')
    days = request.args.get('days', '3')
    
    try:
        days = int(days)
        if days < 1:
            days = 1
        elif days > 7:
            days = 7
    except ValueError:
        days = 3
    
    try:
        # 调用天气API获取数据
        print(f"正在获取{location}的天气数据...")
        
        # 确保天气函数正常工作，否则使用模拟数据
        try:
            raw_weather_data = get_comprehensive_weather(WEATHER_API_KEY, location, days)
            print(f"成功获取天气数据: {type(raw_weather_data)}")
            
            # 如果返回的数据不是JSON格式，则需要创建一个结构化的数据
            if not isinstance(raw_weather_data, dict):
                print("天气API返回的不是字典数据，创建模拟数据...")
                weather_data = create_mock_weather_data(location, days)
            else:
                weather_data = raw_weather_data
        except Exception as weather_error:
            print(f"天气API调用失败: {weather_error}，使用模拟数据")
            weather_data = create_mock_weather_data(location, days)
            
        return jsonify(weather_data)
    except Exception as e:
        print(f"获取天气数据失败: {e}")
        return jsonify(create_mock_weather_data(location, days, True))

# 创建模拟天气数据
def create_mock_weather_data(location, days, is_error=False):
    """创建模拟天气数据，格式与WeatherAPI.com兼容"""
    current_date = time.strftime("%Y-%m-%d")
    
    # 如果是错误情况，添加错误标记
    error_info = {"error": "无法获取真实天气数据"} if is_error else {}
    
    # 基本数据结构
    weather_data = {
        **error_info,
        "location": {
            "name": location,
            "region": "浙江",
            "country": "中国",
            "lat": 30.29,
            "lon": 120.16,
            "tz_id": "Asia/Shanghai",
            "localtime": time.strftime("%Y-%m-%d %H:%M")
        },
        "current": {
            "temp_c": 25,
            "temp_f": 77,
            "is_day": 1 if 6 <= int(time.strftime("%H")) <= 18 else 0,
            "condition": {
                "text": "晴",
                "code": 1000
            },
            "wind_mph": 5.6,
            "wind_kph": 9.0,
            "wind_degree": 350,
            "wind_dir": "N",
            "pressure_mb": 1015,
            "pressure_in": 30.0,
            "precip_mm": 0.0,
            "precip_in": 0.0,
            "humidity": 65,
            "cloud": 25,
            "feelslike_c": 26.5,
            "feelslike_f": 79.7,
            "vis_km": 10.0,
            "vis_miles": 6.2,
            "uv": 5.0,
            "gust_mph": 6.7,
            "gust_kph": 10.8
        },
        "forecast": {
            "forecastday": []
        }
    }
    
    # 添加预报数据
    for i in range(days):
        # 模拟不同天气条件
        conditions = ["晴", "多云", "小雨", "阴"]
        condition_codes = [1000, 1003, 1183, 1006]
        
        idx = i % len(conditions)
        condition = conditions[idx]
        code = condition_codes[idx]
        
        # 温度随机波动
        max_temp = 25 + random.randint(-3, 5)
        min_temp = max_temp - random.randint(5, 10)
        
        # 创建单日预报
        forecast_day = {
            "date": time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400 * i)),
            "day": {
                "maxtemp_c": max_temp,
                "maxtemp_f": max_temp * 9/5 + 32,
                "mintemp_c": min_temp,
                "mintemp_f": min_temp * 9/5 + 32,
                "avgtemp_c": (max_temp + min_temp) / 2,
                "avgtemp_f": (max_temp + min_temp) / 2 * 9/5 + 32,
                "maxwind_mph": random.randint(5, 15),
                "maxwind_kph": random.randint(8, 25),
                "totalprecip_mm": 0.0 if condition == "晴" else random.randint(0, 10),
                "totalprecip_in": 0.0 if condition == "晴" else random.randint(0, 10) / 25.4,
                "totalsnow_cm": 0.0,
                "avgvis_km": 10.0,
                "avgvis_miles": 6.2,
                "avghumidity": random.randint(50, 85),
                "daily_will_it_rain": 0 if condition != "小雨" else 1,
                "daily_chance_of_rain": 0 if condition != "小雨" else random.randint(30, 90),
                "daily_will_it_snow": 0,
                "daily_chance_of_snow": 0,
                "condition": {
                    "text": condition,
                    "code": code
                },
                "uv": 4.0
            },
            "astro": {
                "sunrise": "06:30 AM",
                "sunset": "18:30 PM",
                "moonrise": "21:30 PM",
                "moonset": "09:30 AM",
                "moon_phase": "满月" if i % 28 == 14 else "上弦月" if i % 28 < 14 else "下弦月",
                "moon_illumination": random.randint(0, 100)
            }
        }
        
        weather_data["forecast"]["forecastday"].append(forecast_day)
    
    return weather_data

def extract_json_from_text(text):
    """从文本中提取JSON对象，使用多种策略尝试提取"""
    import json
    import re

    def normalize_json_candidate(candidate):
        normalized = []
        in_string = False
        escape = False

        for char in candidate:
            if in_string and char in {'\n', '\r'}:
                continue

            normalized.append(char)

            if escape:
                escape = False
                continue

            if char == '\\':
                escape = True
                continue

            if char == '"':
                in_string = not in_string

        return ''.join(normalized)
    
    # 策略1：直接解析整个文本
    try:
        return json.loads(text)
    except:
        pass
    
    # 策略2：查找第一个完整的JSON对象 {内容}
    try:
        decoder = json.JSONDecoder()
        for match in re.finditer(r'{', text):
            candidate = normalize_json_candidate(text[match.start():].lstrip())
            try:
                parsed, _ = decoder.raw_decode(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    except:
        pass

    # 策略3：尝试修复常见JSON错误并解析
    try:
        # 移除可能干扰解析的引号和特殊字符
        cleaned_text = re.sub(r'[\'"`](?=[\'"`])', '', text)
        decoder = json.JSONDecoder()
        for match in re.finditer(r'{', cleaned_text):
            candidate = normalize_json_candidate(cleaned_text[match.start():].lstrip())
            try:
                parsed, _ = decoder.raw_decode(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    except:
        pass
    
    return None

if __name__ == '__main__':
    app.run(
        host=os.environ.get('YOULING_APP_HOST', '127.0.0.1'),
        port=int(os.environ.get('YOULING_APP_PORT', '5000')),
        debug=os.environ.get('YOULING_APP_DEBUG', '1').strip().lower() in {'1', 'true', 'yes', 'on'},
    )
