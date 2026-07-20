from openai import OpenAI

from config.settings import settings


class LLMInvoker:
    """DeepSeek V4 Flash API 调用封装。"""

    def __init__(self):
        self.client = OpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_api_base,
        )
        self.model = settings.deepseek_model

    def ask(self, prompt: str) -> str:
        """发送 prompt，返回模型回答。"""
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=1024,
        )
        return resp.choices[0].message.content
