# 武科大 AI 助手 🎓

> 面向武汉科技大学师生的智能 QQ 机器人助手，在 QQ 上以学长「武小科」身份提供校园信息问答服务。

## 项目概述

采用 LLM 驱动架构（非传统向量检索），通过 QQ 官方 OpenAPI v2 接入 QQ 私聊与群聊。当学生提问时，系统在 **256 个知识文件** 中自动找到最相关的内容，由大模型以学长口吻自然回答。

### 核心能力

- **多文件路由** — LLM A 从 256 个知识文件中选出所有相关文件，内容供给 LLM B 综合回答
- **自然对话** — 有记忆的多轮对话，学生会话保持 30 分钟上下文
- **图片搜索** — 搜狗图片搜索 + QQ 发送，支持 `[IMAGE: 关键词]` 标记
- **文件发送** — 支持发送源文件（PDF/Word/TXT/MD），QQ 带原名
- **用户记忆** — 自动提取用户的专业、年级、名字，个性化对话

## 架构

```
┌─ 用户发消息 ──→ [QQ OpenAPI WebSocket] ──→ bot/adapter.py
                                                  │
                                                  ▼
                                          bot/handlers.py
                                          (消息处理 + 记忆)
                                              │
                          ┌───────────────────┼──────────────────┐
                          ▼                   ▼                    ▼
                   rag/file_router.py    bot/user_memory.py    bot/session.py
                   (LLM A: 256文件路由)   (用户画像提取)        (多轮会话管理)
                          │
                          ▼
                   rag/retriever.py
                   (读文件内容 + 拼Prompt)
                          │
                          ▼
                   rag/llm.py
                   (LLM B: DeepSeek V4 Flash)
                          │
                          ▼
                   bot/adapter.py
                   (_send_split 拆条回复 → [IMAGE]搜图 → [FILE]发文件)
```

### 双 LLM 设计

| 角色 | 模型 | 职责 | 温度 |
|------|------|------|------|
| **LLM A** (文件路由) | DeepSeek V4 Flash | 从 256 个文件索引中选相关文件 | 0.1 |
| **LLM B** (武小科) | DeepSeek V4 Flash | 以学长人设回答，支持 [IMAGE]/[FILE] 标记 | 0.8 |

### 知识库结构

```
knowledge/
├── 01-学校概况/          (学校简介、院系设置)
├── 02-招生入学/          (招生章程、录取政策、户口迁移)
├── 03-教务学业/          (保研推免、专业分流、奖助学金、转专业…)
├── 04-校园生活/          (图书馆、医疗、食堂、校园卡、联系方式)
├── 05-学院信息/          (各学院介绍)
├── 06-培养方案与课程/     (各专业培养方案、课程大纲、教学计划)
└── 07-就业与发展/        (就业指导、校企合作)
```

共 **256 个源文件**，涵盖 PDF、Word、TXT、MD 格式。

## 快速开始

```bash
# 1. 安装
pip install -r requirements.txt

# 2. 配置（复制 .env.example 填写）
cp .env.example .env
# 编辑 .env:
#   QQ_APP_ID=xxx
#   QQ_APP_SECRET=xxx
#   DEEPSEEK_API_KEY=xxx

# 3. 运行
python app.py
```

### 环境变量

| 变量 | 说明 | 必填 |
|------|------|------|
| `QQ_APP_ID` | QQ 开放平台机器人 AppID | ✅ |
| `QQ_APP_SECRET` | QQ 机器人 AppSecret | ✅ |
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | ✅ |
| `DEEPSEEK_API_BASE` | DeepSeek API 地址 | 默认 `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | 模型名 | 默认 `deepseek-chat` |
| `LOG_LEVEL` | 日志级别 | 默认 `INFO` |

### 开发模式

```bash
# 热重载
RELOAD=1 python app.py
# 或
uvicorn app:app --reload --port 8001 --reload-exclude chroma_data --reload-exclude data
```

## 功能详解

### 📎 文件路由与引用

```
用户：有没有计算机学院保研的文件？
              │
              ▼
LLM A（路由）：从256个文件索引中匹配到5个保研相关文件
              │
              ▼
LLM B（回答）：参考5个文件内容，以学长口吻解答
              │
              ▼
自动触发 [FILE] → 发送源文件到 QQ（优先计科院保研细则）
```

### 🖼️ 图片搜索

LLM B 可在回答时自动触发 `[IMAGE: 搜索关键词]`，系统会：
1. 搜狗图片搜索 → 2. SSRF 安全检查 → 3. 下载 → 4. Base64 上传 → 5. 发送到 QQ

### 💬 用户记忆

自动从对话中提取用户的：
- **名字** — "我叫张三" → 记住名字
- **专业** — "计科的" → 标记为计算机相关
- **年级** — "大二" → 标记年级

每次回复时注入到 System Prompt，实现个性化对话。

### 🔒 安全设计

- **SSRF 防护** — DNS 解析 → IP 白名单检查（阻断内网/回环/链路本地地址）
- **路径穿越防护** — `relative_to()` 验证文件路径在 `knowledge/` 内
- **文件类型白名单** — 仅允许 `.txt .md .pdf .docx .doc .png .jpg .gif`
- **消息去重处理** — `_first` 标记控制被动/主动回复

## 目录结构

```
wust助手/
├── app.py                 # FastAPI 入口 + 生命周期
├── bot/
│   ├── adapter.py         # QQ Bot 适配器（WebSocket 连接 + 消息收发）
│   ├── handlers.py        # 消息处理中枢（路由 → LLM → 回复）
│   ├── session.py         # 多轮会话管理（30 分钟 TTL）
│   ├── user_memory.py     # 用户画像记忆（JSON 持久化）
│   ├── image_search.py    # 图片搜索（搜狗 + DuckDuckGo 备选）
│   └── qq_emoji.py        # QQ 小黄脸映射表
├── rag/
│   ├── file_router.py     # LLM A：256 文件索引路由
│   ├── retriever.py       # 检索器（LLM 路由模式）
│   ├── llm.py             # LLM B：System Prompt + API 封装
│   ├── chroma_client.py   # Chroma 向量数据库客户端（保留兼容）
│   └── embedder.py        # BGE-M3 嵌入模型
├── config/
│   ├── settings.py        # Pydantic 配置（.env 加载）
│   └── prompts/           # Prompt 模板
├── data/
│   ├── build_index.py     # 文件索引生成器（扫描 knowledge/ 构建索引）
│   ├── loader.py          # 多格式文件读取（PDF/Word/TXT/MD）
│   ├── file_index.json    # 256 文件索引（含路径/主题/摘要）
│   ├── extract_all.py     # 压缩包批量提取
│   ├── organize_files.py  # 文件去重整理
│   ├── update_readmes.py  # README 索引表自动生成
│   └── raw/               # 一手原始数据
├── knowledge/             # 知识库（36+ 话题文件夹）
├── session_data/          # 运行时数据（用户记忆 JSON）
└── requirements.txt       # Python 依赖
```

## 依赖说明

| 包 | 用途 |
|-----|------|
| `qg-botsdk` | QQ 官方 OpenAPI v2 Python SDK |
| `fastapi + uvicorn` | Web 服务 + 生命周期管理 |
| `openai` | DeepSeek V4 Flash API 调用 |
| `httpx` | 图片下载 + QQ API 直调 |
| `chromadb` | 向量数据库（保留兼容） |
| `sentence-transformers` | BGE-M3 嵌入（保留兼容） |
| `PyMuPDF` | PDF 文件内容提取 |
| `python-dotenv` | .env 配置加载 |

## 路线图

- [x] QQ 私聊/群聊接入（qg_botsdk WebSocket）
- [x] 256 文件索引 + LLM 路由
- [x] 多文件综合参考回答
- [x] 多轮对话记忆
- [x] 用户画像记忆
- [x] 图片搜索与发送
- [x] 源文件发送
- [x] SSRF / 路径穿越安全防护
- [ ] 云服务器部署
- [ ] 多人并发处理优化
- [ ] 频道机器人接入
