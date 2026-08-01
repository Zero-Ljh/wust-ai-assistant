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
