# 武科大 AI 助手改造实施计划（检索质量 + 对话连贯性重构）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 通过 4 个阶段（检索质量 → 连贯性 → 健壮性 → 工程化）改造项目，使回答更准确（数字可溯源、自检修正）、对话更连贯（净化存储、预算管理、群聊人标记）、工程更健康（删死代码、SQLite 持久化、测试）。

**Architecture:** 纯 LLM 路由（删除 Chroma/BGE-M3）；消息动态组装（system + 滚动摘要 + 净化历史 + 当前回合）；选中文件全文加载进 prompt 并加章节标记；SQLite 持久化会话与用户记忆。

**Tech Stack:** Python 3.10+、FastAPI、qg_botsdk、openai（DeepSeek）、httpx、sqlite3（标准库）、pytest

## Global Constraints

- **质量优先，成本不设限**：不得为省 token/省调用牺牲质量；话题检测与路由保持两次独立调用；选中文件默认全文加载；每轮有参考信息的回答强制自检
- 系统 prompt（`_SYSTEM_HEAD`/`_SYSTEM_TAIL`、人设、示例对话）一字不改，只允许在 `qa_prompt.py` 和自检 prompt 中新增约束
- 所有 API 密钥存 `.env`，测试不得依赖真实 API key（mock LLM）
- 提交格式：`type: 简短描述`（feat/fix/refactor/chore/docs/test）
- Windows 环境，命令用 `python`；路径用正斜杠
- 每阶段结束写 learnings 文件到 `.ai-workflow/learnings/`

---

## 文件结构总览

| 文件 | 责任 | 动作 |
|------|------|------|
| `config/settings.py` | 配置（新增质量相关项） | 修改 |
| `data/file_loader.py` | 章节结构化 + 超长分级读取 | 新建 |
| `data/summarize_files.py` | LLM 批量结构化摘要（断点续跑） | 新建 |
| `data/build_index.py` | 索引生成（输出扩展 keywords） | 修改 |
| `rag/file_router.py` | JSON 路由 + 校验 + 重试 + 关键词兜底 | 重写 |
| `rag/retriever.py` | 全文加载 + 排序 + 超长分级 | 重写 |
| `rag/llm.py` | 超时/重试/错误分类 + 自检 | 修改 |
| `config/prompts/qa_prompt.py` | 引用约束规则 | 修改 |
| `data/storage.py` | SQLite 存储层（sessions + user_memory + 迁移） | 新建 |
| `bot/session.py` | 净化历史 + 滚动摘要 + 动态组装 | 重写 |
| `bot/user_memory.py` | 换 SQLite 底座（接口不变） | 重写 |
| `bot/handlers.py` | _process 重构（组装/净化/[READ:]/自检/话题压缩） | 重写 |
| `bot/adapter.py` | 群聊昵称标记 + 移除发送逻辑 | 修改 |
| `bot/qq_sender.py` | 发送模块（文字/图片/文件/分段/限速） | 新建 |
| `bot/image_search.py` | 缓存 + Bing 兜底 | 修改 |
| `app.py` | 日志（请求 ID + 文件 handler） | 修改 |
| `tests/` | 单测 + mock LLM 集成测试 | 新建 |
| `requirements.txt` / `chroma_data/` / `rag/chroma_client.py` 等 | 死代码删除 | 删除 |

---

## 阶段 1：检索质量

### Task 1: 测试骨架 + 配置新增

**Files:**
- Create: `tests/__init__.py`、`tests/conftest.py`
- Modify: `config/settings.py`
- Test: `tests/test_settings.py`

**Interfaces:**
- Consumes: 无
- Produces: `tests/conftest.py` 提供 `import_paths` fixture（把项目根加入 sys.path，保证 `pytest` 直接可用）；settings 新增字段：`ultra_long_threshold: int = 50000`、`max_context_chars: int = 30000`、`llm_timeout: int = 60`、`llm_max_retries: int = 3`、`send_interval: float = 0.5`、`image_cache_ttl: int = 3600`

- [ ] **Step 1: 写失败的测试**

`tests/test_settings.py`:
```python
from config.settings import settings


def test_new_quality_settings_exist():
    assert settings.ultra_long_threshold == 50000
    assert settings.max_context_chars == 30000
    assert settings.llm_timeout == 60
    assert settings.llm_max_retries == 3
    assert settings.send_interval == 0.5
    assert settings.image_cache_ttl == 3600
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_settings.py -v`
Expected: FAIL — `AttributeError: 'Settings' object has no attribute 'ultra_long_threshold'`

- [ ] **Step 3: 实现**

`tests/conftest.py`:
```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
```

`tests/__init__.py` — 空文件。

`config/settings.py` 在 `# RAG` 段落追加（保留 `rag_top_k` 等旧字段到 Task 16 再删）：
```python
    # 检索质量
    ultra_long_threshold: int = 50000   # 超过该字符数的文件启用分级加载
    max_context_chars: int = 30000      # 对话上下文预算（字符）
    llm_timeout: int = 60               # LLM 请求超时（秒）
    llm_max_retries: int = 3            # LLM 请求最大重试次数
    send_interval: float = 0.5          # 发送消息最小间隔（秒）
    image_cache_ttl: int = 3600         # 图片搜索结果缓存 TTL（秒）
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/ -v`
Expected: PASS (1 passed)

- [ ] **Step 5: 提交**

```bash
git add tests/ config/settings.py
git commit -m "test: 新增 pytest 骨架与质量配置项"
```

---

### Task 2: file_loader — 章节结构化 + 超长分级读取

**Files:**
- Create: `rag/file_loader.py`
- Test: `tests/test_file_loader.py`

**Interfaces:**
- Consumes: `data.loader.load_file_content(filepath) -> str | None`
- Produces:
  - `structure_text(text: str) -> str` — 在每个章节标题行前插入 `【章节 N】` 标记
  - `build_section_index(text: str) -> list[dict]` — 返回 `[{"title": str, "start": int, "end": int}]`（字符偏移）
  - `get_section_content(text: str, section_title: str) -> str | None` — 按标题取章节内容
  - `load_structured(filepath: str, ultra_long: int) -> tuple[str, list[dict]]` — 返回 `(加载文本, 章节索引)`；全文 ≤ ultra_long 时结构化为带标记全文；否则仅返回 `"摘要：" + 全文前 500 字 + 章节清单`，供 [READ:] 分级

- [ ] **Step 1: 写失败的测试**

`tests/test_file_loader.py`:
```python
from rag.file_loader import (
    build_section_index, get_section_content, load_structured, structure_text,
)

SAMPLE = """第一章 总则
第一条 本规定适用于全体本科生。
第二章 奖学金
第二条 一等奖学金5000元。
第三条 综合测评排名前30%。
"""


def test_build_section_index():
    idx = build_section_index(SAMPLE)
    assert len(idx) == 2
    assert idx[0]["title"] == "第一章 总则"
    assert idx[1]["title"] == "第二章 奖学金"


def test_get_section_content():
    idx = build_section_index(SAMPLE)
    content = get_section_content(SAMPLE, "第二章 奖学金")
    assert "一等奖学金5000元" in content
    assert "总则" not in content


def test_structure_text_adds_marks():
    out = structure_text(SAMPLE)
    assert "【章节 1】第一章 总则" in out
    assert "【章节 2】第二章 奖学金" in out


def test_load_structured_short_file_full_text(tmp_path):
    fp = tmp_path / "a.txt"
    fp.write_text(SAMPLE, encoding="utf-8")
    text, idx = load_structured(str(fp), ultra_long=50000)
    assert "第一条 本规定适用于全体本科生" in text  # 全文保留
    assert "第二章 奖学金" in text
    assert len(idx) == 2


def test_load_structured_ultra_long_uses_abridged(tmp_path):
    fp = tmp_path / "big.txt"
    fp.write_text(SAMPLE * 20000, encoding="utf-8")  # > 50000 字符
    text, idx = load_structured(str(fp), ultra_long=50000)
    assert "章节清单" in text       # 分级模式：摘要+清单
    assert len(text) < 3000
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_file_loader.py -v`
Expected: FAIL — ModuleNotFoundError

- [ ] **Step 3: 实现**

`rag/file_loader.py`:
```python
"""文件加载与结构化 — 全文加载 + 章节标记 + 超长文件分级读取。

质量优先：默认全文加载，仅超长文件（> ultra_long 字符）启用
"摘要 + 章节清单"分级，配合 [READ: 文件名#章节] 定点读取。
"""

import re
from pathlib import Path

from data.loader import load_file_content

# 章节标题行匹配模式（按优先级尝试）
SECTION_PATTERNS = [
    re.compile(r"^#{1,6}\s+.+"),
    re.compile(r"^第[一二三四五六七八九十百\d]+[章节部篇][^\n]{0,40}$"),
    re.compile(r"^[一二三四五六七八九十]+、[^\n]{0,40}$"),
    re.compile(r"^\d+\.\d+(\.\d+)?[\s、.][^\n]{0,40}$"),
]

TITLE_MARK_PREFIX = "【章节 "


def _is_section_title(line: str) -> bool:
    return any(p.match(line.strip()) for p in SECTION_PATTERNS)


def build_section_index(text: str) -> list[dict]:
    """按标题行切分章节，返回 [{title, start, end}]（字符偏移）。"""
    sections = []
    lines = text.splitlines(keepends=True)
    offset = 0
    current = None
    for line in lines:
        if _is_section_title(line):
            if current:
                current["end"] = offset
                sections.append(current)
            current = {"title": line.strip(), "start": offset, "end": len(text)}
        offset += len(line)
    if current:
        current["end"] = len(text)
        sections.append(current)
    return sections


def get_section_content(text: str, section_title: str) -> str | None:
    """按标题取章节内容；标题模糊匹配（包含即可）。"""
    for sec in build_section_index(text):
        if section_title.strip() in sec["title"] or sec["title"] in section_title.strip():
            return text[sec["start"]:sec["end"]]
    return None


def structure_text(text: str) -> str:
    """在章节标题行前插入【章节 N】标记，辅助 LLM 定位（不改内容）。"""
    out = []
    count = 0
    for line in text.splitlines(keepends=True):
        if _is_section_title(line):
            count += 1
            out.append(f"{TITLE_MARK_PREFIX}{count}】{line}")
        else:
            out.append(line)
    return "".join(out)


def load_structured(filepath: str, ultra_long: int) -> tuple[str, list[dict]]:
    """加载文件为 LLM 可用文本。

    全文 ≤ ultra_long：结构化（带章节标记）全文 + 完整章节索引。
    超过 ultra_long：返回摘要 + 章节清单（触发 [READ:] 分级读取）。
    """
    content = load_file_content(filepath) or ""
    if len(content) <= ultra_long:
        return structure_text(content), build_section_index(content)

    sections = build_section_index(content)
    listing = "\n".join(f"- {s['title']}" for s in sections) or "（无章节标题）"
    abridged = (
        f"【超长文件】共 {len(content)} 字符，{len(sections)} 个章节。\n"
        f"摘要（全文开头）：{content[:500]}\n"
        f"章节清单：\n{listing}\n"
        f"如需某章节详细内容，请用 [READ: {Path(filepath).name}#章节标题]"
    )
    return abridged, sections
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_file_loader.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: 提交**

```bash
git add rag/file_loader.py tests/test_file_loader.py
git commit -m "feat: 新增文件章节结构化与超长分级读取"
```

---

### Task 3: 结构化摘要生成（summarize_files）+ 索引扩展

**Files:**
- Create: `data/summarize_files.py`
- Modify: `data/build_index.py`
- Test: `tests/test_summarize_files.py`（mock LLM）

**Interfaces:**
- Consumes: `data.build_index.collect_source_files() -> list[dict]`（现成）；settings 的 DeepSeek 配置
- Produces:
  - `summarize_batch(file_entries: list[dict], client) -> list[dict]` — 每个文件追加 `keywords: list[str]`（LLM 生成），失败的文件保留 `keywords: []`
  - `main()` — 断点续跑：读 `data/file_index.json`，跳过已有 keywords 的条目，进度存 `data/summarize_progress.json`
  - `build_index.py` 的 `collect_source_files()` 为每个文件预置 `"keywords": []`

- [ ] **Step 1: 写失败的测试**

`tests/test_summarize_files.py`:
```python
import json
from unittest.mock import Mock

from data.summarize_files import summarize_batch


class FakeResp:
    choices = [Mock()]

    def __init__(self, text):
        self.choices[0].message.content = text


class FakeClient:
    def __init__(self, text):
        self._text = text
        self.chat = Mock()
        self.chat.completions.create.return_value = FakeResp(text)

    def create_calls(self):
        return self.chat.completions.create.call_count


def test_summarize_batch_adds_keywords():
    entries = [
        {"path": "03-教务学业/保研推免/细则.txt", "topic": "保研推免", "summary": "推免细则"},
        {"path": "04-校园生活/食堂/食堂介绍.txt", "topic": "食堂", "summary": "食堂分布"},
    ]
    client = FakeClient('["保研", "推免", "成绩排名"]')
    out = summarize_batch(entries, client)
    assert out[0]["keywords"] == ["保研", "推免", "成绩排名"]
    assert out[1]["keywords"] == ["保研", "推免", "成绩排名"]  # mock 固定返回


def test_summarize_batch_handles_bad_json():
    entries = [{"path": "a.txt", "topic": "t", "summary": "s"}]
    client = FakeClient("不是JSON")
    out = summarize_batch(entries, client)
    assert out[0]["keywords"] == []
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_summarize_files.py -v`
Expected: FAIL — ModuleNotFoundError

- [ ] **Step 3: 实现**

`data/summarize_files.py`:
```python
"""LLM 批量生成文件关键词摘要，供路由使用（断点续跑）。

用法: python -m data.summarize_files
读取 data/file_index.json，为每个缺少 keywords 的文件调用 DeepSeek
生成 3-8 个关键词，写回文件。进度存 data/summarize_progress.json。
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
- 只输出 JSON 数组，例如：["保研", "推免", "成绩排名"]
"""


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


def main():
    if not INDEX_PATH.exists():
        logger.error("file_index.json 不存在，请先运行 data/build_index.py")
        return

    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        entries = json.load(f)

    progress = []
    if PROGRESS_PATH.exists():
        progress = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))

    todo = [e for e in entries if e.get("keywords") is None and e["path"] not in progress]
    if not todo:
        print(f"全部 {len(entries)} 个文件已有 keywords，跳过")
        return

    client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_api_base)
    done = summarize_batch(todo, client)

    # 写回索引 + 进度
    done_paths = [e["path"] for e in done]
    progress.extend(done_paths)
    PROGRESS_PATH.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")

    by_path = {e["path"]: e for e in done}
    for e in entries:
        if e["path"] in by_path:
            e["keywords"] = by_path[e["path"]].get("keywords", [])
    INDEX_PATH.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"完成 {len(done)} 个文件，共 {len(entries)} 个")

    # 展示抽样
    for e in done[:5]:
        print(f"  [{e.get('topic')}] {Path(e['path']).name} -> {e.get('keywords')}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
```

`data/build_index.py` 的 `collect_source_files()`（L64-70）中 files.append 的 dict 增加 `"keywords": []`：
```python
                files.append({
                    "path": str(rel_path),  # 改为相对路径！
                    "topic": topic_name,
                    "category": category,
                    "summary": summary or topic_name,
                    "keywords": [],
                })
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_summarize_files.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: 提交**

```bash
git add data/summarize_files.py data/build_index.py tests/test_summarize_files.py
git commit -m "feat: LLM 关键词批量生成与索引扩展"
```

---

### Task 4: file_router 重写 — JSON 输出 + 校验 + 重试 + 关键词兜底

**Files:**
- Rewrite: `rag/file_router.py`
- Test: `tests/test_file_router.py`

**Interfaces:**
- Consumes: `rag.file_loader.load_structured`（Task 2 不需要，本任务只路由）；`data/file_index.json`（含 keywords）
- Produces:
  - `FileRouter.route(question: str) -> list[dict]` — 返回 `[{"path": str, "reason": str}]`（**注意接口变化：原来返回 list[str]，现返回带 reason 的 dict 列表**，handlers/retriever 在 Task 6 同步适配）
  - `FileRouter._keyword_fallback(question: str) -> list[str]` — 关键词匹配兜底
  - 索引文本按 category 分组，每项 `[topic] path — keywords 前 4 个 — summary 前 60 字`

- [ ] **Step 1: 写失败的测试**

`tests/test_file_router.py`:
```python
import json
from pathlib import Path
from unittest.mock import Mock, patch

from rag.file_router import FileRouter


def _make_index(tmp_path, entries):
    idx = tmp_path / "file_index.json"
    idx.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return idx


def test_parse_json_result():
    router = FileRouter()
    router._index = [{"path": "a.txt", "topic": "t", "category": "c", "summary": "s", "keywords": []}]
    result = '[\n  {"path": "a.txt", "reason": "保研细则"}\n]'
    assert router._parse_result(result) == [{"path": "a.txt", "reason": "保研细则"}]


def test_parse_result_rejects_unknown_path():
    router = FileRouter()
    router._index = [{"path": "a.txt", "topic": "t", "category": "c", "summary": "s", "keywords": []}]
    result = '[{"path": "not-in-index.pdf", "reason": "x"}]'
    assert router._parse_result(result) == []


def test_parse_result_handles_junk():
    router = FileRouter()
    router._index = []
    assert router._parse_result("无") == []
    assert router._parse_result("") == []


def test_keyword_fallback():
    router = FileRouter()
    router._index = [
        {"path": "保研.txt", "topic": "保研推免", "category": "c", "summary": "细则", "keywords": ["保研", "排名"]},
        {"path": "食堂.txt", "topic": "食堂", "category": "c", "summary": "分布", "keywords": ["食堂", "餐厅"]},
    ]
    hit = router._keyword_fallback("计算机学院保研名额多少")
    assert hit == ["保研.txt"]


def test_route_retries_on_bad_json(tmp_path):
    from rag import file_router as fr
    fr.INDEX_PATH = _make_index(tmp_path, [{"path": "a.txt", "topic": "t", "category": "c", "summary": "s", "keywords": []}])

    client = Mock()
    results = ["不是JSON", '[{"path": "a.txt", "reason": "r"}]']
    client.chat.completions.create.side_effect = [
        Mock(choices=[Mock(message=Mock(content=results[0]))]),
        Mock(choices=[Mock(message=Mock(content=results[1]))]),
    ]
    router = FileRouter()
    router._client = client
    out = router.route("保研")
    assert out == [{"path": "a.txt", "reason": "r"}]
    assert client.chat.completions.create.call_count == 2
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_file_router.py -v`
Expected: FAIL — 新方法不存在 / route 返回类型不符

- [ ] **Step 3: 实现（整体重写 file_router.py）**

```python
"""LLM 文件路由 — 从知识库中选出最匹配用户问题的源文件。

质量优先：路由输出 JSON（路径+理由），严格校验；失败自动重试；
全部失败走关键词匹配兜底。
"""

import json
import logging
import re
from pathlib import Path

from openai import OpenAI

from config.settings import settings
from data.loader import load_file_content

logger = logging.getLogger(__name__)

INDEX_PATH = Path(__file__).parent.parent / "data" / "file_index.json"
KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"

ROUTER_PROMPT = """你是一个文件检索员。根据用户的问题，从以下文件索引中选出所有相关文件。

关键规则：
- 先对准主题（中括号[]里的分类），再匹配文件名和关键词
- 只要跟问题沾边的都选上，不要只挑一个
- 例如：问"计算机学院保研" → 选[保研推免]里所有带计科院/计算机的文件

输出格式：JSON 数组，每项包含 path 和 reason，例如：
[{"path": "03-教务学业/保研推免/xx.txt", "reason": "包含保研条件"}]
如果没有相关文件，输出：无"""


class FileRouter:
    """用 LLM 选择最匹配用户问题的源文件。"""

    def __init__(self):
        self._index: list[dict] | None = None
        self._client = OpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_api_base,
        )

    @property
    def index(self) -> list[dict]:
        if self._index is None:
            self._load_index()
        return self._index

    def _load_index(self):
        if not INDEX_PATH.exists():
            logger.error("文件索引不存在，请先运行 data/build_index.py")
            self._index = []
            return
        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            self._index = json.load(f)
        logger.info("加载文件索引：%d 个源文件", len(self._index))

    def _build_index_text(self) -> str:
        """索引按 category 分组展示，每项带关键词。"""
        groups: dict[str, list[str]] = {}
        for f in self.index:
            g = groups.setdefault(f.get("category", "未分类"), [])
            kws = "、".join(f.get("keywords", [])[:4])
            summary = (f.get("summary") or "")[:60]
            g.append(f"- [{f.get('topic', '')}] {f['path']}（关键词：{kws or '无'}；{summary}）")
        return "\n".join(
            f"## {cat}\n" + "\n".join(lines) for cat, lines in groups.items()
        )

    def _parse_result(self, result: str) -> list[dict]:
        """解析路由输出，过滤索引外路径。"""
        result = (result or "").strip()
        if not result or result == "无":
            return []
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            # 兜底：提取 JSON 数组子串
            m = re.search(r"\[.*\]", result, re.S)
            if not m:
                return []
            try:
                data = json.loads(m.group())
            except json.JSONDecodeError:
                return []

        valid_paths = {f["path"] for f in self.index}
        out = []
        for item in data:
            p = str(item.get("path", ""))
            if p in valid_paths:
                out.append({"path": p, "reason": str(item.get("reason", ""))})
        return out

    def route(self, question: str) -> list[dict]:
        """根据问题选出相关文件，返回 [{"path", "reason"}]；无匹配返回 []。"""
        if not self.index:
            logger.warning("文件索引为空，无法路由")
            return []

        index_text = self._build_index_text()
        prompt = f"{ROUTER_PROMPT}\n\n## 文件索引\n{index_text}\n\n## 用户问题\n{question}"

        last_error = None
        for attempt in range(2):
            temp = 0.1 if attempt == 0 else 0.0
            try:
                resp = self._client.chat.completions.create(
                    model=settings.deepseek_model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temp,
                    max_tokens=2000,
                )
                result = resp.choices[0].message.content.strip()
                matched = self._parse_result(result)
                if matched:
                    logger.info("LLM 路由选择 %d 个文件", len(matched))
                    return matched
                last_error = f"解析为空: {result[:60]}"
            except Exception as e:
                last_error = str(e)
                logger.warning("路由第 %d 次失败: %s", attempt + 1, e)

        logger.warning("LLM 路由失败（%s），尝试关键词兜底", last_error)
        return [{"path": p, "reason": "关键词兜底"} for p in self._keyword_fallback(question)]

    def _keyword_fallback(self, question: str) -> list[str]:
        """关键词包含匹配兜底。"""
        hits = []
        for f in self.index:
            kws = f.get("keywords", []) + [f.get("topic", ""), f.get("category", "")]
            for kw in kws:
                if kw and kw in question:
                    hits.append(f["path"])
                    break
        return hits[:5]

    def get_file_content(self, filepath: str) -> str | None:
        """读取文件的完整内容（支持相对路径）。"""
        full_path = filepath
        if not Path(filepath).is_absolute():
            full_path = str(KNOWLEDGE_ROOT / filepath)
        return load_file_content(full_path)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_file_router.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: 提交**

```bash
git add rag/file_router.py tests/test_file_router.py
git commit -m "feat: 路由输出 JSON 化 + 校验重试 + 关键词兜底"
```

---

### Task 5: retriever 重写 — 全文加载 + 排序 + [READ:] 支持

**Files:**
- Rewrite: `rag/retriever.py`
- Test: `tests/test_retriever.py`

**Interfaces:**
- Consumes: `FileRouter.route() -> list[dict]`（Task 4 新签名）；`rag.file_loader.load_structured()`
- Produces:
  - `LlmFileRetriever.retrieve(query: str) -> list[dict]` — 返回 `[{"text": str, "metadata": {"source", "sections"}}]`，文件按路由返回顺序排列（相关度优先），短/中文件全文结构化文本，超长文件为分级摘要文本
  - `LlmFileRetriever.read_section(source: str, section_title: str) -> str | None` — [READ:] 定点读取
  - 文件不存在/读取失败 → 跳过不报错

- [ ] **Step 1: 写失败的测试**

`tests/test_retriever.py`:
```python
from unittest.mock import Mock, patch

from rag.retriever import LlmFileRetriever


def test_retrieve_returns_docs_with_reason_order(tmp_path):
    router = Mock()
    router.route.return_value = [
        {"path": "03-教务学业/保研推免/细则.txt", "reason": "主要"},
        {"path": "04-校园生活/食堂/食堂.txt", "reason": "次要"},
    ]

    r = LlmFileRetriever()
    r.router = router

    with patch("rag.file_loader.load_structured") as mock_load:
        mock_load.side_effect = lambda fp, ultra: ("【章节 1】第一章 总则\n内容", [{"title": "第一章 总则"}])
        docs = r.retrieve("保研")
        assert [d["metadata"]["source"] for d in docs] == [
            "03-教务学业/保研推免/细则.txt",
            "04-校园生活/食堂/食堂.txt",
        ]
        assert "【章节 1】" in docs[0]["text"]
        assert docs[0]["metadata"]["sections"] == [{"title": "第一章 总则"}]


def test_retrieve_skips_missing_files():
    router = Mock()
    router.route.return_value = [{"path": "不存在/文件.txt", "reason": ""}]
    r = LlmFileRetriever()
    r.router = router
    with patch("rag.file_loader.load_structured", return_value=(None, [])):
        assert r.retrieve("x") == []
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_retriever.py -v`
Expected: FAIL — 接口不匹配

- [ ] **Step 3: 实现（重写 retriever.py）**

```python
"""检索器 — 纯 LLM 路由模式：选文件 → 全文加载（带章节标记）。"""

import logging
from pathlib import Path

from rag.file_router import FileRouter
from rag.file_loader import load_structured
from config.settings import settings

logger = logging.getLogger(__name__)

KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"


class LlmFileRetriever:
    """LLM 路由 + 全文加载。

    route() 返回顺序即相关度顺序，docs 保持该顺序（相关文件靠前）。
    """

    def __init__(self):
        self.router = FileRouter()

    def retrieve(self, query: str) -> list[dict]:
        """返回相关文件内容，保持路由相关度顺序。"""
        matched = self.router.route(query)
        if not matched:
            return []

        docs = []
        for item in matched:
            fp = item["path"]
            full_path = fp if Path(fp).is_absolute() else str(KNOWLEDGE_ROOT / fp)
            text, sections = load_structured(full_path, settings.ultra_long_threshold)
            if not text:
                logger.warning("文件读取失败: %s", fp)
                continue
            docs.append({
                "text": text,
                "metadata": {
                    "source": fp,
                    "reason": item.get("reason", ""),
                    "sections": sections,
                },
            })
        return docs

    def read_section(self, source: str, section_title: str) -> str | None:
        """[READ:] 定点读取章节（超长文件分级用）。"""
        full_path = source if Path(source).is_absolute() else str(KNOWLEDGE_ROOT / source)
        text = load_file_content_plain(full_path)
        if not text:
            return None
        from rag.file_loader import get_section_content
        return get_section_content(text, section_title)


def load_file_content_plain(filepath: str) -> str | None:
    """读取原始全文（不做结构化）。"""
    from data.loader import load_file_content
    return load_file_content(filepath)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_retriever.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: 提交**

```bash
git add rag/retriever.py tests/test_retriever.py
git commit -m "feat: 检索器全文加载 + 相关度排序 + 章节定点读取"
```

---

### Task 6: 引用约束 + 回答事实自检

**Files:**
- Modify: `config/prompts/qa_prompt.py`、`rag/llm.py`
- Test: `tests/test_llm_verify.py`

**Interfaces:**
- Consumes: `LLMInvoker.ask_messages()`（现成）
- Produces:
  - `LLMInvoker.verify_answer(question: str, context: str, answer: str) -> tuple[str, str | None]` — 返回 `(status, corrected)`，status ∈ {"PASS", "FIX", "FAIL"}，corrected 为修正版回答（FIX 时有值）
  - `qa_prompt.py` 新增 `VERIFY_PROMPT` 与 `CITATION_RULES`（引用约束文本，由 `_SYSTEM_HEAD` 规则区引用或拼接）

- [ ] **Step 1: 写失败的测试**

`tests/test_llm_verify.py`:
```python
from unittest.mock import Mock, patch

from rag.llm import LLMInvoker


class FakeResp:
    def __init__(self, content):
        self.choices = [Mock(message=Mock(content=content))]


def _invoker_with(content):
    inv = LLMInvoker.__new__(LLMInvoker)  # 跳过 OpenAI() 真实构造
    client = Mock()
    client.chat.completions.create.return_value = FakeResp(content)
    inv.client = client
    inv.model = "test-model"
    return inv


def test_verify_pass():
    inv = _invoker_with("PASS")
    status, corrected = inv.verify_answer("保研条件", "文件内容", "回答")
    assert status == "PASS"
    assert corrected is None


def test_verify_fix_returns_corrected():
    inv = _invoker_with("FIX\n修正版回答内容")
    status, corrected = inv.verify_answer("保研条件", "文件内容", "回答")
    assert status == "FIX"
    assert "修正版" in corrected


def test_verify_fail():
    inv = _invoker_with("FAIL")
    status, corrected = inv.verify_answer("保研条件", "文件内容", "回答")
    assert status == "FAIL"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_llm_verify.py -v`
Expected: FAIL — AttributeError

- [ ] **Step 3: 实现**

`config/prompts/qa_prompt.py` 追加：
```python
# 引用约束（供 _SYSTEM_HEAD 参考信息规则强化）
CITATION_RULES = """# 引用纪律（强制）
- 回答中每个具体数字、条件、比例、期限（如名额、分数线、百分比、工作日）必须能在【参考信息】中找到原文依据
- 找不到依据就直说"文件里没写具体数字/这个我不确定"，严禁编造
- 涉及政策细则时，末尾可加一行来源提示，如：（保研实施细则）"""

# 回答事实自检
VERIFY_PROMPT = """你是事实核查员。核对以下回答中的所有具体数字、条件、比例、期限是否都能在【参考信息】中找到原文依据。

规则：
- 全部可溯源 → 只输出 PASS
- 有编造或无法溯源 → 输出 FIX 加换行加修正版回答。修正版必须：只改正事实错误，完整保留原回答的语气、口吻、颜文字和结构
- 参考信息无法核对（为空或缺失）→ 只输出 FAIL

【参考信息】
{context}

【用户问题】
{question}

【待核查回答】
{answer}
"""
```

`rag/llm.py` 增加方法（在 `LLMInvoker` 类内，`ask_messages` 之后）：
```python
    def verify_answer(self, question: str, context: str, answer: str) -> tuple[str, str | None]:
        """回答事实自检。返回 (status, corrected)。

        status: "PASS" 全部可溯源 | "FIX" 已修正（corrected 为修正版）
                | "FAIL" 无法核对
        """
        from config.prompts.qa_prompt import VERIFY_PROMPT

        prompt = VERIFY_PROMPT.format(context=context, question=question, answer=answer)
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=1024,
            )
            result = (resp.choices[0].message.content or "").strip()
        except Exception:
            return "FAIL", None

        if result.startswith("PASS"):
            return "PASS", None
        if result.startswith("FIX"):
            corrected = result[3:].strip()
            return "FIX", corrected or None
        return "FAIL", None
```

`rag/llm.py` 的 `_SYSTEM_HEAD` 中参考信息规则区（L47-54）保持不变，但把引用约束拼进 `_SYSTEM_PROMPT`（L129 处）：
```python
from config.prompts.qa_prompt import CITATION_RULES  # 文件顶部加

# 合并为完整 system prompt
_SYSTEM_PROMPT = _SYSTEM_HEAD + PROMPT_REFERENCE + "\n\n" + CITATION_RULES + "\n\n" + _SYSTEM_TAIL
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_llm_verify.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: 提交**

```bash
git add config/prompts/qa_prompt.py rag/llm.py tests/test_llm_verify.py
git commit -m "feat: 引用约束 + 回答事实自检"
```

---

## 阶段 2：对话连贯性

### Task 7: SQLite 存储层

**Files:**
- Create: `data/storage.py`
- Test: `tests/test_storage.py`

**Interfaces:**
- Consumes: 无
- Produces:
  - `class Storage`:
    - `Storage(db_path: str)` — 建表 sessions / user_memory
    - `load_sessions() -> dict[str, dict]` — `{user_key: {"summary", "history", "context_docs", "updated_at"}}`
    - `save_session(user_key, data: dict)`
    - `load_user_memory() -> dict[str, dict]`
    - `save_user_memory(user_key, info: dict)`
    - `migrate_from_json(json_path: str | None) -> bool` — 从旧 user_memory.json 迁移（成功返回 True）
  - `sessions` 表：`user_key TEXT PRIMARY KEY, summary TEXT, history TEXT, context_docs TEXT, updated_at REAL`
  - `user_memory` 表：`user_key TEXT PRIMARY KEY, info TEXT`

- [ ] **Step 1: 写失败的测试**

`tests/test_storage.py`:
```python
import json
import time

from data.storage import Storage


def test_session_roundtrip(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    data = {
        "summary": "聊过保研",
        "history": [{"role": "user", "content": "hi", "sender": None, "ts": time.time()}],
        "context_docs": [{"text": "x", "metadata": {"source": "a.txt"}}],
        "updated_at": time.time(),
    }
    db.save_session("k1", data)
    loaded = db.load_sessions()
    assert loaded["k1"]["summary"] == "聊过保研"
    assert loaded["k1"]["history"][0]["content"] == "hi"
    assert loaded["k1"]["context_docs"][0]["metadata"]["source"] == "a.txt"


def test_user_memory_roundtrip(tmp_path):
    db = Storage(str(tmp_path / "t.db"))
    db.save_user_memory("k1", {"name": "张三", "major": "计算机"})
    loaded = db.load_user_memory()
    assert loaded["k1"]["name"] == "张三"
    # 更新合并
    db.save_user_memory("k1", {"grade": "大二"})
    loaded = db.load_user_memory()
    assert loaded["k1"]["name"] == "张三"
    assert loaded["k1"]["grade"] == "大二"


def test_migrate_from_json(tmp_path):
    src = tmp_path / "user_memory.json"
    src.write_text(json.dumps({"k1": {"name": "李四"}}), encoding="utf-8")
    db = Storage(str(tmp_path / "t.db"))
    assert db.migrate_from_json(str(src)) is True
    assert db.load_user_memory()["k1"]["name"] == "李四"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_storage.py -v`
Expected: FAIL — ModuleNotFoundError

- [ ] **Step 3: 实现**

`data/storage.py`:
```python
"""SQLite 存储层 — 会话与用户记忆持久化（标准库 sqlite3，零依赖）。

质量优先 + 可扩展：会话/记忆跨重启保留，为多进程部署打底。
旧 user_memory.json 首次启动自动迁移。
"""

import json
import logging
import sqlite3
import time
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DB = Path(__file__).parent.parent / "session_data" / "wust.db"


class Storage:
    def __init__(self, db_path: str = str(DEFAULT_DB)):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                user_key TEXT PRIMARY KEY,
                summary TEXT,
                history TEXT,
                context_docs TEXT,
                updated_at REAL
            );
            CREATE TABLE IF NOT EXISTS user_memory (
                user_key TEXT PRIMARY KEY,
                info TEXT
            );
            """
        )
        self._conn.commit()

    def close(self):
        self._conn.close()

    # ── sessions ──

    def load_sessions(self) -> dict[str, dict]:
        out = {}
        for row in self._conn.execute("SELECT * FROM sessions"):
            out[row["user_key"]] = {
                "summary": row["summary"],
                "history": json.loads(row["history"]) if row["history"] else [],
                "context_docs": json.loads(row["context_docs"]) if row["context_docs"] else [],
                "updated_at": row["updated_at"],
            }
        return out

    def save_session(self, user_key: str, data: dict):
        self._conn.execute(
            "INSERT OR REPLACE INTO sessions (user_key, summary, history, context_docs, updated_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                user_key,
                data.get("summary"),
                json.dumps(data.get("history", []), ensure_ascii=False),
                json.dumps(data.get("context_docs", []), ensure_ascii=False),
                data.get("updated_at", time.time()),
            ),
        )
        self._conn.commit()

    # ── user_memory ──

    def load_user_memory(self) -> dict[str, dict]:
        out = {}
        for row in self._conn.execute("SELECT * FROM user_memory"):
            out[row["user_key"]] = json.loads(row["info"]) if row["info"] else {}
        return out

    def save_user_memory(self, user_key: str, info: dict):
        self._conn.execute(
            "INSERT OR REPLACE INTO user_memory (user_key, info) VALUES (?, ?)",
            (user_key, json.dumps(info, ensure_ascii=False)),
        )
        self._conn.commit()

    # ── 迁移 ──

    def migrate_from_json(self, json_path: str | None) -> bool:
        """从旧 user_memory.json 迁移；成功返回 True。"""
        if not json_path or not Path(json_path).exists():
            return False
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return False
            for k, v in data.items():
                if isinstance(v, dict) and v:
                    self.save_user_memory(k, v)
            logger.info("已从 %s 迁移 %d 个用户记忆", json_path, len(data))
            return True
        except Exception as e:
            logger.warning("用户记忆迁移失败: %s", e)
            return False
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_storage.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: 提交**

```bash
git add data/storage.py tests/test_storage.py
git commit -m "feat: SQLite 存储层（会话 + 用户记忆 + 迁移）"
```

---

### Task 8: session 重构 — 净化历史 + 滚动摘要 + 动态组装

**Files:**
- Rewrite: `bot/session.py`
- Test: `tests/test_session.py`

**Interfaces:**
- Consumes: `Storage`（Task 7）；`LLMInvoker`（压缩摘要用）
- Produces:
  - `class Session`: `history: list[dict]`（{role, content, sender, ts}）、`summary: str | None`、`context_docs: list[dict]`、`source_files: list[str]`、`updated_at`
  - `class SessionManager`:
    - `get_or_create(user_key) -> Session`
    - `set_context(user_key, docs)`
    - `append_history(user_key, role, content, sender=None)`
    - `set_summary(user_key, summary)`
    - `build_messages(user_key, new_content, docs, user_info_prompt, max_chars) -> list[dict]` — system + 用户画像 + 滚动摘要 + 净化历史（预算内保留原文，超出部分已由 summary 承载）+ 当前回合（参考信息 + 问题）
    - `save_all()` — 全量落 SQLite；`load_all()` — 启动加载
    - `cleanup()` — 7 天 TTL

- [ ] **Step 1: 写失败的测试**

`tests/test_session.py`:
```python
import time
from unittest.mock import patch

import pytest

from bot.session import SessionManager


@pytest.fixture(autouse=True)
def _no_real_storage():
    """SessionManager() 默认 Storage() 会创建真实 DB，测试中全部 mock。"""
    with patch("bot.session.Storage"):
        yield


def _mk_session(mgr, key, n_rounds=3):
    s = mgr.get_or_create(key)
    for i in range(n_rounds):
        s.history.append({"role": "user", "content": f"问题{i}", "sender": None, "ts": time.time()})
        s.history.append({"role": "assistant", "content": f"回答{i}", "sender": None, "ts": time.time()})
    return s


def test_append_and_build_messages():
    mgr = SessionManager()
    _mk_session(mgr, "k", 3)
    docs = [{"text": "参考内容", "metadata": {"source": "a.txt", "sections": []}}]
    msgs = mgr.build_messages("k", "新问题", docs, "", max_chars=100000)
    assert msgs[0]["role"] == "system"
    assert msgs[-1]["role"] == "user"
    assert "参考内容" in msgs[-1]["content"]
    assert "新问题" in msgs[-1]["content"]
    assert "问题0" in msgs[-1]["content"]  # 历史不带入当前回合 content


def test_build_messages_with_history():
    mgr = SessionManager()
    _mk_session(mgr, "k", 1)
    msgs = mgr.build_messages("k", "新问题", [], "", max_chars=100000)
    contents = [m["content"] for m in msgs]
    assert any("问题0" in c for c in contents)   # 历史在中间
    assert any("回答0" in c for c in contents)


def test_build_messages_budget_trims_history():
    mgr = SessionManager()
    _mk_session(mgr, "k", 20)  # 20 轮（每轮约 120 字符 → 历史约 2400 字符）
    msgs = mgr.build_messages("k", "q", [], "", max_chars=500)
    # 预算只约束历史部分（system 和当前回合除外）
    kept = msgs[1:-1]
    total = sum(len(m["content"]) for m in kept)
    assert total <= 500 + 200


def test_set_summary_appears_before_history():
    mgr = SessionManager()
    _mk_session(mgr, "k", 1)
    mgr.set_summary("k", "早期对话摘要")
    msgs = mgr.build_messages("k", "q", [], "", max_chars=100000)
    contents = [m["content"] for m in msgs]
    assert contents[1] == "早期对话摘要"  # 紧随 system(0) 之后、历史之前
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_session.py -v`
Expected: FAIL — 新接口不存在

- [ ] **Step 3: 实现（重写 bot/session.py）**

```python
"""对话会话管理 — 净化历史 + 滚动摘要 + 动态消息组装 + SQLite 持久化。

历史只存"问题+回答"（不含参考信息块），参考信息仅注入当前回合；
超预算的最旧部分由滚动摘要承载。
"""

import logging
import time

from data.storage import Storage

logger = logging.getLogger(__name__)

SESSION_TTL = 7 * 24 * 3600  # 7 天
SUMMARY_PROMPT = """将以下对话压缩成 200 字以内的要点摘要（人物、话题、已答/未答的问题、关键决定）。
只输出摘要本身："""


class Session:
    """单个用户的对话会话。"""

    __slots__ = ("history", "summary", "context_docs", "source_files", "updated_at")

    def __init__(self):
        self.history: list[dict] = []       # 净化版 [{role, content, sender, ts}]
        self.summary: str | None = None     # 早期对话滚动摘要
        self.context_docs: list[dict] = []  # 当前话题参考
        self.source_files: list[str] = []   # 可推送源文件
        self.updated_at: float = time.time()


class SessionManager:
    """会话管理器（内存缓存 + SQLite 持久化）。"""

    def __init__(self, storage: Storage | None = None):
        self._sessions: dict[str, Session] = {}
        self._storage = storage or Storage()

    # ── 加载/保存 ──

    def load_all(self):
        for key, data in self._storage.load_sessions().items():
            s = Session()
            s.history = data["history"]
            s.summary = data["summary"]
            s.context_docs = data["context_docs"]
            s.source_files = list({d.get("metadata", {}).get("source", "") for d in s.context_docs if d.get("metadata")})
            s.updated_at = data["updated_at"]
            self._sessions[key] = s
        logger.info("已加载 %d 个会话", len(self._sessions))

    def save_all(self):
        for key, s in self._sessions.items():
            self._storage.save_session(key, {
                "summary": s.summary,
                "history": s.history,
                "context_docs": s.context_docs,
                "updated_at": s.updated_at,
            })

    # ── 基本操作 ──

    def get_or_create(self, user_key: str) -> Session:
        now = time.time()
        session = self._sessions.get(user_key)
        if session and now - session.updated_at > SESSION_TTL:
            logger.info("会话过期，重置 %s", user_key[:8])
            del self._sessions[user_key]
            session = None
        if not session:
            session = Session()
            self._sessions[user_key] = session
        session.updated_at = now
        return session

    def set_context(self, user_key: str, docs: list[dict]):
        session = self.get_or_create(user_key)
        session.context_docs = docs
        files = set()
        for doc in docs:
            src = doc.get("metadata", {}).get("source", "")
            if src:
                files.add(src)
        session.source_files = list(files)

    def append_history(self, user_key: str, role: str, content: str, sender: str | None = None):
        session = self.get_or_create(user_key)
        session.history.append({
            "role": role,
            "content": content,
            "sender": sender,
            "ts": time.time(),
        })

    def set_summary(self, user_key: str, summary: str):
        self.get_or_create(user_key).summary = summary

    # ── 消息组装 ──

    def build_messages(
        self,
        user_key: str,
        new_content: str,
        docs: list[dict],
        user_info_prompt: str,
        max_chars: int,
    ) -> list[dict]:
        """动态组装 messages：system + 画像 + 摘要 + 历史 + 当前回合。"""
        from rag.llm import _SYSTEM_PROMPT

        session = self.get_or_create(user_key)
        system = _SYSTEM_PROMPT + ("\n\n" + user_info_prompt if user_info_prompt else "")
        messages: list[dict] = [{"role": "system", "content": system}]

        if session.summary:
            messages.append({"role": "system", "content": f"# 早期对话摘要\n{session.summary}"})

        # 净化历史：预算内从最近往回取
        budget = max_chars
        kept = []
        for m in reversed(session.history):
            sender_prefix = f"[{m['sender']}] " if m.get("sender") else ""
            text = f"{sender_prefix}{m['content']}"
            if len(text) > budget and kept:
                break
            kept.append({"role": m["role"], "content": text})
            budget -= len(text)
        messages.extend(reversed(kept))

        # 当前回合：参考信息 + 问题
        if docs:
            parts = []
            for i, doc in enumerate(docs, 1):
                source = doc["metadata"].get("source", "未知")
                text = doc["text"]
                parts.append(f"【来源 {i}】{source}\n{text}")
            new_user_msg = (
                f"【参考信息】\n"
                f"以下是我从相关源文件翻出来的内容，只能用它来回答，不能靠自己知道的信息补充：\n\n"
                + "\n\n---\n\n".join(parts) +
                f"\n\n【问题】\n{new_content}"
            )
        else:
            new_user_msg = new_content

        messages.append({"role": "user", "content": new_user_msg})
        return messages

    # ── 清理 ──

    def cleanup(self):
        now = time.time()
        expired = [k for k, s in self._sessions.items() if now - s.updated_at > SESSION_TTL]
        for k in expired:
            del self._sessions[k]
        if expired:
            logger.info("清理了 %d 个过期会话", len(expired))
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_session.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: 提交**

```bash
git add bot/session.py tests/test_session.py
git commit -m "refactor: 会话重构（净化历史 + 滚动摘要 + 动态组装 + SQLite）"
```

---

### Task 9: user_memory 换 SQLite 底座

**Files:**
- Rewrite: `bot/user_memory.py`
- Test: `tests/test_user_memory.py`

**Interfaces:**
- Consumes: `Storage`（Task 7）
- Produces: `UserMemory`（接口与旧版完全一致）— `get` / `update` / `add_topic` / `extract_from_message` / `to_prompt`，底层存 SQLite

- [ ] **Step 1: 写失败的测试**

`tests/test_user_memory.py`:
```python
import json
import tempfile
from pathlib import Path

from data.storage import Storage
from bot.user_memory import UserMemory


def _memory(tmp_path):
    db = Storage(str(tmp_path / "m.db"))
    return UserMemory(storage=db)


def test_extract_name_major_grade(tmp_path):
    m = _memory(tmp_path)
    info = m.extract_from_message("k1", "我叫张三，是计算机专业的大二学生")
    assert info["name"] == "张三"
    assert info["major"] == "计算机"
    assert info["grade"] == "大二"


def test_update_and_persist(tmp_path):
    db = Storage(str(tmp_path / "m.db"))
    m1 = UserMemory(storage=db)
    m1.update("k1", {"name": "张三"})
    m2 = UserMemory(storage=db)  # 新实例重新加载
    assert m2.get("k1")["name"] == "张三"


def test_to_prompt_contains_info(tmp_path):
    m = _memory(tmp_path)
    m.update("k1", {"name": "张三", "major": "计算机"})
    prompt = m.to_prompt("k1")
    assert "张三" in prompt
    assert "计算机" in prompt
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_user_memory.py -v`
Expected: FAIL — 接口不匹配（旧版 UserMemory 无 storage 参数）

- [ ] **Step 3: 实现（重写 bot/user_memory.py）**

```python
"""用户记忆 — SQLite 持久化（接口与旧版一致）。

自动从对话中提取名字、专业、年级，注入 System Prompt 实现个性化。
"""

import json
import logging
import re

from data.storage import Storage

logger = logging.getLogger(__name__)


class UserMemory:
    """用户记忆管理器（SQLite 底座，接口兼容旧版）。"""

    def __init__(self, storage: Storage | None = None):
        self._storage = storage or Storage()
        self._data: dict[str, dict] = self._storage.load_user_memory()

    def get(self, user_key: str) -> dict:
        return self._data.get(user_key, {})

    def update(self, user_key: str, info: dict):
        current = dict(self._data.get(user_key, {}))
        current.update(info)
        self._data[user_key] = current
        self._storage.save_user_memory(user_key, current)
        logger.info("用户 %s 信息已更新: %s", user_key[:8], info)

    def add_topic(self, user_key: str, topic: str):
        info = self.get(user_key)
        topics = info.get("topics", [])
        if topic not in topics:
            topics.append(topic)
            if len(topics) > 10:
                topics = topics[-10:]
        self.update(user_key, {"topics": topics})

    def extract_from_message(self, user_key: str, content: str) -> dict:
        """从用户消息中提取个人信息（规则匹配，覆盖常见表达）。"""
        info = {}

        name_patterns = [
            r"(?:我叫|喊我|名字是|姓名|姓)\s*(.{1,6})(?:[，。！？\s!?]|$)",
            r"^我是(.{1,6})(?:[，。！？\s!?]|$)",
            r"(?:叫我|喊我)\s*(.{1,6})(?:吧|就行|好了|哈|～|$|，)",
        ]
        for p in name_patterns:
            m = re.search(p, content)
            if m:
                name = m.group(1).strip()
                if len(name) <= 6 and not any(kw in name for kw in ("专业", "年级", "学校", "计算机", "软件", "不是")):
                    info["name"] = name
                    break

        major_patterns = [
            r"(?:我是|学|读的?)(计算机|软件|智能|网络|人工|信息|电子|通信)(?:专业|工程|科学|技术|学院|系)?",
            r"(计算机|软件|智能|网络|人工|信息|电子|通信)(?:科学与技术|工程|科学|技术|专业)",
        ]
        for p in major_patterns:
            m = re.search(p, content)
            if m:
                info["major"] = m.group(1)

        grade_patterns = [
            r"(20\d{2})级",
            r"大([一二三四])",
        ]
        grade_map = {"一": "1", "二": "2", "三": "3", "四": "4"}
        for p in grade_patterns:
            m = re.search(p, content)
            if m:
                if p == grade_patterns[0]:
                    info["grade"] = m.group(1) + "级"
                else:
                    info["grade"] = "大" + m.group(1)
                break

        return info

    def to_prompt(self, user_key: str) -> str:
        """生成注入 System Prompt 的用户信息文本。"""
        info = self.get(user_key)
        if not info:
            return ""

        parts = []
        if info.get("name"):
            parts.append(f"- 名字：{info['name']}")
        if info.get("major"):
            parts.append(f"- 专业：{info['major']}")
        if info.get("grade"):
            parts.append(f"- 年级：{info['grade']}")

        topics = info.get("topics", [])
        if topics:
            parts.append(f"- 之前聊过：{'、'.join(topics[-3:])}")

        if parts:
            return "# 你正在跟这位同学聊天\n" + "\n".join(parts) + "\n"
        return ""
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_user_memory.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: 提交**

```bash
git add bot/user_memory.py tests/test_user_memory.py
git commit -m "refactor: 用户记忆换 SQLite 底座（接口不变）"
```

---

### Task 10: handlers 重构 — 组装 / 净化 / [READ:] / 自检 / 话题压缩

**Files:**
- Rewrite: `bot/handlers.py`
- Test: `tests/test_handlers.py`（mock LLM 集成测试）

**Interfaces:**
- Consumes: `SessionManager.build_messages`（Task 8）、`UserMemory`（Task 9）、`LlmFileRetriever.read_section`（Task 5）、`LLMInvoker.verify_answer`（Task 6）
- Produces:
  - `MessageHandler`（构造不变：retriever / llm / sessions / memory）
  - `_process(user_key, content, reply_func, sender=None)` — 流程：话题检测 → 路由/延续 → 组装 → 回答 → [READ:] 循环（最多 1 轮）→ 自检 → 净化入库 → 发图/发文件
  - 群聊 sender 传入 `[昵称]`，净化入库时带 sender
  - 话题切换时压缩旧话题为摘要

- [ ] **Step 1: 写失败的测试**

`tests/test_handlers.py`:
```python
from unittest.mock import AsyncMock, Mock, patch

import pytest

from bot.handlers import MessageHandler
from bot.session import SessionManager
from data.storage import Storage


class FakeLLM:
    """mock 主 LLM：按输入内容返回固定回答。"""

    def __init__(self, answers):
        self._answers = list(answers)
        self.calls = []

    def ask(self, prompt):
        self.calls.append(prompt)
        return "B"  # 话题检测默认：新话题

    def ask_messages(self, messages):
        self.calls.append(messages)
        return self._answers.pop(0) if self._answers else "回答"

    def verify_answer(self, question, context, answer):
        return ("PASS", None)


async def test_process_new_topic_flows(tmp_path):
    with patch("bot.handlers.LlmFileRetriever") as RR, \
         patch("bot.handlers.LLMInvoker") as LLM, \
         patch("bot.session.Storage") as _:  # 防止构造污染真实 DB
        RR.return_value = Mock()
        RR.return_value.retrieve = Mock(return_value=[
            {"text": "保研条件：成绩前30%", "metadata": {"source": "细则.txt", "sections": []}},
        ])
        LLM.return_value = FakeLLM(answers=["好的，成绩前30%就行 (｡•̀ᴗ-)✧"])

        h = MessageHandler()
        h.sessions = SessionManager(storage=Storage(str(tmp_path / "s.db")))
        h.memory = Mock()
        h.memory.to_prompt = Mock(return_value="")
        h.memory.extract_from_message = Mock(return_value={})
        h.memory.add_topic = Mock()

        replies = []
        async def reply(content="", file_path="", image_url=""):
            replies.append(content)

        await h._process("k1", "保研条件是什么", reply)
        assert "30%" in replies[0]
        # 净化入库：历史只存问题+回答，不含参考信息
        hist = h.sessions.get_or_create("k1").history
        assert hist[0]["content"] == "保研条件是什么"
        assert "参考信息" not in hist[0]["content"]


async def test_process_followup_keeps_context(tmp_path):
    with patch("bot.handlers.LlmFileRetriever") as RR, \
         patch("bot.handlers.LLMInvoker") as LLM, \
         patch("bot.session.Storage") as _:
        RR.return_value = Mock()
        RR.return_value.retrieve = Mock(return_value=[
            {"text": "保研条件：成绩前30%", "metadata": {"source": "细则.txt", "sections": []}},
        ])
        LLM.return_value = FakeLLM(answers=["新话题回答", "延续话题回答"])

        h = MessageHandler()
        h.sessions = SessionManager(storage=Storage(str(tmp_path / "s.db")))
        h.memory = Mock()
        h.memory.to_prompt = Mock(return_value="")
        h.memory.extract_from_message = Mock(return_value={})
        h.memory.add_topic = Mock()

        replies = []
        async def reply(content="", file_path="", image_url=""):
            replies.append(content)

        await h._process("k1", "保研条件是什么", reply)

        # 伪造话题检测为延续（A），并预置历史
        h.sessions.append_history("k1", "user", "保研条件是什么")
        h.sessions.append_history("k1", "assistant", "新话题回答")
        with patch.object(h, "_detect_topic_shift", return_value=False):
            await h._process("k1", "那需要面试吗", reply)

        # 延续话题复用 context_docs，不重新路由
        assert RR.return_value.retrieve.call_count == 1
        assert "延续话题回答" in replies[1]
```

注意：`handle_private` / `handle_guild` 入口不在此测试覆盖（adapter 集成由真实运行验证）；本测试聚焦 `_process` 主链路（新话题 → 检索 → 回答 → 自检 PASS → 净化入库 → 回复）与延续话题复用上下文。

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_handlers.py -v`
Expected: FAIL — 旧 _process 无 sender 参数 / 行为不符

- [ ] **Step 3: 实现（重写 bot/handlers.py）**

关键逻辑（完整文件）：

```python
"""QQ 消息处理 — 话题检测 → 路由/延续 → 动态组装 → 回答 → 自检 → 净化入库。"""

import logging
import re
from pathlib import Path

from rag.retriever import LlmFileRetriever
from rag.llm import LLMInvoker
from bot.session import SessionManager, SUMMARY_PROMPT
from bot.user_memory import UserMemory
from config.settings import settings

logger = logging.getLogger(__name__)

# 安全限制：只允许发送 knowledge/ 目录下的文件
KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg", ".gif"}


def _safe_resolve_path(src_path: str) -> Path | None:
    """安全解析文件路径，防止路径穿越。"""
    p = Path(src_path)
    if not p.is_absolute():
        p = KNOWLEDGE_ROOT / p
    p = p.resolve()
    knowledge_root = KNOWLEDGE_ROOT.resolve()
    try:
        p.relative_to(knowledge_root)
    except ValueError:
        logger.warning("路径穿越拦截: %s", p)
        return None
    if p.suffix.lower() not in ALLOWED_EXTENSIONS:
        logger.warning("不允许的文件类型: %s", p.suffix)
        return None
    if not p.exists():
        logger.warning("文件不存在: %s", p)
        return None
    return p


class MessageHandler:
    """消息处理器：多轮对话 + 文件参考 + 事实自检。"""

    MAX_SEGMENT_LEN = 150
    HISTORY_EXTRA_ROUNDS = 2  # 话题切换时保留的最近原文轮数

    def __init__(self):
        self.retriever = LlmFileRetriever()
        self.llm = LLMInvoker()
        self.sessions = SessionManager()
        self.memory = UserMemory()

    # ── 话题检测（独立调用，质量优先） ──

    def _detect_topic_shift(self, content: str, session) -> bool:
        if not session.history:
            return True
        recent = []
        for m in session.history[-4:]:
            role = "学弟" if m["role"] == "user" else "学长"
            text = f"[{m['sender']}] {m['content'][:80]}" if m.get("sender") else m["content"][:80]
            recent.append(f"{role}: {text}")
        history = "\n".join(recent)

        prompt = (
            f"【最近对话】\n{history}\n\n"
            f"【最新消息】\n{content}\n\n"
            f"判断这条最新消息是：\n"
            f"A. 同一话题的延续，或闲聊、感谢、告别\n"
            f"B. 全新的问题，需要重新查资料\n"
            f"请直接回答 A 或 B。"
        )
        try:
            resp = self.llm.ask(prompt)
            match = re.search(r"[AB]", resp)
            is_new = match and match.group() == "B"
            logger.info("话题检测: new=%s resp=%s", is_new, (resp or "")[:40])
            return is_new
        except Exception as e:
            logger.warning("话题检测调用失败，默认重新路由: %s", e)
            return True

    # ── 话题压缩 ──

    def _compress_old_topic(self, user_key: str):
        """把旧话题历史压缩为滚动摘要，保留最近 2 轮原文。"""
        session = self.sessions.get_or_create(user_key)
        if not session.history:
            return
        old = session.history[:-self.HISTORY_EXTRA_ROUNDS * 2]
        if not old:
            return
        history_text = "\n".join(
            f"{'学弟' if m['role'] == 'user' else '学长'}: {m['content'][:100]}"
            for m in old
        )
        try:
            summary = self.llm.ask(SUMMARY_PROMPT + "\n" + history_text).strip()
            if summary:
                prev = session.summary
                session.summary = (prev + "\n" + summary) if prev else summary
                session.history = session.history[-self.HISTORY_EXTRA_ROUNDS * 2:]
                logger.info("话题切换：旧话题已压缩为摘要")
        except Exception as e:
            logger.warning("话题压缩失败: %s", e)

    # ── 核心处理 ──

    async def _process(self, user_key: str, content: str, reply_func, sender: str | None = None):
        session = self.sessions.get_or_create(user_key)
        user_info_prompt = self.memory.to_prompt(user_key)

        # 1. 话题检测
        is_new_topic = self._detect_topic_shift(content, session)
        if is_new_topic:
            self._compress_old_topic(user_key)

        # 2. 路由 / 延续
        if is_new_topic:
            docs = self.retriever.retrieve(content)
            self.sessions.set_context(user_key, docs)
            logger.info("新话题路由完成，docs=%d", len(docs))
        else:
            docs = session.context_docs
            logger.info("延续话题，复用上下文 docs=%d", len(docs))

        # 3. 动态组装 + 回答
        messages = self.sessions.build_messages(
            user_key, content, docs, user_info_prompt,
            max_chars=settings.max_context_chars,
        )
        try:
            answer = self.llm.ask_messages(messages)
        except Exception as e:
            logger.error("LLM 调用失败: %s", e)
            answer = '抱歉，我这边出了点问题，稍后再试试 😅'

        # 4. [READ:] 超长文件分级（最多补 1 轮）
        read_marker = re.search(r"\[READ:\s*(.+?)#(.+?)\]", answer)
        if read_marker:
            src, sec = read_marker.group(1).strip(), read_marker.group(2).strip()
            sec_content = self.retriever.read_section(src, sec)
            if sec_content:
                answer = re.sub(r"\s*\[READ:[^\]]*\]", "", answer)
                messages.append({"role": "user", "content": f"【章节内容】{src} / {sec}\n{sec_content}\n\n请基于以上章节内容重新回答。"})
                try:
                    answer = self.llm.ask_messages(messages)
                except Exception as e:
                    logger.error("[READ:] 补答失败: %s", e)

        # 5. 图片/文件标记提取
        image_marker = re.search(r"\[IMAGE:\s*(.+?)\]", answer)
        if image_marker:
            query = image_marker.group(1).strip()
            answer = re.sub(r"\s*\[IMAGE:\s*.+?\]", "", answer)
        file_marker = bool(re.search(r"\[FILE\]", answer))
        if file_marker:
            answer = re.sub(r"\s*\[FILE\]", "", answer)

        # 6. 事实自检（有参考信息才做）
        if docs:
            context_str = "\n\n".join(
                f"【来源 {i}】{d['metadata'].get('source', '')}\n{d['text'][:4000]}"
                for i, d in enumerate(docs, 1)
            )
            try:
                status, corrected = self.llm.verify_answer(content, context_str, answer)
                if status == "FIX" and corrected:
                    logger.info("自检修正（verification: fixed）")
                    answer = corrected
                else:
                    logger.info("自检结果: %s", status)
            except Exception as e:
                logger.warning("自检调用失败: %s", e)

        # 7. 用户信息提取 + 话题记录
        extracted = self.memory.extract_from_message(user_key, content)
        if extracted:
            self.memory.update(user_key, extracted)
        self.memory.add_topic(user_key, content[:30])

        # 8. 净化入库
        self.sessions.append_history(user_key, "user", content, sender=sender)
        self.sessions.append_history(user_key, "assistant", answer, sender=None)
        self.sessions.save_all()

        # 9. 发送
        await self._send_split(answer, reply_func)
        if image_marker:
            from bot.image_search import search_images
            urls = search_images(query, max_results=1)
            if urls:
                await reply_func(content="", image_url=urls[0])
            else:
                await reply_func(content='没搜到，要不你自己搜搜看 😂')

        if file_marker:
            await self._send_file_reply(user_key, content, reply_func)

        return answer

    async def _send_file_reply(self, user_key: str, content: str, reply_func):
        session = self.sessions.get_or_create(user_key)
        if not session.source_files:
            route_query = content
            for m in reversed(session.history):
                if m["role"] == "user":
                    route_query = m["content"]
                    break
            docs = self.retriever.retrieve(route_query)
            if docs:
                self.sessions.set_context(user_key, docs)
        if session.source_files:
            src_path = session.source_files[0]
            safe_path = _safe_resolve_path(src_path)
            if safe_path:
                fname = Path(src_path).name
                await reply_func(content=f"喏，这个是 {fname} 📄", file_path=str(safe_path))
            else:
                await reply_func(content='这文件发不了，好像有问题 😅')
        else:
            await reply_func(content='翻了一下没找到对应的源文件 😅')

    async def _send_split(self, text: str, reply_func):
        for seg in self._split_text(text):
            await reply_func(content=seg)

    @staticmethod
    def _split_text(text: str) -> list[str]:
        text = text.strip()
        if not text:
            return []
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
        segments = []
        for para in paragraphs:
            if len(para) <= MessageHandler.MAX_SEGMENT_LEN:
                segments.append(para)
            else:
                sentences = re.split(r"(?<=[。！？!?])", para)
                buf = ""
                for sent in sentences:
                    sent = sent.strip()
                    if not sent:
                        continue
                    if len(buf) + len(sent) <= MessageHandler.MAX_SEGMENT_LEN:
                        buf += sent
                    else:
                        if buf:
                            segments.append(buf)
                        buf = sent
                if buf:
                    segments.append(buf)
        return segments

    async def handle_private(self, content: str, user_openid: str, reply_func) -> str:
        logger.info("[私聊] %s 提问: %s", user_openid[:8], content[:50])
        return await self._process(user_openid, content, reply_func)

    async def handle_group(self, content: str, group_openid: str, reply_func, sender: str | None = None) -> str:
        logger.info("[群] %s 提问(%s): %s", group_openid[:8], sender or "?", content[:50])
        return await self._process(group_openid, content, reply_func, sender=sender)

    async def handle_guild(self, content: str, guild_id: str, channel_id: str, reply_func) -> str:
        user_key = f"{guild_id}:{channel_id}"
        logger.info("[频道] %s 提问: %s", user_key[:8], content[:50])
        return await self._process(user_key, content, reply_func)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_handlers.py -v`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add bot/handlers.py tests/test_handlers.py
git commit -m "refactor: 消息处理重构（动态组装 + 净化 + READ + 自检 + 话题压缩）"
```

---

### Task 11: adapter 群聊昵称标记 + 移除发送逻辑

**Files:**
- Modify: `bot/adapter.py`（移除 `_ReplyHelper` 的发送实现，保留薄封装委托 `QqSender` —— QqSender 在 Task 13 落地，本任务先改群消息回调传 sender）
- 注意：为保持每任务可独立测试，本任务**只做昵称标记**，发送逻辑抽取放 Task 13（避免本任务测试依赖未创建的模块）

**Interfaces:**
- Consumes: `MessageHandler.handle_group(content, group_openid, reply_func, sender)`（Task 10 新签名）
- Produces: 群消息回调取昵称（`data.author.member_name`，缺失回退 `data.author.member_openid[:6]`），传给 handler

- [ ] **Step 1: 写失败的测试**

`tests/test_adapter_sender.py`:
```python
from unittest.mock import AsyncMock, Mock

from bot.adapter import QQBotAdapter


def test_group_sender_name_resolution():
    adapter = QQBotAdapter(Mock())
    # 通过模块级函数提取昵称，验证回退逻辑
    from bot import adapter as mod

    class Author:
        member_name = "小明"
        member_openid = "op_abcdef123456"

    assert mod._sender_name(Author()) == "小明"

    class Author2:
        member_name = ""
        member_openid = "op_abcdef123456"

    assert mod._sender_name(Author2()) == "op_ab"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_adapter_sender.py -v`
Expected: FAIL — `_sender_name` 不存在

- [ ] **Step 3: 实现**

在 `bot/adapter.py` 顶部（`logger` 之后）加：
```python
def _sender_name(author) -> str:
    """从 QQ 群消息 author 提取昵称；缺失回退 member_openid 前 6 位。"""
    name = getattr(author, "member_name", "") or ""
    if name and name.strip():
        return name.strip()
    oid = getattr(author, "member_openid", "") or ""
    return oid[:6] or "同学"
```

`on_group_msg` 回调（L295-303）改为：
```python
            reply = _ReplyHelper(data, self._bot.api, {
                "type": "group",
                "group_openid": data.group_openid,
            })
            await self.handler.handle_group(
                content=content,
                group_openid=data.group_openid,
                reply_func=reply,
                sender=_sender_name(getattr(data, "author", None)),
            )
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_adapter_sender.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: 提交**

```bash
git add bot/adapter.py tests/test_adapter_sender.py
git commit -m "feat: 群聊消息带发送人昵称标记"
```

---

## 阶段 3：健壮性

### Task 12: LLM 封装 — 超时 / 重试 / 错误分类

**Files:**
- Modify: `rag/llm.py`
- Test: `tests/test_llm_retry.py`

**Interfaces:**
- Consumes: `settings.llm_timeout` / `settings.llm_max_retries`（Task 1）
- Produces:
  - `class LLMError(Exception)`、`LLMTimeoutError(LLMError)`、`LLMRateLimitError(LLMError)`、`LLMAPIError(LLMError)`
  - `LLMInvoker.ask_messages()` 带 timeout 与指数退避重试（1s/2s/4s），可重试错误（超时/429/5xx），超过次数抛 `LLMError`

- [ ] **Step 1: 写失败的测试**

`tests/test_llm_retry.py`:
```python
from unittest.mock import Mock, patch

import pytest

from rag.llm import LLMInvoker, LLMError, LLMRateLimitError, LLMTimeoutError


def _error_status(status):
    err = Mock()
    err.response = Mock()
    err.response.status_code = status
    return err


def _invoker_with(client):
    inv = LLMInvoker.__new__(LLMInvoker)  # 跳过 OpenAI() 真实构造
    inv.client = client
    inv.model = "test-model"
    return inv


def test_retries_on_rate_limit_then_succeeds():
    client = Mock()
    ok = Mock(choices=[Mock(message=Mock(content="OK"))])
    client.chat.completions.create.side_effect = [
        LLMRateLimitError("429", _error_status(429)),
        ok,
    ]
    inv = _invoker_with(client)
    with patch("time.sleep"):
        assert inv.ask_messages([{"role": "user", "content": "hi"}]) == "OK"
    assert client.chat.completions.create.call_count == 2


def test_gives_up_after_max_retries():
    client = Mock()
    client.chat.completions.create.side_effect = LLMRateLimitError("429", _error_status(429))
    inv = _invoker_with(client)
    with patch("time.sleep"), patch("config.settings.settings.llm_max_retries", 2):
        with pytest.raises(LLMError):
            inv.ask_messages([{"role": "user", "content": "hi"}])
    assert client.chat.completions.create.call_count == 2


def test_raises_timeout_error_class():
    err = TimeoutError("超时")
    client = Mock()
    client.chat.completions.create.side_effect = err
    inv = _invoker_with(client)
    with patch("time.sleep"), patch("config.settings.settings.llm_max_retries", 1):
        with pytest.raises(LLMTimeoutError):
            inv.ask_messages([{"role": "user", "content": "hi"}])
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_llm_retry.py -v`
Expected: FAIL — LLMRateLimitError 不存在

- [ ] **Step 3: 实现**

`rag/llm.py` 顶部新增错误类，并重写 `ask_messages`：
```python
class LLMError(Exception):
    """LLM 调用最终失败（已重试）。"""


class LLMTimeoutError(LLMError):
    pass


class LLMRateLimitError(LLMError):
    pass


class LLMAPIError(LLMError):
    pass
```

`ask_messages` 重写为（替换 L21-32 原实现；文件顶部新增 `import time` 与超时判定 helper）：
```python
import time  # 文件顶部

def _is_timeout(e: Exception) -> bool:
    """判断是否为超时类异常（内置 TimeoutError + openai APITimeoutError）。"""
    if isinstance(e, TimeoutError):
        return True
    try:
        from openai import APITimeoutError
        return isinstance(e, APITimeoutError)
    except ImportError:
        return False
```

```python
    def ask_messages(self, messages: list[dict]) -> str:
        """发送完整 messages 数组；带超时与指数退避重试。"""
        last_error: Exception | None = None
        for attempt in range(settings.llm_max_retries):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0.8,
                    max_tokens=2048,
                    timeout=settings.llm_timeout,
                )
                return resp.choices[0].message.content
            except Exception as e:
                last_error = e
                status = getattr(getattr(e, "response", None), "status_code", None)
                retryable = status in (429, 500, 502, 503, 504) or _is_timeout(e)
                if not retryable:
                    break
                if attempt < settings.llm_max_retries - 1:
                    time.sleep(2 ** attempt)

        if _is_timeout(last_error):
            raise LLMTimeoutError(str(last_error)) from last_error
        status = getattr(getattr(last_error, "response", None), "status_code", None)
        if status == 429:
            raise LLMRateLimitError(str(last_error)) from last_error
        raise LLMAPIError(str(last_error)) from last_error
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_llm_retry.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: 提交**

```bash
git add rag/llm.py tests/test_llm_retry.py
git commit -m "feat: LLM 调用超时 + 指数退避重试 + 错误分类"
```

---

### Task 13: QqSender 抽取 — 独立发送模块 + 限速

**Files:**
- Create: `bot/qq_sender.py`
- Modify: `bot/adapter.py`（`_ReplyHelper` 委托 `QqSender`，去掉 `_first` hack）
- Test: `tests/test_qq_sender.py`

**Interfaces:**
- Consumes: `settings.send_interval`（Task 1）
- Produces:
  - `class QqSender`:
    - `QqSender(api, target: dict, reply_data=None)` — target: `{"type": "private"|"group"|"guild", "user_openid"?/group_openid?/channel_id?}`
    - `async send_text(content: str)` / `async send_image(text: str, image_url: str)` / `async send_file(text: str, file_path: str)` — 均走主动发送 API，带全局最小间隔限速
    - 原 `_ReplyHelper` 行为保留：`reply_data.reply(content=...)` 仅用于首条（被动回复），其余主动发送 —— **改为：全部统一主动发送**（行为一致性优先）

- [ ] **Step 1: 写失败的测试**

`tests/test_qq_sender.py`:
```python
import asyncio
from unittest.mock import AsyncMock, Mock, patch

from bot.qq_sender import QqSender


def test_send_text_group_active():
    api = Mock()
    api.send_group_msg = AsyncMock()
    s = QqSender(api, {"type": "group", "group_openid": "g1"})
    with patch("bot.qq_sender.asyncio.sleep", new=AsyncMock()) as sleep_mock:
        asyncio.run(s.send_text("hi"))
    api.send_group_msg.assert_called_once()
    sleep_mock.assert_called_once()


def test_send_text_private():
    api = Mock()
    api.send_qq_dm = AsyncMock()
    s = QqSender(api, {"type": "private", "user_openid": "u1"})
    asyncio.run(s.send_text("hi"))
    api.send_qq_dm.assert_called_once()
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_qq_sender.py -v`
Expected: FAIL — ModuleNotFoundError

- [ ] **Step 3: 实现**

`bot/qq_sender.py`（发送核心；图片下载/上传与文件上传逻辑从 adapter `_ReplyHelper` 平移，SSRF 防护保留）：
```python
"""QQ 发送模块 — 文字/图片/文件统一主动发送 + 限速。

从 adapter 拆出，去掉 _first 被动/主动 hack，统一走主动发送 API。
"""

import asyncio
import base64
import ipaddress
import logging
import socket
from pathlib import Path
from urllib.parse import urlparse

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)


class QqSender:
    """统一发送器（主动发送 + 全局限速）。"""

    def __init__(self, api, target: dict):
        self.api = api
        self.target = target  # {"type": ..., ...}
        self._last_send = 0.0

    async def _throttle(self):
        now = asyncio.get_running_loop().time()
        wait = settings.send_interval - (now - self._last_send)
        if wait > 0:
            await asyncio.sleep(wait)
        self._last_send = asyncio.get_running_loop().time()

    async def send_text(self, content: str):
        await self._throttle()
        t = self.target
        if t["type"] == "private":
            await self.api.send_qq_dm(user_openid=t["user_openid"], content=content)
        elif t["type"] == "group":
            await self.api.send_group_msg(group_openid=t["group_openid"], content=content)
        elif t["type"] == "guild":
            await self.api.send_msg(channel_id=t["channel_id"], content=content)

    async def send_image(self, text: str, image_url: str):
        """下载网络图片（SSRF 防护）→ base64 上传 → 发送。"""
        parsed = urlparse(image_url)
        if parsed.hostname is None:
            await self.send_text(f"{text}\n（图片地址无效）")
            return
        try:
            addrs = socket.getaddrinfo(parsed.hostname, 80)
            resolved_ips = [addr[4][0] for addr in addrs]
        except Exception:
            await self.send_text(f"{text}\n（图片地址无效）")
            return
        for ip_str in resolved_ips:
            try:
                ip = ipaddress.ip_address(ip_str)
                if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                    logger.warning("SSRF 拦截: %s → %s", parsed.hostname, ip_str)
                    await self.send_text(f"{text}\n（图片地址无效）")
                    return
            except ValueError:
                await self.send_text(f"{text}\n（图片地址无效）")
                return

        try:
            img_resp = httpx.get(
                image_url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Referer": f"{parsed.scheme}://{parsed.hostname}/",
                },
                follow_redirects=False,
                timeout=15,
            )
            if img_resp.status_code != 200:
                await self.send_text(f"{text}\n（图片下载失败）")
                return
            img_data = img_resp.content
        except Exception as e:
            logger.error("图片下载失败: %s", e)
            await self.send_text(f"{text}\n（图片下载失败）")
            return

        b64 = base64.b64encode(img_data).decode()
        try:
            t = self.target
            if t["type"] == "private":
                resp = await self.api.upload_media(
                    file_type=1, url="", srv_send_msg=False,
                    file_data=b64, user_openid=t["user_openid"],
                )
            elif t["type"] == "group":
                resp = await self.api.upload_media(
                    file_type=1, url="", srv_send_msg=False,
                    file_data=b64, group_openid=t["group_openid"],
                )
            else:
                await self.send_text("频道暂不支持发图")
                return
        except Exception as e:
            logger.error("图片上传到QQ失败: %s", e)
            await self.send_text(f"{text}\n（图片上传失败）")
            return

        file_info = getattr(resp, "data", None) or resp
        if hasattr(file_info, "file_info"):
            file_info = file_info.file_info
        if file_info:
            await self._send_media(text, file_info)
        else:
            await self.send_text(f"{text}\n（图片发送失败）")

    async def send_file(self, text: str, file_path: str):
        """上传并发送本地文件（raw HTTP 方案，保留文件名）。"""
        path = Path(file_path)
        if not path.exists():
            logger.warning("文件不存在: %s", file_path)
            await self.send_text(f"{text}\n（文件没找到: {path.name}）")
            return

        filename = path.name
        ext = path.suffix.lower()
        file_type = 4
        if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            file_type = 1
        elif ext in (".mp4", ".mov", ".avi"):
            file_type = 2

        try:
            with open(path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
        except Exception as e:
            logger.error("文件读取失败: %s", e)
            await self.send_text(f"{text}\n（文件读取失败）")
            return

        t = self.target
        bot_url = "https://api.sgroup.qq.com"
        session_headers = getattr(getattr(self.api, "_session", None), "_session", None)
        headers = dict(session_headers.headers) if session_headers else {"Authorization": "QQBot " + ""}
        headers["Content-Type"] = "application/json"

        payload = {
            "file_type": file_type,
            "url": "",
            "srv_send_msg": False,
            "file_data": b64,
            "file_name": filename,
        }
        try:
            if t["type"] == "private":
                file_url = f"{bot_url}/v2/users/{t['user_openid']}/files"
            elif t["type"] == "group":
                file_url = f"{bot_url}/v2/groups/{t['group_openid']}/files"
            else:
                await self.send_text("频道暂不支持发文件")
                return
            async with httpx.AsyncClient() as client:
                resp = await client.post(file_url, json=payload, headers=headers, timeout=30)
                data = resp.json()
        except Exception as e:
            logger.error("文件上传失败: %s", e)
            await self.send_text("文件上传失败了 😅")
            return

        file_info = data.get("file_info") or data.get("data", {}).get("file_info", "")
        if file_info:
            await self._send_media(f"📎 {filename}", file_info)
        else:
            logger.warning("上传未返回 file_info: %s", data)
            await self.send_text("文件发送失败了 😅")

    async def _send_media(self, text: str, file_info: str):
        await self._throttle()
        t = self.target
        if t["type"] == "private":
            await self.api.send_qq_dm(
                user_openid=t["user_openid"], content=text, media_file_info=file_info,
            )
        elif t["type"] == "group":
            await self.api.send_group_msg(
                group_openid=t["group_openid"], content=text, media_file_info=file_info,
            )
```

`bot/adapter.py` 的 `_ReplyHelper` 替换为薄委托（保留类名以最小化 adapter 改动，内部直接持有一个 `QqSender` 并删掉 `_first`）：
```python
class _ReplyHelper:
    """多段消息回复助手 — 委托 QqSender 统一主动发送。"""

    def __init__(self, data, api, target: dict):
        from bot.qq_sender import QqSender
        self.sender = QqSender(api, target)

    async def __call__(self, content: str = "", file_path: str = "", image_url: str = ""):
        if file_path:
            await self.sender.send_file(content, file_path)
        elif image_url:
            await self.sender.send_image(content, image_url)
        else:
            await self.sender.send_text(content)
```

删除 `_ReplyHelper` 中旧的 `_send_active` / `_send_image` / `_send_file` 全部实现（L26-243）。

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_qq_sender.py tests/test_adapter_sender.py -v`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
git add bot/qq_sender.py bot/adapter.py tests/test_qq_sender.py
git commit -m "refactor: 发送逻辑抽取 QqSender（统一主动发送 + 限速）"
```

---

### Task 14: 图片搜索 — 缓存 + Bing 兜底

**Files:**
- Modify: `bot/image_search.py`
- Test: `tests/test_image_search.py`

**Interfaces:**
- Consumes: `settings.image_cache_ttl`（Task 1）
- Produces: `search_images(query, max_results) -> list[str]`（接口不变；内存缓存 + 搜狗→Bing→DDG 轮询）

- [ ] **Step 1: 写失败的测试**

`tests/test_image_search.py`:
```python
import time
from unittest.mock import patch

from bot.image_search import _cache, search_images


def test_cache_used_on_second_call():
    _cache.clear()
    with patch("bot.image_search._search_sogou", return_value=["http://a.com/1.jpg"]), \
         patch("bot.image_search._search_bing", return_value=[]), \
         patch("bot.image_search._search_ddg", return_value=[]):
        r1 = search_images("校园", 1)
        r2 = search_images("校园", 1)
        assert r1 == r2 == ["http://a.com/1.jpg"]
        assert len(_cache) == 1


def test_cache_expired_after_ttl():
    _cache.clear()
    with patch("bot.image_search._search_sogou", return_value=["http://a.com/1.jpg"]), \
         patch("bot.image_search._search_bing", return_value=[]), \
         patch("bot.image_search._search_ddg", return_value=[]):
        search_images("校园", 1)
        # 伪造过期（settings.image_cache_ttl 默认 3600）
        _cache[next(iter(_cache))] = ([], time.time() - 9999)
        with patch("bot.image_search._search_sogou", return_value=["http://b.com/2.jpg"]), \
             patch("bot.image_search._search_bing", return_value=[]), \
             patch("bot.image_search._search_ddg", return_value=[]):
            r = search_images("校园", 1)
            assert r == ["http://b.com/2.jpg"]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_image_search.py -v`
Expected: FAIL — `_cache` / `_search_bing` 不存在

- [ ] **Step 3: 实现**

`bot/image_search.py` 顶部加缓存与模块级 TTL 变量，新增 `_search_bing`，`search_images` 改为缓存+轮询：
```python
import logging
import re
import json
import time

logger = logging.getLogger(__name__)

_cache: dict[str, tuple[list[str], float]] = {}
_cache_ttl: int = 3600  # 由 settings 注入


def search_images(query: str, max_results: int = 3) -> list[str]:
    """搜索网络图片（缓存 + 搜狗→Bing→DDG 轮询）。"""
    from config.settings import settings
    global _cache_ttl
    _cache_ttl = settings.image_cache_ttl

    now = time.time()
    hit = _cache.get(query)
    if hit and now - hit[1] < _cache_ttl:
        return hit[0][:max_results]

    for engine in (_search_sogou, _search_bing, _search_ddg):
        try:
            urls = engine(query, max_results)
            if urls:
                _cache[query] = (urls, now)
                return urls[:max_results]
        except Exception:
            continue
    return []
```

`_search_bing`（在 `_search_sogou` 之后新增）：
```python
def _search_bing(query: str, max_results: int) -> list[str]:
    """Bing 图片搜索（兜底，国内可访问）。"""
    try:
        import httpx
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        r = httpx.get(
            "https://www.bing.com/images/search",
            params={"q": query, "form": "HDRSC2"},
            headers=headers,
            follow_redirects=True,
            timeout=15,
        )
        if r.status_code != 200:
            return []
        # murl 是原图地址
        urls = re.findall(r'murl&quot;:&quot;(https?://[^&"]+)', r.text)
        if not urls:
            urls = re.findall(r'"murl":"(https?://[^"]+)"', r.text)
        seen, out = set(), []
        for u in urls:
            u = u.replace("\\/", "/").replace("&amp;", "&")
            if u not in seen and u.startswith("http") and not u.endswith(".svg"):
                seen.add(u)
                out.append(u)
        return out[:max_results]
    except Exception as e:
        logger.debug("Bing 搜索失败: %s", e)
        return []
```

`search_images` 原实现（L10-16）整体替换为上面的版本；`_search_sogou` / `_search_ddg` 保持不变。

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_image_search.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: 提交**

```bash
git add bot/image_search.py tests/test_image_search.py
git commit -m "feat: 图片搜索缓存 + Bing 兜底"
```

---

## 阶段 4：工程化

### Task 15: 删死代码 + 配置收敛

**Files:**
- Delete: `rag/chroma_client.py`、`rag/embedder.py`、`data/knowledge_builder.py`、`chroma_data/`（整个目录）
- Modify: `rag/retriever.py`（删 `Retriever` 类）、`requirements.txt`、`config/settings.py`、`.env.example`、`README.md`（架构图/依赖表）、`CLAUDE.md`（技术栈/目录）

**Interfaces:**
- Consumes: 全部前期任务
- Produces: 无（纯清理）

- [ ] **Step 1: 删除文件并更新配置**

```bash
git rm rag/chroma_client.py rag/embedder.py data/knowledge_builder.py
rm -rf chroma_data
```

`config/settings.py` 删除：
```python
    # Chroma
    chroma_persist_dir: str = "./chroma_data"
    chroma_collection_name: str = "wust_knowledge"

    # RAG
    rag_top_k: int = 3
    rag_chunk_size: int = 512
```

`requirements.txt` 删除 `chromadb==0.5.0` 与 `sentence-transformers==3.0.0` 两行。

`rag/retriever.py` 删除 `Retriever` 类（L6-29 及 `from config.prompts.qa_prompt import QA_PROMPT_TEMPLATE`、`from config.settings import settings` 中仅该类使用的导入，保留 `QA_PROMPT_TEMPLATE` 若仍被引用则一并清理）。

`README.md`：
- 架构图（L19-42）移除"向量检索模式"表述，改为"纯 LLM 路由"
- 依赖说明表（L175-187）删 chromadb / sentence-transformers 两行
- 双 LLM 设计表保留

`CLAUDE.md`：
- 项目概述（L6-9）改为："采用 LLM 路由 + RAG 架构，后端 Python FastAPI，LLM 为 DeepSeek V4 Flash API，QQ 机器人基于官方 OpenAPI v2。"
- 技术栈（L20-22）删 "Chroma, BGE-M3 (sentence-transformers)"，改为 "DeepSeek V4 Flash API, qg_botsdk (QQ Official API v2)"

`.env.example` 保持现状（无 chroma 相关项，无需改）。

- [ ] **Step 2: 验证删除后代码可导入**

Run: `python -c "from rag.retriever import LlmFileRetriever; from bot.handlers import MessageHandler; from bot.session import SessionManager; print('OK')"`
Expected: `OK`（无报错）

- [ ] **Step 3: 运行全量测试**

Run: `python -m pytest tests/ -v`
Expected: 全部 PASS

- [ ] **Step 4: 提交**

```bash
git add -A
git commit -m "refactor: 删除 Chroma/BGE-M3 死代码，配置与文档收敛"
```

---

### Task 16: 日志 — 请求 ID + 文件输出

**Files:**
- Modify: `app.py`、`bot/handlers.py`
- Test: `tests/test_logging.py`

**Interfaces:**
- Consumes: 无
- Produces: `log/app.log`（RotatingFileHandler，5MB × 7）；每条消息生成 `req-xxxx` 请求 ID 并贯穿日志；`MessageHandler._process` 开头 `logger.info("[%s] 收到消息", req_id)`（req_id 由调用方传入）

- [ ] **Step 1: 写失败的测试**

`tests/test_logging.py`:
```python
from bot.handlers import MessageHandler


def test_request_id_format():
    req_id = MessageHandler.new_request_id()
    assert req_id.startswith("req-")
    assert len(req_id) == 4 + 6
    assert req_id[4:].isalnum()
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_logging.py -v`
Expected: FAIL — `new_request_id` 不存在

- [ ] **Step 3: 实现**

`app.py` L11 的 `logging.basicConfig` 替换为：
```python
from logging.handlers import RotatingFileHandler

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        RotatingFileHandler("log/app.log", maxBytes=5 * 1024 * 1024, backupCount=7, encoding="utf-8"),
    ],
)
```

`bot/handlers.py` 的 `MessageHandler` 增加类方法：
```python
    @staticmethod
    def new_request_id() -> str:
        import random
        import string
        return "req-" + "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
```

`MessageHandler.handle_private` / `handle_group` / `handle_guild` 各自开头生成 req_id 并记日志（示例，三个方法同样处理）：
```python
    async def handle_private(self, content: str, user_openid: str, reply_func) -> str:
        req_id = self.new_request_id()
        logger.info("[%s] [私聊] %s 提问: %s", req_id, user_openid[:8], content[:50])
        return await self._process(user_openid, content, reply_func)
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_logging.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: 提交**

```bash
git add app.py bot/handlers.py tests/test_logging.py
git commit -m "feat: 请求 ID 追踪 + 日志文件输出"
```

---

### Task 17: 数据流水线 — 重跑索引 + 关键词 + 端到端验证

**Files:**
- 无代码改动；执行数据构建
- 产出：`data/file_index.json`（含 keywords）、`session_data/wust.db` 迁移验证

**Interfaces:**
- Consumes: `data/build_index.py`、`data/summarize_files.py`（Task 3）
- Produces: 生产数据文件

- [ ] **Step 1: 重建索引**

Run: `python -m data.build_index`
Expected: 打印"文件索引已生成"和话题分布（约 256 个源文件）

- [ ] **Step 2: 生成关键词（需要 .env 里的 DEEPSEEK_API_KEY）**

Run: `python -m data.summarize_files`
Expected: 打印"完成 N 个文件"，抽样展示关键词。若未配置 API key，此步跳过并在 learnings 记录（keywords 为空时路由用 topic 兜底）。

- [ ] **Step 3: 迁移旧用户记忆**

Run: `python -c "from data.storage import Storage; print(Storage().migrate_from_json('session_data/user_memory.json'))"`
Expected: `True`（存在旧 JSON 时）

- [ ] **Step 4: 运行全量测试 + 冒烟启动**

Run: `python -m pytest tests/ -v` 然后 `RELOAD=0 python -c "import app; print('import ok')"`
Expected: 测试全绿；`import ok`（不实际连接 QQ）

- [ ] **Step 5: 提交（若有生成文件变动）**

```bash
git add data/file_index.json 2>/dev/null; git commit -m "chore: 重建文件索引与关键词" 2>/dev/null || echo "无索引变动"
```

---

### Task 18: 验收测试 + learnings + 文档收尾

**Files:**
- Modify: `.ai-workflow/learnings/2026-08-01-rag-refactor.md`（新建）
- Modify: `CLAUDE.md` / `README.md`（如有遗留）

- [ ] **Step 1: 编写验收清单脚本**（新增 `tests/test_acceptance.py`，纯逻辑断言，不依赖网络）

`tests/test_acceptance.py`:
```python
"""验收：核心链路不变量。"""

from bot.handlers import MessageHandler
from bot.session import SessionManager
from rag.file_loader import structure_text, build_section_index
from bot.qq_sender import QqSender


def test_message_handler_components_connect():
    h = MessageHandler()
    assert h.retriever is not None
    assert h.llm is not None
    assert h.sessions is not None
    assert h.memory is not None


def test_session_persists_via_sqlite(tmp_path):
    from data.storage import Storage
    db = Storage(str(tmp_path / "a.db"))
    mgr = SessionManager(storage=db)
    mgr.append_history("k", "user", "问题")
    mgr.save_all()
    mgr2 = SessionManager(storage=Storage(str(tmp_path / "a.db")))
    mgr2.load_all()
    assert mgr2.get_or_create("k").history[0]["content"] == "问题"


def test_no_dead_imports():
    import importlib.util
    for mod in ("rag.chroma_client", "rag.embedder", "data.knowledge_builder"):
        assert importlib.util.find_spec(mod) is None
```

- [ ] **Step 2: 运行并确认全绿**

Run: `python -m pytest tests/ -v`
Expected: 全部 PASS（含验收）

- [ ] **Step 3: 写 learnings**

`.ai-workflow/learnings/2026-08-01-rag-refactor.md`：
```markdown
---
title: RAG 重构经验（质量优先）
date: 2026-08-01
category: pattern
tags:
  - rag
  - architecture
  - wust
---

## Context
纯 LLM 路由架构 + 质量优先改造。

## Insight
1. 质量优先意味着：选中文件全文进 prompt + 章节结构化标记，胜过摘要/分块（LLM 看到完整原文才答得准）
2. 回答自检（第二轮 LLM 核对数字可溯源）是防编造最有效的手段，成本可接受
3. 会话历史净化（剥离参考信息块）后 token 大幅下降，动态组装取代缓存完整 messages
4. 话题检测与路由保持独立调用，合并会互相拖累

## Recommendation
长文件分级加载（[READ:]）只留给 >50k 字符的超长文件；预算管理只做兜底不做预压缩。
```

- [ ] **Step 4: 检查 CLAUDE.md / README 一致性**

Run: `grep -rn "chroma\|bge\|sentence-transformers" CLAUDE.md README.md` （大小写不敏感）
Expected: 无匹配输出

- [ ] **Step 5: 提交**

```bash
git add tests/test_acceptance.py .ai-workflow/learnings/2026-08-01-rag-refactor.md
git commit -m "test: 验收测试 + learnings 记录重构经验"
```

---

## Self-Review 备注

- 设计文档每一条均已映射到任务：1.1→Task 3、1.2/1.5→Task 4、1.3→Task 2/5、1.4/1.6→Task 6、2.1/2.2/2.3→Task 8/10、2.4→Task 11、2.5→Task 7/9、3.1→Task 12、3.3→Task 13、3.4→Task 14、4.1/4.2→Task 15、4.4→Task 16、4.5→Task 15/18、验收→Task 17/18
- 接口连续性已检查：`route()` 返回类型变化（list[str]→list[dict]）在 Task 4 定义、Task 5 消费；`_process` 新增 `sender` 参数在 Task 10 定义、Task 11 传入
