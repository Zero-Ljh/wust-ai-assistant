# QQ Bot 适配器 — 设计文档

> 武科大 AI 助手 Phase 1 的子组件：QQ 官方 OpenAPI v2 机器人集成

## 目标

搭建 QQ 机器人适配层，将已有的 RAG 问答管道（Chroma + BGE-M3 + DeepSeek）挂接到 QQ 群和 QQ 频道，实现用户在 QQ 上提问、机器人实时回答的闭环。

## 架构

```
┌──────────────────────────────────────────────────┐
│ app.py (FastAPI)                                   │
│  ┌──────────────────────┐   ┌──────────────────┐  │
│  │ bot/adapter.py       │   │ bot/handlers.py  │  │
│  │  QQBotAdapter        │──▶│  MessageHandler   │  │
│  │  ├─ bot_group (群)    │   │  ├─ handle_group │  │
│  │  ├─ bot_guild (频道)  │   │  ├─ handle_guild │  │
│  │  └─ _on_message()    │   │  └─ _reply()     │  │
│  └──────────────────────┘   └────────┬─────────┘  │
│                                       │            │
│                              ┌────────▼─────────┐  │
│                              │ rag/             │  │
│                              │  Retriever       │  │
│                              │  LLMInvoker      │  │
│                              └──────────────────┘  │
└──────────────────────────────────────────────────┘
```

## 模块设计

### 1. bot/adapter.py — QQ Bot 适配器

**职责：** qg_botsdk 生命周期管理、消息回调分派。

```python
class QQBotAdapter:
    """
    封装两个 qg_botsdk Bot 实例：
      - bot_group: 群消息（BotType.room）
      - bot_guild: 频道消息（BotType.qqguild）
    
    启动时分别建立 WebSocket 连接，收到消息后统一回调 _on_message，
    按消息来源字段分派给 handler。
    """

    def __init__(self, handler: "MessageHandler"):
        self.handler = handler
        # 从 settings 读取 app_id / app_secret
        # 初始化两个 Bot 实例

    async def start(self):
        """异步启动两个 WebSocket 连接（bind_thread=False）。"""
        task_group = asyncio.gather(
            self.bot_group.start(),
            self.bot_guild.start(),
        )

    async def stop(self):
        """关闭两个 Bot 实例。"""

    # qg_botsdk 回调装饰器：
    # @bot_group.on_event(EventType.AT_MESSAGE_CREATE) 群@消息
    # @bot_guild.on_event(EventType.AT_MESSAGE_CREATE) 频道@消息
    def _on_group_msg(self, data):
        self.handler.handle_group(...)

    def _on_guild_msg(self, data):
        self.handler.handle_guild(...)
```

**关键设计：**
- 两个 Bot 实例共享同一个 `MessageHandler`，避免重复初始化 RAG 组件
- `start()` 用 `asyncio.gather` 并发启动两个连接
- `stop()` 提供优雅关闭，保证进程退出时断开 WS 连接

### 2. bot/handlers.py — 消息处理

**职责：** 接收消息 → RAG 检索 → LLM 生成 → 回复。

```python
class MessageHandler:
    """
    无状态消息处理器。每次消息独立走完整 RAG 流程。
    """

    def __init__(self):
        self.retriever = Retriever()
        self.llm = LLMInvoker()

    async def handle_group(self, content: str, group_openid: str, adapter) -> str:
        """群 @消息处理。"""
        docs = self.retriever.retrieve(content)
        prompt = self.retriever.build_prompt(content, docs)
        answer = self.llm.ask(prompt)
        self._reply_group(adapter, group_openid, answer)
        return answer

    async def handle_guild(self, content: str, guild_id: str, channel_id: str, adapter) -> str:
        """频道 @消息处理。"""
        docs = self.retriever.retrieve(content)
        prompt = self.retriever.build_prompt(content, docs)
        answer = self.llm.ask(prompt)
        self._reply_guild(adapter, guild_id, channel_id, answer)
        return answer
```

### 3. app.py 改动

FastAPI 的 lifespan 机制管理 Bot 生命周期：

```python
from contextlib import asynccontextmanager
import asyncio
from bot.adapter import QQBotAdapter
from bot.handlers import MessageHandler

handler = MessageHandler()
adapter = QQBotAdapter(handler)

@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(adapter.start())
    yield
    await adapter.stop()
    task.cancel()

app = FastAPI(lifespan=lifespan)
```

## qg_botsdk 使用要点

| 项目 | 说明 |
|------|------|
| Python 包 | `pip install qg_botsdk` |
| 群 Bot 类型 | `BotType.room` |
| 频道 Bot 类型 | `BotType.qqguild` |
| 群消息事件 | `@bot.on_event(EventType.AT_MESSAGE_CREATE)` |
| 频道消息事件 | 同上，但消息体中带 `guild_id` |
| 回复群消息 | `bot.api.post_group_message(group_openid, content)` |
| 回复频道消息 | `bot.api.post_message(channel_id, content)` |
| 鉴权 | SDk 自动从环境变量 `QQ_APP_ID` / `QQ_APP_SECRET` 读取 |

## 消息来源判断逻辑

QQ API v2 的消息体 JSON 结构：
```json
{
  "id": "msg_id",
  "group_openid": "xxx",     // 群消息有此字段
  "guild_id": "xxx",         // 频道消息有此字段
  "channel_id": "xxx",       // 频道消息有此字段
  "content": "用户消息内容",
  "author": { "id": "user_id" }
}
```

判断逻辑：
- `group_openid` 存在 → 群消息 → `handle_group()`
- `guild_id` 存在 → 频道消息 → `handle_guild()`

## 错误处理

| 场景 | 处理方式 |
|------|---------|
| WebSocket 断开 | qg_botsdk 自动重连（内置心跳+重试） |
| DeepSeek API 超时 | 回复"抱歉，我现在有点忙不过来，请稍后再试 🙏" |
| Chroma 查询失败 | 回复"知识库暂时不可用，请稍后重试" |
| 消息内容为空/含敏感词 | 忽略，不回复 |

## 待实现功能（Phase 1 不包含）

- 源文件推送（富媒体消息 msg_type=7）
- 上下文记忆（多轮对话）
- 关键词过滤 / 频率限制
- 管理命令（/reload 重载知识库）
