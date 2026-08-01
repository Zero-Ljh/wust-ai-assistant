"""LLM 批量生成文件关键词摘要，供路由使用（断点续跑）。

用法: python -m data.summarize_files
读取 data/file_index.json，为每个缺少 keywords 的文件调用 DeepSeek
生成 3-8 个关键词，写回文件。进度存 data/summarize_progress.json。
逐文件立即写盘（索引 + 进度），进程中断后可断点续跑。
"""

import json
import logging
from pathlib import Path

from openai import OpenAI

from config.settings import settings

logger = logging.getLogger(__name__)

INDEX_PATH = Path(__file__).parent / "file_index.json"
PROGRESS_PATH = Path(__file__).parent / "summarize_progress.json"

KEYWORDS_PROMPT = """你是文件检索专家。根据文件名、所属话题和内容摘要，输出该文件的关键词列表。
要求：
- 3-8 个词，覆盖主题、适用对象、关键政策（如"保研""成绩排名""奖学金"）
- 如果文件名或摘要中包含人名、专业名、年份等专有名词，必须原样保留为关键词（例如"张莉"、"赵恒鹏"、"计算机科学与技术"）
- 只输出 JSON 数组，例如：["保研", "推免", "成绩排名"]
"""


def _pending_entries(entries: list[dict], progress: list[str]) -> list[dict]:
    """筛选待生成关键词的文件：keywords 为空（含缺失）且未在 progress 中。

    空列表被视为待处理，因此生成失败（写回 []）的文件下次运行会重试；
    progress 只记录成功文件，避免失败文件永不重试。
    """
    return [e for e in entries if not e.get("keywords") and e["path"] not in progress]


def summarize_batch(file_entries: list[dict], client) -> list[dict]:
    """为每个文件生成 keywords，写回 entries（失败的文件 keywords=[]）。"""
    for entry in file_entries:
        prompt = (
            f"{KEYWORDS_PROMPT}\n\n"
            f"文件路径: {entry['path']}\n"
            f"所属话题: {entry.get('topic', '')}\n"
            f"内容摘要: {entry.get('summary', '')}"
        )
        try:
            resp = client.chat.completions.create(
                model=settings.deepseek_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=200,
            )
            keywords = json.loads(resp.choices[0].message.content.strip())
            entry["keywords"] = [str(k) for k in keywords][:8]
        except Exception as e:
            logger.warning("关键词生成失败 %s: %s", entry["path"], e)
            entry["keywords"] = []
    return file_entries


def _run_with_persistence(entries: list[dict], progress: list[str], client, index_path, progress_path):
    """逐文件生成 keywords 并立即持久化，进程中断时已完成文件不丢失。

    每个文件处理完立即落盘（而非全部完成后一次性写）：
    - 成功（keywords 非空）→ 立即追加到 progress 并写盘，崩溃后不再重做
    - 无论成败 → 立即把该文件 keywords 写回索引（失败为 []，下次运行重试）
    保持 summarize_batch 接口不变：每次只传单文件列表。
    返回已处理文件的列表（成功与失败均含）。
    """
    done = []
    for entry in _pending_entries(entries, progress):
        done.extend(summarize_batch([entry], client))
        if entry.get("keywords"):
            progress.append(entry["path"])
            progress_path.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")
        index_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    return done


def main():
    if not INDEX_PATH.exists():
        logger.error("file_index.json 不存在，请先运行 data/build_index.py")
        return

    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        entries = json.load(f)

    progress = []
    if PROGRESS_PATH.exists():
        progress = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))

    todo = _pending_entries(entries, progress)
    if not todo:
        print(f"全部 {len(entries)} 个文件已有 keywords，跳过")
        return

    client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_api_base)
    done = _run_with_persistence(entries, progress, client, INDEX_PATH, PROGRESS_PATH)
    print(f"完成 {len(done)} 个文件，共 {len(entries)} 个")

    # 展示抽样
    for e in done[:5]:
        print(f"  [{e.get('topic')}] {Path(e['path']).name} -> {e.get('keywords')}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
