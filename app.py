import logging
from fastapi import FastAPI
from config.settings import settings

logging.basicConfig(level=getattr(logging, settings.log_level.upper()))
logger = logging.getLogger(__name__)

app = FastAPI(title="武科大 AI 助手", version="0.1.0")


@app.get("/health")
async def health():
    """健康检查接口。"""
    return {"status": "ok", "service": "wust-ai-assistant"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
