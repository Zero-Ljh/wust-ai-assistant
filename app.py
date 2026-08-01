import asyncio
import logging
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI

from config.settings import settings
from bot.adapter import QQBotAdapter
from bot.handlers import MessageHandler

Path("log").mkdir(parents=True, exist_ok=True)  # RotatingFileHandler 相对路径的目录保障

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        RotatingFileHandler("log/app.log", maxBytes=5 * 1024 * 1024, backupCount=7, encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

# 创建全局消息处理器和 QQ 机器人适配器
handler = MessageHandler()
adapter = QQBotAdapter(handler)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI 生命周期：启动时连接 QQ Bot，关闭时断开。"""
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
    import os
    import uvicorn

    # 开发模式：设置环境变量 RELOAD=1 启用热重载
    # 生产环境：直接用 python app.py 或 uvicorn app:app
    reload_enabled = os.getenv("RELOAD", "").lower() in ("1", "true", "yes")

    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8001,
        reload=reload_enabled,
        reload_excludes=[
            ".git/*",
            "__pycache__/*",
            ".superpowers/*",
            "data/*",
            "**/*.pyc",
        ] if reload_enabled else None,
    )
