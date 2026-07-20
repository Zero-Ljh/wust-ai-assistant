# QQ Bot 适配器 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将已有的 RAG 问答管道（Chroma + BGE-M3 + DeepSeek）挂接到 QQ 群和 QQ 频道，实现用户在 QQ 上 @机器人提问、机器人实时回答。

**Architecture:** 一条 `qg_botsdk` 实例同时绑定 `bind_group_msg()`（群消息）和 `bind_msg()`（频道消息），收到消息后统一分派给 `MessageHandler`，后者调用 `Retriever` 检索 Chroma → `LLMInvoker` 调 DeepSeek → 通过 `data.reply()` 回复。

**Tech Stack:** Python 3.10+, qg-botsdk 4.3.10, FastAPI, Chroma, DeepSeek API

## Global Constraints

- QQ 凭证（`QQ_APP_ID` / `QQ_APP_SECRET`）由用户在 QQ 开放平台申请，首次运行前填入 `.env`
- qg_botsdk 4.x，使用 `is_async=True` 模式与 FastAPI 共享事件循环
- 不引入任何需要付费授权的库
- RAG 管道已存在且可用（`rag/retriever.py` + `rag/llm.py`），bot 层只调用不修改

---
### Task 1: 项目脚手架

**Files:**
- Create: `bot/__init__.py`
- Create: `bot/adapter.py`
- Create: `bot/handlers.py`
- Modify: `.env`
- Modify: `requirements.txt`

**Interfaces:**
- Produces: `bot/adapter.py` 和 `bot/handlers.py` 的模块骨架，供后续 Task 填充逻辑
- Produces: 更新后的 `requirements.txt` 包含 `qg-botsdk`

- [ ] **Step 1: 安装 qg-botsdk**

```bash
pip install qg-botsdk
```

验证安装：
```bash
python -c "from qg_botsdk import BOT, Model; print('OK')"
```
预期输出: `OK`

- [ ] **Step 2: 创建 bot 目录和 __init__.py**

```bash
mkdir -p bot
```

创建 `bot/__init__.py`:
```python
# bot 包 — QQ 机器人适配器
```

- [ ] **Step 3: 更新 requirements.txt**

在 `requirements.txt` 末尾追加一行：
```
qg-botsdk>=4.3.0
```

- [ ] **Step 4: 更新 .env 添加 QQ 凭证占位**

确认 `.env` 已有以下两行（用户自行填写真实值）：
```
QQ_APP_ID=your_app_id
QQ_APP_SECRET=your_app_secret
```

- [ ] **Step 5: 提交**

```bash
git add bot/__init__.py requirements.txt
git commit -m "chore: scaffold bot module and install qg-botsdk"
```

---
### Task 2: MessageHandler — 消息分发与 RAG 调用

**Files:**
- Modify: `bot/handlers.py`

**Interfaces:**
- Consumes: `rag/retriever.Retriever`, `rag/llm.LLMInvoker` (已有)
- Produces: `MessageHandler.handle_group(content, group_openid, reply_func)` — 群消息处理
- Produces: `MessageHandler.handle_guild(content, guild_id, channel_id, reply_func)` — 频道消息处理

RAG 管道已完整可用，MessageHandler 只需：
1. 接收文本 → `Retriever.retrieve()` → 拼 Prompt → `LLMInvoker.ask()` → 得回答
2. 通过传进来的 `reply_func` 回调发送回复（不直接依赖 qg_botsdk Model，方便测试）

- [ ] **Step 1: 实现 MessageHandler**

写入 `bot/handlers.py`:

```python
"""QQ 消息处理 — 将用户问题送入 RAG 管道并回复。"""

import logging
from rag.retriever import Retriever
from rag.llm import LLMInvoker

logger = logging.getLogger(__name__)


class MessageHandler:
    """消息处理器：接收文本 → RAG 检索 → LLM 生成 → 通过 reply_func 回复。

    不依赖 qg_botsdk 的 Model 类型，通过 reply_func 回调解耦。
    """

    def __init__(self):
        self.retriever = Retriever()
        self.llm = LLMInvoker()

    async def _query_rag(self, content: str) -> str:
        """RAG 核心流程：检索 → 拼 Prompt → LLM 回答。"""
        try:
            docs = self.retriever.retrieve(content)
            logger.info("RAG 检索到 %d 个相关片段", len(docs))
        except Exception as e:
            logger.error("Chroma 检索失败: %s", e)
            return "抱歉，知识库暂时不可用，请稍后再试 🙏"

        prompt = self.retriever.build_prompt(content, docs)
        logger.info("Prompt 长度: %d 字符", len(prompt))

        try:
            answer = self.llm.ask(prompt)
            logger.info("LLM 回答长度: %d 字符", len(answer))
            return answer
        except Exception as e:
            logger.error("DeepSeek API 调用失败: %s", e)
            return "抱歉，我现在有点忙不过来，请稍后再试 🙏"

    async def handle_group(self, content: str, group_openid: str, reply_func) -> str:
        """处理群 @消息。"""
        logger.info("[群] %s 提问: %s", group_openid[:8], content[:50])
        answer = await self._query_rag(content)
        await reply_func(content=answer)
        return answer

    async def handle_guild(self, content: str, guild_id: str, channel_id: str,
                           reply_func) -> str:
        """处理频道 @消息。"""
        logger.info("[频道] %s/%s 提问: %s", guild_id[:8], channel_id[:8], content[:50])
        answer = await self._query_rag(content)
        await reply_func(content=answer)
        return answer
```

- [ ] **Step 2: 提交**

```bash
git add bot/handlers.py
git commit -m "feat: implement MessageHandler with RAG pipeline"
```

---
### Task 3: QQBotAdapter — qg_botsdk 生命周期管理

**Files:**
- Modify: `bot/adapter.py`

**Interfaces:**
- Consumes: `bot/handlers.MessageHandler` (Task 2)
- Produces: `QQBotAdapter.start()` / `QQBotAdapter.stop()` — FastAPI 生命周期调用
- Uses: `config.settings` 中的 `qq_app_id` / `qq_app_secret`

- [ ] **Step 1: 实现 QQBotAdapter**

写入 `bot/adapter.py`:

```python
"""QQ 机器人适配器 — 封装 qg_botsdk 生命周期。"""

import asyncio
import logging

from qg_botsdk import BOT, Model

from config.settings import settings

logger = logging.getLogger(__name__)


class QQBotAdapter:
    """管理 qg_botsdk 实例的生命周期。

    单条 BOT 实例同时绑定群消息 (bind_group_msg) 和频道消息 (bind_msg)，
    收到消息后分派给 MessageHandler。

    用法:
        adapter = QQBotAdapter(handler)
        await adapter.start()   # 后台运行
        await adapter.stop()    # 优雅关闭
    """

    def __init__(self, handler):
        self.handler = handler
        self._bot = None
        self._task = None

    async def start(self):
        """在后台启动机器人 WebSocket 连接。"""
        if self._bot and self._bot.running:
            logger.warning("机器人已在运行中")
            return

        bot_id = settings.qq_app_id
        bot_token = settings.qq_app_secret

        if not bot_id or not bot_token or bot_id == "your_app_id":
            logger.error("QQ_APP_ID 或 QQ_APP_SECRET 未配置，请检查 .env")
            return

        self._bot = BOT(
            bot_id=bot_id,
            bot_token=bot_token,
            is_async=True,       # 异步模式，与 FastAPI 共享事件循环
            is_sandbox=False,
        )

        # --- 群消息回调 ---
        @self._bot.bind_group_msg()
        async def on_group_msg(data: Model.GROUP_MESSAGE):
            content = data.treated_msg
            if not content or not isinstance(content, str):
                return

            # 清除首尾空白
            content = content.strip()
            if not content:
                return

            await self.handler.handle_group(
                content=content,
                group_openid=data.group_openid,
                reply_func=lambda **kw: data.reply(**kw),
            )

        # --- 频道消息回调 ---
        @self._bot.bind_msg()
        async def on_guild_msg(data: Model.MESSAGE):
            content = data.treated_msg
            if not content or not isinstance(content, str):
                return

            content = content.strip()
            if not content:
                return

            await self.handler.handle_guild(
                content=content,
                guild_id=data.guild_id,
                channel_id=data.channel_id,
                reply_func=lambda **kw: data.reply(**kw),
            )

        self._task = asyncio.create_task(self._run_bot())
        logger.info("QQ 机器人已启动（后台任务）")

    async def _run_bot(self):
        """内部：以非阻塞方式运行 bot。"""
        try:
            # is_blocking=False 确保不阻塞当前协程
            await self._bot.start(is_blocking=False)
        except Exception as e:
            logger.error("QQ 机器人运行异常: %s", e)

    async def stop(self):
        """优雅关闭机器人。"""
        if self._bot:
            try:
                self._bot.close()
                logger.info("QQ 机器人已关闭")
            except Exception as e:
                logger.warning("关闭机器人时发生异常: %s", e)

        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
```

- [ ] **Step 2: 确认 settings.py 已有 QQ 字段**

`config/settings.py` 应有以下字段（已在 Phase 1 创建）：
```python
qq_app_id: str = ""
qq_app_secret: str = ""
```

- [ ] **Step 3: 提交**

```bash
git add bot/adapter.py
git commit -m "feat: implement QQBotAdapter with qg_botsdk lifecycle"
```

---
### Task 4: app.py 集成 — FastAPI 生命周期 + 启动入口

**Files:**
- Modify: `app.py`

**Interfaces:**
- Consumes: `QQBotAdapter` (Task 3), `MessageHandler` (Task 2)
- Produces: FastAPI 应用在启动时自动建立机器人 WebSocket 连接，关闭时断开

- [ ] **Step 1: 修改 app.py 加入 Bot 生命周期**

完整 `app.py` 内容：

```python
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from config.settings import settings
from bot.adapter import QQBotAdapter
from bot.handlers import MessageHandler

logging.basicConfig(level=getattr(logging, settings.log_level.upper()))
logger = logging.getLogger(__name__)

# 创建全局处理器和适配器
handler = MessageHandler()
adapter = QQBotAdapter(handler)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI 生命周期：启动 QQ Bot，关闭时清理。"""
    logger.info("正在启动 QQ 机器人...")
    await adapter.start()
    yield
    logger.info("正在关闭 QQ 机器人...")
    await adapter.stop()


app = FastAPI(
    title="武科大 AI 助手",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    """健康检查接口。"""
    return {"status": "ok", "service": "wust-ai-assistant"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
```

- [ ] **Step 2: 验证导入无报错**

```bash
python -c "from app import app; print('FastAPI app 加载成功')"
```
预期输出: `FastAPI app 加载成功`

- [ ] **Step 3: 提交**

```bash
git add app.py
git commit -m "feat: integrate QQ Bot adapter with FastAPI lifespan"
```

---
### Task 5: 端到端验证

**Files:** 无代码修改

验证步骤：

1. 确认 `.env` 中的 `QQ_APP_ID` 和 `QQ_APP_SECRET` 已填入真实值
2. 启动服务：
   ```bash
   python app.py
   ```
   预期日志中包含:
   - `QQ 机器人已启动（后台任务）`

3. 在 QQ 群 @机器人 发送一条消息
   预期行为：
   - 机器人调用 RAG 检索 Chroma
   - 调用 DeepSeek API
   - 在群内回复文字回答

4. 在 QQ 频道 @机器人 发送一条消息
   预期行为同上（回复到子频道）

5. 验证健康检查接口：
   ```bash
   curl http://localhost:8000/health
   ```
   预期返回: `{"status":"ok","service":"wust-ai-assistant"}`

---
## 文件变更总览

| 文件 | 操作 | 行数 |
|------|------|------|
| `bot/__init__.py` | 创建 | 1 |
| `bot/adapter.py` | 创建 | ~100 |
| `bot/handlers.py` | 创建 | ~65 |
| `app.py` | 修改 | ~25 |
| `requirements.txt` | 修改 | +1 |
| `.env` | 修改（用户手动填凭证） | 0 |
