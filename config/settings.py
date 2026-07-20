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

    # 通用
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
