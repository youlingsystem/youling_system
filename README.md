# Youling System 

这是一个项目的说明文档。需要的点也可以写进readme中，大家如果有更改，最好在readme里面注明一下，要不然其他人看不懂

##  未来规划与核心概念
### 1、炒Agent的概念
* RAG从被动获取变成主动搜索。
* 主动规划路线
* 个性化“全过程的旅游陪伴”，记忆管理，自动游迹，信息整合：抖音，小红书，携程，大众点评，美团等平台

### 2、前端展示更新
* 类似高德的路径规划
* 知识图谱展示优化，热门景点，小众宝藏，两个图谱

### - Agent
* **Tools**：Agent的能力（都能干什么）
* （预算，路程远近，口味）我在一个地方看附近吃什么，->查看各平台推荐系统输出的topk，去b站，抖音评论区，交叉验证，最终得到决策。
* Agent对于用户画像 -> `setUserImage`
* Agent对于各平台的搜索 -> `CallMiniAgent(plan)`
* `sumerize`
* 大小Agent

## 更新日志

* **2026年3月5日**：第一次上传项目代码。
* 更新 README 文档

## nanobot 接入说明

当前项目已经支持把 `/api/chat` 切换到 `nanobot` 作为回答后端，前端页面不需要改。

### 1. 先初始化 nanobot

如果你使用当前这份本地源码目录 `/home/bjx/youlingbot`：

```bash
cd /home/bjx/youlingbot
python3.13 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
nanobot onboard -w /home/bjx/youling_system
```

然后编辑 `~/.nanobot/config.json`，至少补上模型和 API Key。

### 2. 启动 youling_system 时切换后端

```bash
cd /home/bjx/youling_system
export YOULING_CHAT_BACKEND=nanobot
export YOULING_NANOBOT_ROOT=/home/bjx/youlingbot
export YOULING_NANOBOT_PYTHON=/home/bjx/youlingbot/.venv/bin/python
# 如果你的 nanobot 配置文件不在默认位置，再额外设置：
# export YOULING_NANOBOT_CONFIG=/path/to/config.json
python3 app_integrated.py
```

或者直接一键启动：

```bash
cd /home/bjx/youling_system
bash start_nanobot_frontend.sh
```

### 3. 调用方式

现有页面会继续请求 `/api/chat`。
如果你想手动测试，可以这样调用：

```bash
curl 'http://127.0.0.1:5000/api/chat?backend=nanobot&prompt=帮我规划1天杭州西湖路线'
```

或者 POST：

```bash
curl -X POST 'http://127.0.0.1:5000/api/chat' \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"帮我规划1天杭州西湖路线","backend":"nanobot"}'
```

### 4. 当前接入方式说明

这是一个“最小可用”桥接方案：Flask 后端会调用 `nanobot agent -m`，并把返回结果重新包装成当前前端可识别的流式格式。当前版本会优先使用 `YOULING_NANOBOT_PYTHON`，默认指向 `/home/bjx/youlingbot/.venv/bin/python`，因此前端服务和 nanobot 可以使用不同的 Python 环境。

优点：
- 不需要重写前端。
- 可以先快速验证 nanobot 是否适合当前旅游问答场景。
- 后续可以再升级成 webhook channel 或 MCP 工具接入。

注意：
- 如果出现 `No module named 'prompt_toolkit'`，说明 nanobot 依赖还没装完。
- `extract_preferences=true` 的偏好提取流程目前仍然走项目原有逻辑，没有切到 nanobot。
- 如果你希望 nanobot 深度调用项目里的路线规划、天气、图谱等能力，下一步建议把 `youling_system` 封装成 MCP server 或 nanobot webhook channel。
