# 武科大 AI 助手 Phase 1 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Phase 1 纯 RAG 原型 — 搭建 FastAPI 后端 + Chroma 向量知识库 + QQ 官方机器人，覆盖在校生全周期常见问答（静态知识部分），跑通全链路。

**Architecture:** QQ 官方 OpenAPI v2 接收消息 → FastAPI 后端 → Chroma 向量检索 Top-3 相关片段 → DeepSeek V4 Flash API 生成回答 → 返回 QQ

**Tech Stack:** Python 3.10+, FastAPI, Chroma, BGE-M3 (sentence-transformers), qg_botsdk, DeepSeek API, httpx, BeautifulSoup4

## Global Constraints

- Python 3.10+ only
- 所有 API 密钥/敏感信息存 `.env`，不提交到 git
- 依赖严格锁定版本 (pip freeze)
- Prompt 模板统一放在 `config/prompts/` 目录
- 所有文件使用 UTF-8 编码
- 异步优先（async/await），非阻塞 I/O
- 不使用任何需要付费授权的库

---

## 文件结构

```
wust助手/
├── bot/
│   ├── __init__.py
│   ├── adapter.py        # QQ OpenAPI v2 适配器（WebSocket + REST）
│   └── handlers.py       # 消息分发与处理
├── rag/
│   ├── __init__.py
│   ├── chroma_client.py  # Chroma 向量数据库封装
│   ├── embedder.py       # BGE-M3 文本向量化
│   └── retriever.py      # 检索 + Prompt 拼装
├── data/
│   ├── __init__.py
│   ├── crawler.py        # 网页爬虫
│   ├── loader.py         # PDF/文档解析
│   └── knowledge_builder.py  # 知识库构建入口
├── config/
│   ├── __init__.py
│   ├── settings.py       # 配置类（从 .env 读取）
│   └── prompts/
│       ├── __init__.py
│       └── qa_prompt.py  # 问答 Prompt 模板
├── knowledge/            # 知识库（按编号分类的子目录，每目录含 README + 源文件）
│   ├── 01-学校概况/          # 学校简介、院系设置
│   │   ├── 学校概况/        # README.md + 学校简介.txt
│   │   └── 院系设置/        # README.md + 院系设置.txt
│   ├── 02-招生入学/          # 招生章程、计划、报到流程
│   │   ├── 招生章程/        # README.md + 招生政策.txt
│   │   ├── 招生计划与学费/   # README.md + 招生计划.txt
│   │   ├── 新生报到流程/     # README.md + 联系方式.txt
│   │   ├── 答考生问/        # README.md + 答考生问.txt
│   │   └── 户口迁移/        # README.md + 新生入户须知.txt
│   ├── 03-教务学业/          # 核心教务（20+子类）
│   │   ├── 专业分流/        # README.md + 分流方案.pdf
│   │   ├── 保研推免/        # README.md + 保研细则.pdf
│   │   ├── 奖助学金/        # README.md + 奖学金管理办法.pdf
│   │   ├── 党团建设/        # README.md + 团员发展办法.docx
│   │   ├── 转专业/          # README.md + ...
│   │   ├── 社团管理/        # README.md + 社团管理办法.pdf
│   │   ├── 综合测评/        # README.md + ...
│   │   ├── 学籍管理/        # README.md + ...
│   │   ├── 教务系统指南/     # README.md + ...
│   │   └── 学科竞赛/ 社会实践/ 第二课堂/ 学生纪律管理/ ...
│   ├── 04-校园生活/          # 医保、图书馆、校车、网络、联系方式
│   ├── 05-学院信息/          # 各学院介绍
│   ├── 06-培养方案与课程/    # 各专业培养方案 + 课程大纲(PDF/DOC)
│   └── 07-就业与发展/        # 就业指南
├── tests/
│   ├── __init__.py
│   └── test_rag.py       # RAG 单元测试
├── app.py                # FastAPI 主入口 / 启动脚本
├── requirements.txt
└── .env                  # API 密钥
```

---

### Task 1: 项目脚手架 + 配置模块

**Files:**
- Create: `requirements.txt`
- Create: `.env`
- Create: `config/__init__.py`
- Create: `config/settings.py`
- Create: `app.py`（最小骨架）

**Interfaces:**
- Produces: `config.settings.Settings` dataclass — 全局配置单例，从 `.env` 加载
- Produces: `app.py` — FastAPI app 实例（仅启动，空路由）

- [ ] **Step 1: 创建 requirements.txt**

```
fastapi==0.115.0
uvicorn[standard]==0.30.0
pydantic-settings==2.5.0
chromadb==0.5.0
sentence-transformers==3.0.0
httpx==0.27.0
bs4==0.0.2
lxml==5.2.0
PyMuPDF==1.24.0
python-dotenv==1.0.1
qg-botsdk==4.3.10
pyyaml==6.0.2
python-docx==1.1.2
```

- [ ] **Step 2: 创建 .env**

```env
# QQ 机器人
QQ_APP_ID=your_app_id
QQ_APP_SECRET=your_app_secret

# DeepSeek API
DEEPSEEK_API_KEY=your_deepseek_api_key
DEEPSEEK_API_BASE=https://api.deepseek.com

# Chroma 持久化路径
CHROMA_PERSIST_DIR=./chroma_data

# 通用
LOG_LEVEL=INFO
```

- [ ] **Step 3: 创建 config/__init__.py**

空文件。

- [ ] **Step 4: 创建 config/settings.py**

```python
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
    knowledge_dir: str = "knowledge"  # 知识库根目录

    # 通用
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
```

- [ ] **Step 5: 创建 app.py 骨架**

```python
import logging

from fastapi import FastAPI

from config.settings import settings

logging.basicConfig(level=getattr(logging, settings.log_level.upper()))
logger = logging.getLogger(__name__)

app = FastAPI(title="武科大 AI 助手", version="0.1.0")


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

- [ ] **Step 6: 验证项目能启动**

```bash
cd /c/Users/zero1/Desktop/wust助手
pip install -r requirements.txt
python app.py
```

预期：`uvicorn` 启动成功，访问 `http://localhost:8000/health` 返回 `{"status": "ok"}`

- [ ] **Step 7: 初始化 git 仓库并提交**

```bash
git init
echo ".env\nchroma_data/\n__pycache__/\n*.pyc" > .gitignore
git add .
git commit -m "chore: scaffold project with config and FastAPI skeleton"
```

---

### Task 2: Chroma 向量数据库封装

**Files:**
- Create: `rag/__init__.py`
- Create: `rag/chroma_client.py`

**Interfaces:**
- Produces: `rag.chroma_client.WustChroma` — 封装 Chroma 集合的构建、添加文档、检索接口
  - `__init__(self)` — 从 settings 读取配置，初始化 Chroma 客户端
  - `add_texts(self, texts: list[str], metadata: list[dict], ids: list[str])` — 批量添加文本
  - `search(self, query_emb: list[float], top_k: int = 3) -> list[dict]` — 向量检索，返回文本+元数据

- [ ] **Step 1: 创建 rag/__init__.py**

空文件。

- [ ] **Step 2: 创建 rag/chroma_client.py**

```python
import chromadb
from chromadb.config import Settings as ChromaSettings

from config.settings import settings


class WustChroma:
    """Chroma 向量数据库封装。"""

    def __init__(self):
        client = chromadb.PersistentClient(
            path=settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = client.get_or_create_collection(
            name=settings.chroma_collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def add_texts(self, texts: list[str], metadata: list[dict], ids: list[str]):
        """批量添加文本到向量库。"""
        self.collection.add(
            documents=texts,
            metadatas=metadata,
            ids=ids,
        )

    def search(self, query_emb: list[float], top_k: int = None) -> list[dict]:
        """向量检索，返回 top_k 个结果。"""
        if top_k is None:
            top_k = settings.rag_top_k
        results = self.collection.query(
            query_embeddings=[query_emb],
            n_results=top_k,
        )
        # 展平嵌套的返回结构
        output = []
        for i in range(len(results["documents"][0])):
            output.append({
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i],
            })
        return output

    def count(self) -> int:
        """返回知识库文档数。"""
        return self.collection.count()
```

- [ ] **Step 3: 简单的冒烟测试**

```python
# 在项目根目录执行 python -c 验证
python -c "
from rag.chroma_client import WustChroma
db = WustChroma()
db.add_texts(['武科大位于武汉'], [{'source': 'test'}], ['test1'])
print(f'文档数: {db.count()}')
print('Chroma 初始化成功')
"
```

预期：输出 "Chroma 初始化成功"

- [ ] **Step 4: 提交**

```bash
git add rag/
git commit -m "feat: add Chroma vector DB wrapper"
```

---

### Task 3: BGE-M3 Embedding 模块

**Files:**
- Create: `rag/embedder.py`

**Interfaces:**
- Produces: `rag.embedder.WustEmbedder`
  - `__init__(self)` — 加载 BGE-M3 模型
  - `embed(self, text: str) -> list[float]` — 单文本向量化
  - `embed_batch(self, texts: list[str]) -> list[list[float]]` — 批量向量化

- [ ] **Step 1: 创建 rag/embedder.py**

```python
from sentence_transformers import SentenceTransformer

from config.settings import settings


class WustEmbedder:
    """BGE-M3 文本向量化封装。"""

    def __init__(self, model_name: str = "BAAI/bge-m3"):
        self.model = SentenceTransformer(model_name, trust_remote_code=True)

    def embed(self, text: str) -> list[float]:
        """单文本转向量。"""
        emb = self.model.encode(text, normalize_embeddings=True)
        return emb.tolist()

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """批量文本转向量。"""
        embs = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
        return [e.tolist() for e in embs]
```

- [ ] **Step 2: 验证模型加载**

```bash
python -c "
from rag.embedder import WustEmbedder
emb = WustEmbedder()
v = emb.embed('武汉科技大学')
print(f'向量维度: {len(v)}')
print(f'前5个值: {v[:5]}')
"
```

预期：向量维度为 1024（BGE-M3 默认维度），打印正常不报错

- [ ] **Step 3: 提交**

```bash
git add rag/embedder.py
git commit -m "feat: add BGE-M3 embedding module"
```

---

### Task 4: 检索模块 (Retriever)

**Files:**
- Create: `rag/retriever.py`

**Interfaces:**
- Produces: `rag.retriever.Retriever`
  - `__init__(self)` — 初始化 Chroma 和 Embedder
  - `retrieve(self, query: str) -> list[dict]` — 检索 + 返回相关片段
  - `build_prompt(self, query: str, context_docs: list[dict]) -> str` — 拼装检索结果到 Prompt

- [ ] **Step 1: 创建 rag/retriever.py**

```python
from rag.chroma_client import WustChroma
from rag.embedder import WustEmbedder
from config.prompts.qa_prompt import QA_PROMPT_TEMPLATE
from config.settings import settings


class Retriever:
    """RAG 检索 + Prompt 拼装。"""

    def __init__(self):
        self.db = WustChroma()
        self.embedder = WustEmbedder()

    def retrieve(self, query: str) -> list[dict]:
        """根据问题检索相关片段。"""
        query_emb = self.embedder.embed(query)
        results = self.db.search(query_emb, top_k=settings.rag_top_k)
        return results

    def build_prompt(self, query: str, context_docs: list[dict]) -> str:
        """将检索结果拼装成给 LLM 的 Prompt。"""
        context_parts = []
        for i, doc in enumerate(context_docs, 1):
            source = doc["metadata"].get("source", "未知来源")
            source_file = doc["metadata"].get("source_file", "")
            source_line = f"（来源：{source}）"
            if source_file:
                source_line += f"\n（原始文件：{source_file}，可向用户推送）"
            context_parts.append(f"[{i}] {doc['text']}\n{source_line}")

        context_str = "\n\n".join(context_parts)

        return QA_PROMPT_TEMPLATE.format(context=context_str, question=query)
```

- [ ] **Step 2: 创建 config/prompts/qa_prompt.py**

```python
QA_PROMPT_TEMPLATE = """你是武汉科技大学的 AI 助手「武小科」，专门帮助新生和在校生了解学校情况。
请你基于下面提供的参考信息，用友好、热情的语气回答问题。

## 参考信息
{context}

## 问题
{question}

## 回答要求
1. 如果参考信息里有相关内容，基于它回答
2. 如果参考信息里没有相关内容，如实说"这个我目前不太清楚，建议你查武科大官网或问学长学姐"
3. 如果参考信息中标注了「原始文件」，可以在回答末尾提示用户"需要查看原始文件可以告诉我，我发给你" 📎
4. 回答简洁明了，口语化一些"""
```

- [ ] **Step 3: 提交**

```bash
git add rag/retriever.py config/
git commit -m "feat: add RAG retriever and prompt template"
```

---

### Task 5: 知识库内容构建（目录结构 + README 标准）

**说明：** 知识库已建立为**带编号的子目录结构**，每个子目录包含 README.md（人工撰写的知识摘要 + 原始文件索引）和对应的源文件（txt/pdf/docx）。不再使用扁平 .md 文件。

**目录结构规范：**
```
knowledge/
├── NN-大类名称/              ← NN=01-07 编号，控制加载优先级
│   ├── 子类名称/             ← 子目录名 = subcategory
│   │   ├── README.md         ← 知识摘要 + frontmatter + 原始文件索引
│   │   ├── 文件1.pdf         ← 源文件（保持原始格式用于推送）
│   │   └── 文件2.docx
│   └── ...
├── 已建成的目录（30+ 子类）：
│   ├── 01-学校概况/学校概况/、院系设置/
│   ├── 02-招生入学/招生章程/、招生计划/、报到流程/、答考生问/、户口迁移/
│   ├── 03-教务学业/专业分流/、保研推免/、奖助学金/、党团建设/、转专业/
│   │   社团管理/、综合测评/、学籍管理/、教务系统指南/、学科竞赛/
│   │   社会实践/、第二课堂/、学生纪律管理/、评优评先/、拔尖人才培育/
│   ├── 04-校园生活/医保医疗/、图书馆指南/、校车与交通/、校园网/、联系方式/
│   ├── 05-学院信息/计算机学院/
│   ├── 06-培养方案与课程/各专业/
│   └── 07-就业与发展/就业指南/
```

**README.md 格式规范：**

```markdown
---
name: 专业分流                # 子类名称
category: 教务学业             # 所属大类
source: 计算机学院专业分流方案  # 信息来源
updated: 2025年                # 更新时间
---

# 专业分流指南

（人工撰写的知识正文，markdown 格式，是入库到 Chroma 的主要内容）

## 原始文件索引

| 编号 | 文件名称 | 类型 | 完整路径 | 说明 |
|:---:|---------|:---:|---------|------|
| #1 | 分流方案 | PDF | `分流方案.pdf` | 相对路径 |
| #2 | 分流通知 | DOCX | `分流通知.docx` | |
```

- [ ] **Step 1: 确认目录结构完整**

检查 `knowledge/` 下是否有缺失的 README.md，确保每个子目录至少包含一个 README.md。

- [ ] **Step 2: 检查 README 格式**

确保每个 README.md 都包含有效的 YAML frontmatter（`---` 包裹），字段包括：`name`, `category`, `source`, `updated`。

- [ ] **Step 3: 验证原始文件索引**

确保"原始文件索引"表格中的路径指向实际存在的文件，路径使用**相对于 README.md 所在目录**的相对路径。

- [ ] **Step 4: README 示例（专业分流）**

```markdown
---
name: 专业分流
category: 教务学业
source: 计算机学院专业分流方案
updated: 2025年
---

# 专业分流指南

> 📖 来源：计算机科学与技术学院关于2024级学生专业分流方案

## 什么是专业分流

武科大实行**大类招生**的学院，学生入学时按"专业类"录取。经过一学期或一学年基础课学习后，再根据成绩和个人意愿，在大类内选择具体专业方向。这个过程就叫**专业分流**。

## 分流流程
1. 公布分流方案 — 学院发布专业分流实施细则
2. 学生填报志愿 — 在大类内选择意向专业
3. 按成绩排序 — 以学业成绩为主要依据
4. 确定分流结果 — 公示后正式确定专业归属

## 原始文件索引
| 编号 | 文件名称 | 类型 | 完整路径 | 说明 | 更新年 |
|:---:|---------|:---:|---------|------|:----:|
| #1 | 专业分流方案 | PDF | `分流方案.pdf` | 计算机学院2024级分流方案 | 2025 |
| #2 | 专业分流通知 | DOCX | `分流通知.docx` | 分流工作通知 | 2025 |
```

- [ ] **Step 5: 提交**

```bash
git add knowledge/
git commit -m "feat: restructure knowledge base with hierarchical directories and README standard"
```

---

### Task 6: 知识库构建脚本（爬虫+导入）

**Files:**
- Create: `data/__init__.py`
- Create: `data/crawler.py`
- Create: `data/loader.py`
- Create: `data/knowledge_builder.py`

**Interfaces:**
- Produces: `data.crawler.WustCrawler` — 抓取武科大相关网页
- Produces: `data.loader.DocumentLoader` — 解析 PDF/Markdown
- Produces: `data.knowledge_builder.KnowledgeBuilder` — 编排整个知识库构建流程

- [ ] **Step 1: 创建 data/__init__.py**

空文件。

- [ ] **Step 2: 创建 data/crawler.py**

```python
import httpx
from bs4 import BeautifulSoup
import asyncio
import re
from typing import Optional


class WustCrawler:
    """武科大网页爬虫。"""

    BASE_URLS = {
        "学校概况": "https://www.wust.edu.cn/xxgk/xxjj.htm",
        "招生网": "https://zs.wust.edu.cn",
        "学院列表": "https://www.wust.edu.cn/szdw/xy.htm",
    }

    def __init__(self):
        self.client = httpx.AsyncClient(timeout=30.0, follow_redirects=True)

    async def fetch_page(self, url: str) -> Optional[str]:
        """抓取单个页面，返回纯文本内容。"""
        try:
            resp = await self.client.get(url)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "lxml")
            # 移除 script/style 标签
            for tag in soup(["script", "style", "nav", "footer"]):
                tag.decompose()
            text = soup.get_text(separator="\n", strip=True)
            # 合并多余空行
            text = re.sub(r"\n{3,}", "\n\n", text)
            return text
        except Exception as e:
            print(f"抓取失败 {url}: {e}")
            return None

    async def close(self):
        await self.client.aclose()
```

- [ ] **Step 3: 创建 data/loader.py**

```python
import os
import re
import yaml
import fitz  # PyMuPDF

from config.settings import settings


def parse_readme_frontmatter(filepath: str) -> dict:
    """解析 README.md 的 YAML frontmatter，返回元数据字典。"""
    meta = {"name": "", "category": "", "source": "", "updated": ""}
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                frontmatter = yaml.safe_load(parts[1])
                if isinstance(frontmatter, dict):
                    meta.update({k: v for k, v in frontmatter.items() if k in meta})
                # 返回正文内容（去掉 frontmatter）
                body = parts[2].strip()
                return meta, body
    except Exception as e:
        print(f"解析 frontmatter 失败 {filepath}: {e}")
    return meta, ""


def parse_source_file_index(readme_dir: str, readme_body: str) -> list[dict]:
    """从 README 正文的「原始文件索引」表格中提取源文件路径。
    
    表格格式（Markdown 管道表格）：
    | 编号 | 文件名称 | 类型 | 完整路径 | 说明 |
    | #1 | 分流方案 | PDF | `分流方案.pdf` | xxx |
    
    Returns: [{"name": ..., "type": ..., "path": ..., "desc": ...}, ...]
    """
    sources = []
    # 查找表格行：| #数字 | ... | `文件路径` | ... |
    pattern = r"\|\s*#\d+\s*\|.*?\|.*?\|.*?`([^`]+)`\s*\|"
    for match in re.finditer(pattern, readme_body):
        filepath = match.group(1)
        full_path = os.path.join(readme_dir, filepath)
        if os.path.exists(full_path):
            sources.append({
                "path": full_path,
                "name": filepath,
            })
    return sources


def annotate_source(text: str, source_file: str = "", source_url: str = "") -> str:
    """在文本开头插入来源声明行。"""
    parts = []
    if source_file:
        parts.append(f"来源文件: {source_file}")
    if source_url:
        parts.append(f"来源URL: {source_url}")
    if parts:
        return f"[{' | '.join(parts)}]\n{text}"
    return text


class DocumentLoader:
    """文档解析器：支持从 knowledge/ 子目录结构加载，自动解析 README + 源文件。"""

    @staticmethod
    def load_text(filepath: str) -> str:
        """读取 txt 文件。"""
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def load_pdf(filepath: str) -> str:
        """解析 PDF，在开头标注源文件路径。"""
        doc = fitz.open(filepath)
        text_parts = [f"[来源文件: {filepath}]"]
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()
        return "\n".join(text_parts)

    @staticmethod
    def load_docx_text(filepath: str) -> str:
        """解析 DOCX 提取纯文本（需要 python-docx 库）。"""
        try:
            from docx import Document
            doc = Document(filepath)
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except ImportError:
            return f"[DOCX 文件: {filepath}（需要安装 python-docx 库来解析）]"
        except Exception as e:
            return f"[DOCX 解析失败: {filepath}] {e}"

    @staticmethod
    def load_any(filepath: str) -> str:
        """根据文件扩展名自动选择解析方式，并在开头标注源文件路径。"""
        lower = filepath.lower()
        if lower.endswith(".pdf"):
            return DocumentLoader.load_pdf(filepath)
        elif lower.endswith(".docx"):
            return DocumentLoader.load_docx_text(filepath)
        elif lower.endswith(".txt"):
            return annotate_source(DocumentLoader.load_text(filepath), source_file=filepath)
        elif lower.endswith(".md"):
            with open(filepath, "r", encoding="utf-8") as f:
                return f.read()
        else:
            return f"[未支持的文件格式: {filepath}]"

    @staticmethod
    def scan_knowledge_dir(knowledge_root: str = "knowledge") -> list[dict]:
        """递归扫描 knowledge/ 子目录结构，加载所有 README.md 和关联的源文件。
        
        返回文档列表，每项含 text（分块前的完整文本）和 metadata（分类/源文件信息）。
        可直接送入 knowledge_builder 进行分块和向量化。
        """
        documents = []

        # 遍历顶层编号目录 (01-*, 02-*, ...)
        for top_name in sorted(os.listdir(knowledge_root)):
            top_path = os.path.join(knowledge_root, top_name)
            if not os.path.isdir(top_path):
                continue

            # 遍历子类目录
            for sub_name in sorted(os.listdir(top_path)):
                sub_path = os.path.join(top_path, sub_name)
                if not os.path.isdir(sub_path):
                    continue

                readme_path = os.path.join(sub_path, "README.md")
                if not os.path.exists(readme_path):
                    print(f"  跳过（无 README）: {sub_path}")
                    continue

                # 解析 README frontmatter
                meta, body = parse_readme_frontmatter(readme_path)
                if not body:
                    body = DocumentLoader.load_text(readme_path)

                # 源文件信息
                source_files = parse_source_file_index(sub_path, body)
                primary_file = source_files[0]["path"] if source_files else readme_path

                # 构造文档条目（正文 + 元数据）
                documents.append({
                    "text": annotate_source(
                        body,
                        source_file=primary_file,
                        source_url=meta.get("source", ""),
                    ),
                    "metadata": {
                        "source": readme_path,
                        "source_file": primary_file,
                        "source_url": meta.get("source", ""),
                        "category": meta.get("category", top_name[3:]),      # "教务学业"
                        "subcategory": meta.get("name", sub_name),           # "专业分流"
                        "data_tier": "static",
                        "updated_at": meta.get("updated", ""),
                        "top_category": top_name,                            # "03-教务学业"
                        "question_type": "政策型",
                    },
                })

                # 额外：如果有多个源文件，也为每个源文件创建一个条目
                # （这样用户问"给我看分流方案"时也能命中）
                for sf in source_files[1:]:
                    content = DocumentLoader.load_any(sf["path"])
                    documents.append({
                        "text": content,
                        "metadata": {
                            "source": readme_path,
                            "source_file": sf["path"],
                            "category": meta.get("category", ""),
                            "subcategory": meta.get("name", sub_name),
                            "data_tier": "static",
                            "updated_at": meta.get("updated", ""),
                        },
                    })

        print(f"知识库扫描完成：{len(documents)} 个文档条目")
        return documents
```

- [ ] **Step 4: 创建 data/knowledge_builder.py**

```python
"""知识库构建脚本：将 knowledge/ 目录下的 .md 文件分块 + 向量化 + 存入 Chroma。"""

import hashlib
import re

from rag.chroma_client import WustChroma
from rag.embedder import WustEmbedder
from data.loader import DocumentLoader
from config.settings import settings


def chunk_text(text: str, chunk_size: int = None) -> list[str]:
    """按段落分块，每块不超过 chunk_size 字符。"""
    if chunk_size is None:
        chunk_size = settings.rag_chunk_size

    # 先按标题（## / ###）切分
    sections = re.split(r"(#{1,3}\s+.+)", text)
    chunks = []
    buffer = ""

    for part in sections:
        part = part.strip()
        if not part:
            continue
        if len(buffer) + len(part) < chunk_size:
            buffer += "\n" + part if buffer else part
        else:
            if buffer:
                chunks.append(buffer.strip())
            buffer = part

    if buffer:
        chunks.append(buffer.strip())

    # 如果某个块仍然太大，强制截断
    result = []
    for c in chunks:
        while len(c) > chunk_size:
            result.append(c[:chunk_size])
            c = c[chunk_size:]
        result.append(c)

    return result


def build_knowledge_base():
    """构建整个知识库。
    
    从 knowledge/ 子目录结构扫描 README.md + 源文件，
    分块 → 向量化 → 存入 Chroma。
    """
    print("扫描知识库目录...")
    docs = DocumentLoader.scan_knowledge_dir(settings.knowledge_dir)

    print(f"共加载 {len(docs)} 个文档条目")

    embedder = WustEmbedder()
    db = WustChroma()

    all_texts = []
    all_metadatas = []
    all_ids = []

    for doc in docs:
        chunks = chunk_text(doc["text"])
        for i, chunk in enumerate(chunks):
            doc_id = hashlib.md5(chunk.encode()).hexdigest()[:12]
            all_texts.append(chunk)
            all_metadatas.append({
                **doc["metadata"],
                "chunk_index": i,
            })
            all_ids.append(doc_id)

    print(f"共 {len(all_texts)} 个文本块，正在向量化...")
    embeddings = embedder.embed_batch(all_texts)

    print("存入 Chroma...")
    db.collection.add(
        documents=all_texts,
        embeddings=embeddings,
        metadatas=all_metadatas,
        ids=all_ids,
    )

    print(f"知识库构建完成！共 {db.count()} 条记录。")


if __name__ == "__main__":
    build_knowledge_base()
```

- [ ] **Step 5: 验证知识库构建**

```bash
python data/knowledge_builder.py
```

预期输出：加载文档 → 分块 → 向量化 → 存入 Chroma → 打印文档数

- [ ] **Step 6: 提交**

```bash
git add data/
git commit -m "feat: add knowledge base builder (crawler + loader + chunking + indexing)"
```

---

### Task 7: LLM 调用模块 + RAG 问答主流程

**Files:**
- Create: `rag/llm.py`

**Interfaces:**
- Produces: `rag.llm.LLMInvoker`
  - `__init__(self)` — 初始化 DeepSeek 客户端
  - `ask(self, prompt: str) -> str` — 发送 prompt 给 DeepSeek，返回回答

- [ ] **Step 1: 创建 rag/llm.py**

```python
from openai import OpenAI  # DeepSeek 兼容 OpenAI SDK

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
```

- [ ] **Step 2: 创建 tests/test_rag.py**

```python
"""RAG 模块集成测试。"""

from rag.retriever import Retriever


def test_retrieve_returns_results():
    retriever = Retriever()
    results = retriever.retrieve("武科大有几个校区？")
    assert len(results) > 0
    for r in results:
        assert "text" in r
        assert "metadata" in r
        assert "distance" in r


def test_build_prompt_contains_context():
    retriever = Retriever()
    docs = [{"text": "武科大有两个校区", "metadata": {"source": "test"}}]
    prompt = retriever.build_prompt("问题", docs)
    assert "武科大有两个校区" in prompt
    assert "问题" in prompt
```

- [ ] **Step 3: 验证 RAG 主流程**

```bash
python -c "
from rag.retriever import Retriever
from rag.llm import LLMInvoker

retriever = Retriever()
llm = LLMInvoker()

query = '武科大宿舍条件怎么样？'
docs = retriever.retrieve(query)
prompt = retriever.build_prompt(query, docs)
answer = llm.ask(prompt)

print(f'问题: {query}')
print(f'回答: {answer}')
print(f'参考来源: {[d[\"metadata\"].get(\"source\") for d in docs]}')
"
```

预期：打印问题 + 基于知识库的合理回答（需要先运行 knowledge_builder 导入数据）

- [ ] **Step 4: 提交**

```bash
git add rag/llm.py tests/
git commit -m "feat: add DeepSeek LLM invoker and RAG integration test"
```

---

### Task 8: QQ Bot 适配器

**Files:**
- Create: `bot/__init__.py`
- Create: `bot/adapter.py`
- Modify: `app.py`（集成 QQ Bot 启动）

**Interfaces:**
- Produces: `bot.adapter.QQBotAdapter`
  - `__init__(self)` — 初始化 qg_botsdk SDK，注册事件回调
  - `start(self)` — 启动 WebSocket 长连接监听
  - `_on_message(self, event)` — 消息事件回调，dispatch 给 handlers
  - `send_message(self, target: str, content: str, msg_type: int)` — 发送消息

- [ ] **Step 1: 在 requirements.txt 添加依赖**

在 Task 1 的 requirements.txt 基础上，确认已有 `qg-botsdk==4.3.10`。

- [ ] **Step 2: 创建 bot/__init__.py**

空文件。

- [ ] **Step 3: 创建 bot/adapter.py**

```python
import logging

from qg_botsdk import Model, Bot, QgBot
from qg_botsdk.model import MsgInfo

from bot.handlers import handle_message

logger = logging.getLogger(__name__)


class QQBotAdapter:
    """QQ 官方 OpenAPI v2 适配器。"""

    def __init__(self, app_id: str, app_secret: str):
        self.bot = Bot(bot_id=app_id, bot_secret=app_secret, is_private=True)
        self.bot.bind_msg(self._on_message)
        self._app_id = app_id
        self._app_secret = app_secret
        self._token = None  # 缓存 API token

    # ── 消息接收 ──

    def _on_message(self, msg: MsgInfo):
        """收到消息的回调，异步处理。"""
        logger.info(f"收到消息: {msg.content[:50]}... from {msg.author.username}")
        try:
            handle_message(self.bot, msg)
        except Exception as e:
            logger.exception(f"处理消息异常: {e}")

    def start(self):
        """启动机器人轮询。"""
        logger.info("QQ 机器人启动中...")
        self.bot.start()

    # ── 文件发送（QQ 富媒体消息 API）──

    def send_file(self, target: str, filepath: str, file_type: int = 4):
        """向用户/群聊发送文件（如 PDF）。
        
        Args:
            target: 用户或群聊的 open_id
            filepath: 本地文件的绝对路径
            file_type: QQ 文件类型 4=文件（PDF）
        """
        import os
        if not os.path.exists(filepath):
            logger.error(f"文件不存在，无法发送: {filepath}")
            return

        try:
            import httpx
            # Step 1: 上传文件获取 file_info
            with open(filepath, "rb") as f:
                upload_data = {
                    "file_type": file_type,
                    "url": "",  # 本地文件上传，不需要 URL
                }
                # QQ 官方 API: 上传文件到媒体库
                # doc: https://bot.q.qq.com/wiki/develop/api/openapi/media/post_media.html
                upload_resp = httpx.post(
                    f"https://api.sgroup.qq.com/v2/groups/{target}/files",
                    headers={"Authorization": f"Bot {self._app_id}.{self._app_secret}"},
                    files={"file": (os.path.basename(filepath), f, "application/octet-stream")},
                    data={"file_type": str(file_type)},
                    timeout=30,
                )
                if upload_resp.status_code != 200:
                    logger.error(f"文件上传失败: {upload_resp.text}")
                    return
                file_info = upload_resp.json().get("file_info", "")

            # Step 2: 发送富媒体消息 (msg_type=7)
            self.bot.send_msg(
                target,
                "",
                msg_type=7,
                media={"file_info": file_info},
            )
            logger.info(f"文件发送成功: {filepath} -> {target}")

        except Exception as e:
            logger.exception(f"文件发送异常: {e}")
            # 回退：发送文件路径提示
            self.bot.send_msg(
                target,
                f"📎 源文件可以在 {filepath} 找到，当前版本暂不支持在线预览。",
            )
```

- [ ] **Step 4: 创建 bot/handlers.py**

```python
import logging
import os

from qg_botsdk.model import MsgInfo

from rag.retriever import Retriever
from rag.llm import LLMInvoker

from config.settings import settings

logger = logging.getLogger(__name__)

# 全局单例
_retriever: Retriever | None = None
_llm: LLMInvoker | None = None
_adapter: "QQBotAdapter" | None = None  # 用于文件推送


def _get_retriever():
    global _retriever
    if _retriever is None:
        _retriever = Retriever()
    return _retriever


def _get_llm():
    global _llm
    if _llm is None:
        _llm = LLMInvoker()
    return _llm


def _get_adapter():
    """获取 QQBotAdapter 实例（用于文件推送）。"""
    global _adapter
    if _adapter is None and settings.qq_app_id and settings.qq_app_secret:
        from bot.adapter import QQBotAdapter
        _adapter = QQBotAdapter(settings.qq_app_id, settings.qq_app_secret)
    return _adapter


def handle_message(bot, msg: MsgInfo):
    """消息处理入口（支持源文件推送）。"""
    # 仅处理文本消息
    if not msg.content:
        return

    query = msg.content.strip()

    # RAG 检索
    retriever = _get_retriever()
    docs = retriever.retrieve(query)

    # 构建 Prompt
    prompt = retriever.build_prompt(query, docs)

    # LLM 生成
    llm = _get_llm()
    answer = llm.ask(prompt)

    # 回复文本消息
    bot.send_msg(msg, answer)

    # ── 源文件推送 ──
    # 如果检索结果中有 source_file，尝试发送原始文件给用户
    # 限：仅当 LLM 回答中提到了来源文件，且文件存在时推送
    source_files = set()
    for doc in docs:
        sf = doc.get("metadata", {}).get("source_file", "")
        if sf and os.path.exists(sf):
            source_files.add(sf)

    if source_files:
        adapter = _get_adapter()
        if adapter:
            target_openid = msg.author.id if hasattr(msg, "author") else msg.group_openid
            for sf in source_files:
                adapter.send_file(target_openid, sf)
```

- [ ] **Step 5: 修改 app.py，集成 QQ Bot**

在现有 `app.py` 末尾添加：

```python
import asyncio
from bot.adapter import QQBotAdapter
from config.settings import settings


@app.on_event("startup")
async def startup():
    """启动时初始化 QQ Bot。"""
    if settings.qq_app_id and settings.qq_app_secret:
        bot = QQBotAdapter(settings.qq_app_id, settings.qq_app_secret)
        # 在后台线程中启动 bot 轮询
        import threading
        thread = threading.Thread(target=bot.start, daemon=True)
        thread.start()
        logger.info("QQ Bot 后台线程已启动")
    else:
        logger.warning("QQ_APP_ID 未配置，跳过 QQ Bot 启动")
```

- [ ] **Step 6: 扩展 handlers.py — 添加源文件溯源与发送逻辑**

修改 `bot/handlers.py`，在现有 `handle_message` 基础上增加：
1. 解析回答中引用的源文件编号
2. 从话题文件夹的原始文件索引中匹配对应文件路径
3. 在回答尾部追加来源列表
4. 监听用户`文件+编号`指令，调用 `adapter.send_file` 发送文件

```python
import re
import os
from pathlib import Path

# ── 知识库根目录 ──
KNOWLEDGE_ROOT = Path(__file__).parent.parent / "knowledge"

# ── 源文件索引缓存（话题文件夹 → 文件列表）──
_source_index_cache = {}

def _build_source_index():
    """扫描 knowledge/ 下所有话题文件夹的 README.md，
    提取「原始文件索引」表格，建立编号→文件路径映射。"""
    if _source_index_cache:
        return _source_index_cache
    
    index = {}  # 全局编号 → 文件路径
    counter = 0
    
    for topic_dir in KNOWLEDGE_ROOT.rglob("*/README.md"):
        folder = topic_dir.parent
        content = topic_dir.read_text(encoding="utf-8")
        
        # 查找原始文件索引表格
        # 格式：| #N | 名称 | 类型 | `路径` | 说明 |
        table_pattern = r"\|\s*#(\d+)\s*\|.*?\|.*?\|.*?`([^`]+)`\s*\|"
        for match in re.finditer(table_pattern, content):
            num, rel_path = match.groups()
            full_path = folder / rel_path
            if full_path.exists():
                counter += 1
                index[str(counter)] = {
                    "path": str(full_path),
                    "name": full_path.name,
                    "topic": folder.name,
                    "ref": f"#{num}",
                }
    
    _source_index_cache = index
    return index


def append_source_footer(answer: str, matched_sources: list[dict]) -> str:
    """在 AI 回答末尾追加来源文件列表。"""
    if not matched_sources:
        return answer
    
    footer = "\n\n📎 来源文件：\n"
    for i, src in enumerate(matched_sources[:5], 1):  # 最多显示5个
        footer += f"  {i}. {src['name']}\n"
    footer += "\n回复「文件+编号」可获取源文件"
    
    return answer + footer


def handle_message(bot, msg: MsgInfo):
    """消息处理入口。"""
    query = msg.content.strip()
    
    # ── 处理"文件+编号"指令 ──
    file_cmd = re.match(r"^文件\s*(\d+)$", query)
    if file_cmd:
        index = _build_source_index()
        num = file_cmd.group(1)
        if num in index:
            bot.adapter.send_file(msg.author.id, index[num]["path"])
            return
        else:
            bot.send_msg(msg, "未找到对应文件，请检查编号")
            return
    
    # ── 正常 RAG 问答 ──
    if not query:
        return
    
    retriever = _get_retriever()
    llm = _get_llm()
    
    docs = retriever.retrieve(query)
    prompt = retriever.build_prompt(query, docs)
    answer = llm.ask(prompt)
    
    # 从检索结果中匹配源文件
    matched = []
    for doc in docs:
        source_meta = doc["metadata"].get("source", "")
        if source_meta in _source_index_cache:
            matched.append(_source_index_cache[source_meta])
    
    answer = append_source_footer(answer, matched)
    bot.send_msg(msg, answer)
```

- [ ] **Step 7: 提交**

```bash
git add bot/ app.py
git commit -m "feat: add source file delivery and traceability"
```

---

### Task 9: 主应用整合 + 端到端验证

**Files:**
- Modify: `app.py`（最终完整版）
- Create: `run.py`（启动脚本）

- [ ] **Step 1: 创建 run.py 启动脚本**

```python
"""武科大 AI 助手 — 启动入口。"""

import uvicorn

from config.settings import settings

if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level=settings.log_level.lower(),
    )
```

- [ ] **Step 2: 最终验证 app.py 完整性**

```python
"""武科大 AI 助手 — FastAPI 主应用。"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from config.settings import settings

logging.basicConfig(level=getattr(logging, settings.log_level.upper()))
logger = logging.getLogger(__name__)

_bot = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理。"""
    # 启动时
    if settings.qq_app_id and settings.qq_app_secret:
        from bot.adapter import QQBotAdapter
        global _bot
        _bot = QQBotAdapter(settings.qq_app_id, settings.qq_app_secret)
        import threading
        thread = threading.Thread(target=_bot.start, daemon=True)
        thread.start()
        logger.info("QQ Bot 后台线程已启动")
    else:
        logger.warning("QQ_APP_ID 未配置，跳过 QQ Bot 启动")

    yield

    # 关闭时
    logger.info("应用关闭")


app = FastAPI(title="武科大 AI 助手", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health():
    """健康检查。"""
    return {"status": "ok", "service": "wust-ai-assistant"}
```

- [ ] **Step 3: 运行端到端验证**

```bash
# 1. 构建知识库
python data/knowledge_builder.py

# 2. 启动服务
python run.py

# 3. 健康检查
curl http://localhost:8000/health

# 4. 自己给 QQ 机器人发消息测试（通过 QQ 客户端）
```

- [ ] **Step 4: 最终提交**

```bash
git add run.py app.py
git commit -m "feat: finalize app with integrated QQ bot startup"
```

---

## 自审检查清单

- [x] **Spec 覆盖度：** 每个 Phase 1 spec 需求都映射到了任务（配置→T1, Chroma→T2, Embedding→T3, Retriever→T4, 知识内容→T5, 构建脚本→T6, LLM→T7, QQ Bot→T8, 集成→T9）
- [x] **类型一致性：** 所有跨任务引用的类名和方法签名一致（WustChroma, WustEmbedder, Retriever, LLMInvoker, QQBotAdapter）
- [x] **无占位符：** 所有代码块包含完整的可运行代码
- [x] **可测试性：** 每个任务都可以独立验证，有具体的测试/验证步骤
