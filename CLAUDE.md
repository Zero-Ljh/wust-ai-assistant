# 武科大 AI 助手

## 项目概述
武科大 AI 助手是一个面向武汉科技大学师生的智能问答机器人，通过 QQ 群/私聊提供服务。采用 RAG（检索增强生成）架构，后端 Python FastAPI，向量数据库 Chroma，嵌入模型 BGE-M3，大模型 DeepSeek V4 Flash API，QQ 机器人基于官方 OpenAPI v2。

## 目录结构
```
wust助手/
├── knowledge/          ← 知识库（36+ 话题文件夹，每话题含 README.md + 源文件）
│   ├── 01-学校概况/
│   ├── 02-招生入学/
│   ├── 03-教务学业/
│   ├── 04-校园生活/
│   ├── 05-学院信息/
│   ├── 06-培养方案与课程/
│   └── 07-就业与发展/
├── data/raw/           ← 一手原始数据（爬取文件、PDF、解压资料）
├── docs/               ← 设计文档和实现计划
├── .ai-workflow/       ← Praxis 工作流（ideas/ plans/ learnings/）
├── .praxis/            ← Praxis skill 文件
├── .ai-skills/         ← AI-research-SKILLs 技能库
└── 项目根目录/
    ├── bot/            ← QQ 机器人适配器
    ├── rag/            ← RAG 核心管道
    ├── data/           ← 数据处理脚本
    └── config/         ← 配置文件
```

## 工作流约定
1. 开始新功能前，先搜索 `.ai-workflow/learnings/` 中的历史经验
2. 计划文件标注文件路径和行号范围
3. 提交信息格式：`type: 简短描述`（如 `feat: add Chroma vector DB wrapper`）
4. 每完成一个 Task 或阶段，写一份 learnings 文件
5. 所有 API 密钥存 `.env`，不提交

## 技术栈
- Python 3.10+, FastAPI, Chroma, BGE-M3 (sentence-transformers)
- DeepSeek V4 Flash API, qg_botsdk (QQ Official API v2)
- 不使用任何需要付费授权的库
