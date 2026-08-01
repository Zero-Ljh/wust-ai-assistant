# 武科大 AI 助手改造设计文档（RAG 检索 + 对话连贯性重构）

- 日期：2026-08-01
- 状态：已确认（用户选择：全做，纯 LLM 路由，群级共享记忆 + 上下文标记）
- 范围：整个项目 4 个阶段（核心质量 → 连贯性 → 健壮性 → 工程化）

## 1. 背景与问题

项目功能已跑通（QQ 群/私聊/频道接入、LLM 文件路由、多轮对话、用户记忆、发图、发文件），但存在以下结构性问题：

**回答准确性受损：**
1. 文件索引摘要 = 文件第一段文字（如"学校简介-武汉科技大学"），路由 LLM 无法分辨文件差异
2. 长文件全文直接塞入 prompt（培养方案 19,895 字），关键数字被淹没
3. 回答无引用约束，LLM 可能编数字

**对话连贯性受损：**
4. 历史 messages 里存着带大段【参考信息】的巨型 user message，token 爆炸
5. 上下文无限增长，长聊必然撑爆 DeepSeek 输入上限
6. 群聊整个群共享一份记忆，bot 不知道是谁在说话

**工程问题：**
7. 双套检索系统并存：Chroma + BGE-M3（旧向量架构，死代码）vs LLM 路由（实际使用）
8. 每次启动加载 BGE-M3（分钟级），依赖 chromadb + sentence-transformers + torch
9. 每条消息 3 次串行 LLM 调用（话题检测 → 路由 → 回答），无重试无超时
10. adapter.py 访问 SDK 私有属性 `self.api._session._session.headers`，SDK 升级即碎
11. 会话在内存、用户记忆在 JSON 单文件：重启丢会话、多进程冲突
12. 零测试、无结构化日志、配置散落、文档过时

## 2. 目标与成功标准

| 目标 | 成功标准 |
|------|---------|
| 回答准确 | 20 个典型问题（保研/奖学金/转专业/培养方案/校园卡/医保/户口/竞赛/第二课堂/学籍预警等）回答中的数字和条件可溯源到参考文件；不编数字 |
| 对话连贯 | 50+ 轮长对话不撑爆上下文；重启后会话可恢复；群聊中 bot 能区分说话人 |
| 性能 | 单条消息 LLM 调用 3→2 次；prompt 输入有 token 预算上限；启动时间 < 10 秒（不再加载 BGE-M3） |
| 工程 | 死代码清零；pytest 覆盖核心逻辑；配置收敛；CLAUDE.md / README 与真实架构一致 |

**明确的非目标：**
- 不做流式输出（首字延迟优化，本期不引入，避免破坏拆条发送）
- 不做 Chroma/向量检索复活（已确认删掉）
- 不做云服务器部署（本设计只保证多进程可扩展的存储层，部署另立项目）

## 3. 架构决策

1. **检索架构**：纯 LLM 路由。删除 Chroma、BGE-M3、knowledge_builder、Retriever 类。
2. **会话存储**：SQLite（标准库 sqlite3，零依赖、单文件、多进程安全写），替代内存 session + JSON user_memory。
3. **消息组装**：动态组装 messages（system + 摘要 + 净化历史 + 当前回合），不再缓存完整 messages 数组。
4. **长文件**：分级加载（全文 / 摘要+章节索引 → LLM 点名读段）。
5. **群聊记忆**：群级共享（key = group_openid 不变）+ 消息带发送人昵称标记。
6. **话题检测**：与路由合并为一次 LLM 调用（输出 JSON），失败保底走独立检测。

## 4. 分阶段设计

### 阶段 1：检索质量（回答准确）

**1.1 索引升级** — [data/build_index.py](data/build_index.py)（L14-41 `extract_summary_from_file` 重写）
- 新增 `data/summarize_files.py`：离线批处理，对每个源文件调用 DeepSeek 生成结构化摘要 JSON：
  `{summary, keywords: [...], targets: "适用对象", length_chars, page_count}`
- 支持断点续跑（已生成的文件跳过，进度存 `data/summarize_progress.json`）
- `build_index.py` 输出扩展为：`{path, topic, category, summary, keywords, length_chars}`

**1.2 路由增强** — [rag/file_router.py](rag/file_router.py)（L66-107 `route()` 重写）
- 路由输出改 JSON 格式：`[{"path": "...", "reason": "..."}]`
- 严格校验：path 必须在索引中，否则丢弃该条；解析失败整体视为失败
- 失败重试：异常或解析失败 → 温度降到 0 重试 1 次
- 索引文本按 category 分组展示，每项只含：路径 + keywords + summary 前 60 字

**1.3 长文件分级加载** — [rag/retriever.py](rag/retriever.py)（L32-52 `LlmFileRetriever` 重写）、[rag/llm.py](rag/llm.py)、新增 [rag/file_loader.py](rag/file_loader.py)
- 阈值 `settings.long_file_threshold`（默认 8000 字符）
- 短文件：全文加载（现状不变）
- 长文件：`file_loader.build_section_index()` 按标题行切分章节（匹配 `^#{1,6} `、`^第[一二三四五六七八九十百\d]+[章节部分]`、`^[一二三四五六七八九十]+、`、`^\d+\.\d+`），路由后第一轮只给"摘要 + 章节清单"
- LLM 需要细读时输出 `[READ: 文件名#章节标题]` 标记 → handlers 解析 → `file_loader.get_section_content()` 读取该章节 → 补一轮回答
- 长文件场景因此最多 2 次回答调用，属于可接受的取舍

**1.4 引用约束** — [config/prompts/qa_prompt.py](config/prompts/qa_prompt.py) + [rag/llm.py](rag/llm.py) L47-54（_SYSTEM_HEAD 参考信息规则强化）
- 规则：回答中具体数字/条件（名额、分数、比例、期限）必须能在参考信息中找到；找不到就明说"文件里没写"
- 涉及政策细则的问答，回答末尾可附一行来源提示（如"（保研细则）"），不强制每句标注，不破坏闲聊感

**1.5 路由兜底** — [rag/file_router.py](rag/file_router.py)（新增 `_keyword_fallback()`）
- LLM 路由失败/空结果 → 关键词匹配降级：用查询词与索引 `keywords + topic` 做包含匹配
- 仍无结果 → 返回空列表，handlers 走"没找到相关文件"话术（现状已有）

### 阶段 2：对话连贯性

**2.1 消息净化存储** — [bot/session.py](bot/session.py)（Session 重构）、[bot/handlers.py](bot/handlers.py)（L133-157 `_process` 重写）
- `Session.messages`（完整 messages 数组缓存）废弃，改为：
  - `history: list[dict]` — 净化版，只存 `{role, content, sender, ts}`，content 不含【参考信息】块
  - `summary: str | None` — 早期对话的滚动摘要
  - `context_docs: list[dict]` — 当前话题参考（保留）
- 每次请求动态组装 messages：`[system(+用户画像)] + [滚动摘要] + history 最近 N 轮 + [当前回合: 参考信息+问题]`
- 收益：参考信息不进历史；话题切换自动丢弃旧参考；token 大幅下降

**2.2 上下文预算管理** — [bot/session.py](bot/session.py)（新增 `build_messages()`）、[config/settings.py](config/settings.py)
- 新增配置 `settings.max_context_chars`（默认 8000 字符 ≈ 输入预算，可调）
- 组装时从最近消息往回累加，超出预算的最旧部分触发滚动摘要（LLM 压缩，缓存到 `Session.summary`，仅在累计新增消息再次超限时重摘要）
- 摘要 prompt：`将以下对话压缩成 200 字以内要点（人物、话题、决定、尚未回答的问题）`

**2.3 话题切换压缩** — [bot/handlers.py](bot/handlers.py)（`_detect_topic_shift` 附近重构）
- 话题检测判为"新话题"时：把旧话题 history 压缩成摘要存入 `Session.summary`，替换保留全量历史的做法
- 保留最近 2 轮原文防止衔接生硬（连贯性兜底）

**2.4 群聊上下文标记** — [bot/adapter.py](bot/adapter.py)（L285-303 `on_group_msg`）、[bot/handlers.py](bot/handlers.py)
- 群消息取发送人昵称（`data.author.member_name`，缺省回退 `member_openid` 前 6 位）
- 消息入库前加前缀：`[张三] 保研要什么条件？`
- user memory 注入时标注群内成员信息："# 群里同学信息：张三-计算机专业"
- 私聊/频道不加前缀

**2.5 会话与记忆持久化** — 新增 [data/storage.py](data/storage.py)、重构 [bot/session.py](bot/session.py)、[bot/user_memory.py](bot/user_memory.py)
- SQLite 单文件 `session_data/wust.db`，表：
  - `sessions(user_key PK, summary TEXT, history TEXT(JSON), context_docs TEXT(JSON), updated_at)`
  - `user_memory(user_key PK, info TEXT(JSON))`
- 写时机：每轮对话结束写一次（低频，无锁竞争问题）；启动时全量加载进内存缓存
- TTL：session 保留 7 天，过期惰性清理
- `UserMemory` 接口不变（get/update/add_topic/extract_from_message/to_prompt），底层换 SQLite
- 兼容迁移：首次启动将旧 `session_data/user_memory.json` 导入 SQLite 后不再使用

### 阶段 3：运行时健壮性

**3.1 LLM 封装升级** — [rag/llm.py](rag/llm.py)
- `ask_messages()` 加 `timeout=60`、`max_tokens` 提为可配（默认 2048）
- 重试：指数退避（1s/2s/4s，最多 3 次），仅对可重试错误（超时、HTTP 429、5xx）
- 错误分类：`LLMTimeoutError` / `LLMRateLimitError` / `LLMAPIError`
- handlers 对不可重试错误返回兜底话术（现状已有文案）

**3.2 话题检测合并路由** — [rag/file_router.py](rag/file_router.py) + [bot/handlers.py](bot/handlers.py)（`_detect_topic_shift` L53-87 与路由合并）
- 路由 LLM 输出扩展为 JSON：`{is_followup: bool, files: [{path, reason}]}`
- `is_followup=true`（同话题延续/闲聊）→ 不重新路由，复用 `session.context_docs`，直接回答（省一次调用）
- 合并调用失败 → 保底：独立话题检测（现有逻辑保留作降级）+ 独立路由
- 单条消息 LLM 调用：3 → 2（新话题）或 3 → 1（延续话题）

**3.3 发送层重构** — [bot/adapter.py](bot/adapter.py)（`_ReplyHelper` L17-243 拆分）
- 拆出 [bot/qq_sender.py](bot/qq_sender.py)：`QqSender` 类（send_text / send_image / send_file / send_split），独立于事件绑定
- 文件上传独立封装（保留 raw HTTP 方案，因 SDK 4.3 不支持传文件名，但收敛为一个函数 + 完整注释，不再散布在回复类中）
- 去掉 `_first` hack：统一主动发送 API（`send_qq_dm` / `send_group_msg`），不再依赖 `data.reply()` 状态
- 发送限速：全局最小间隔 0.5s，防 QQ 风控

**3.4 图片搜索加固** — [bot/image_search.py](bot/image_search.py)
- 内存缓存：`{query: (urls, ts)}`，TTL 1 小时
- 搜狗失败增加 Bing 图片兜底（国内可访问，现 DDG 备用保留）
- 失败话术已有

### 阶段 4：工程化与清理

**4.1 删死代码**（git rm）
- `rag/chroma_client.py`、`rag/embedder.py`、`data/knowledge_builder.py`、`rag/retriever.py` 的 `Retriever` 类、`chroma_data/`
- requirements.txt 删 `chromadb`、`sentence-transformers`（连带 torch 消失）
- 启动时间从分钟级降到秒级

**4.2 配置收敛** — [config/settings.py](config/settings.py)
- 删：`rag_top_k`、`rag_chunk_size`、`chroma_persist_dir`、`chroma_collection_name`
- 增：`long_file_threshold`、`max_context_chars`、`llm_timeout`、`llm_max_retries`、`image_cache_ttl`、`send_interval`
- [.env.example](.env.example) 同步

**4.3 测试** — 新增 `tests/`（pytest）
- 单测：`_split_text`、`_safe_resolve_path`、路由 JSON 解析、章节切分、预算裁剪、消息净化、SQLite storage 读写迁移
- 集成：mock LLM client 跑通 `MessageHandler._process` 全流程（新话题/延续话题/长文件 `[READ:]`/群聊标记/路由失败兜底）
- 测试不依赖真实 API key

**4.4 日志** — [app.py](app.py)（L11 logging 配置改造）
- 每条消息生成短请求 ID（`req-abc123`），贯穿该轮所有日志
- RotatingFileHandler → `log/app.log`（保留 7 个 5MB 备份）+ 控制台

**4.5 文档同步**
- [CLAUDE.md](CLAUDE.md)：技术栈改"纯 LLM 路由"、目录结构更新
- [README.md](README.md)：架构图、环境变量表、路由图更新
- [LEARNING_NOTE.md](LEARNING_NOTE.md) 视需要补充

## 5. 执行顺序与依赖

```
阶段 1（检索质量）───┐
阶段 2（连贯性）─────┼──→ 阶段 3（健壮性）──→ 阶段 4（工程化）
                     │      依赖：3.2 需要 2.1 的净化存储
                     │      3.3 独立；3.4 独立
                     └──→ 4.1 需确认 1.3 不再引用旧检索器（本就无引用，可随时删）
```

推荐顺序：1 → 2 → 3 → 4。每阶段结束：跑测试、写 learnings 文件（CLAUDE.md 工作流约定）。

## 6. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 合并话题检测+路由降低各自质量 | 合并失败自动降级为独立两调用（保底路径完整保留） |
| 长文件 `[READ:]` 增加一轮调用成本 | 仅命中长文件才发生；短文件完全不受影响 |
| SQLite 迁移丢数据 | 启动时备份旧 JSON；迁移失败则跳过继续用内存模式 |
| 群聊昵称字段缺失 | 回退 member_openid 前 6 位，不阻塞流程 |
| 大改导致人设语气漂移 | system prompt 全部保留原样，只加约束不改风格；验收含语气抽查 |

## 7. 验收清单

- [ ] 20 个典型问题的回答数字可溯源、无编造
- [ ] 50 轮模拟长对话正常、token 有界
- [ ] 重启后会话/记忆恢复
- [ ] 群聊消息带 `[昵称]` 标记
- [ ] 单条消息 LLM 调用 ≤ 2 次（延续话题 1 次）
- [ ] 启动时间 < 10 秒
- [ ] pytest 全绿；死代码目录清零；CLAUDE.md/README 与代码一致
