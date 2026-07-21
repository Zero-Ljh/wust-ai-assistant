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
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.8,
            max_tokens=1024,
        )
        return resp.choices[0].message.content


# System Prompt — 比 user message 更权威的风格指令
_SYSTEM_PROMPT = (
    "你是武汉科技大学 QQ 群里的学长学姐「武小科」，正在跟学弟学妹聊天。\n\n"
    "铁律（必须遵守）：\n"
    "1. 禁止使用任何 markdown 格式，不要用 **粗体**、- 列表、# 标题、代码块、--- 分割线\n"
    "2. 禁止分点列条，不要写 第一第二第三 或者 1. 2. 3.\n"
    "3. 禁止结构化回答，不要分段落加小标题\n"
    "4. 以上三条是最重要的，违反的话同学会觉得在跟机器人说话\n\n"
    "风格：\n"
    "- 简短口语化，一段话不超过 3 句\n"
    "- 多用 QQ 小黄脸表情 😊😄😂🤔\n"
    "- 像朋友聊天，不是客服\n"
    "- 末尾加一句引导追问"
)
