from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # QQ 机器人
    qq_app_id: str = ""
    qq_app_secret: str = ""

    # DeepSeek
    deepseek_api_key: str = ""
    deepseek_api_base: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"  # V4 Flash

    # Chroma
    chroma_persist_dir: str = "./chroma_data"
    chroma_collection_name: str = "wust_knowledge"

    # RAG
    rag_top_k: int = 3
    rag_chunk_size: int = 512

    # 检索质量
    ultra_long_threshold: int = 50000   # 超过该字符数的文件启用分级加载
    max_context_chars: int = 30000      # 对话上下文预算（字符）
    llm_timeout: int = 60               # LLM 请求超时（秒）
    llm_max_retries: int = 3            # LLM 请求最大重试次数
    send_interval: float = 0.5          # 发送消息最小间隔（秒）
    image_cache_ttl: int = 3600         # 图片搜索结果缓存 TTL（秒）

    # 通用
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
