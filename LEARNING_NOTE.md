# 📓 武科大AI助手 — 开发学习笔记

> 记录每天学到的新概念、踩过的坑、自己的理解
> 开始日期：2026-07-20

---

## 目录

### Day 1 — 项目脚手架
- [FastAPI](#fastapi)
- [异步 Web 框架](#异步-web-框架)
- [pydantic-settings](#pydantic-settings)
- [requirements.txt 版本号](#版本号)

---

## Day 1 — 2026-07-20

### 项目脚手架
**是什么：** 一个项目的骨架和基础设施。就像盖房子先打地基，写代码先把目录结构、配置、依赖管理搭好
**Task 1 做的事：** 建了 requirements.txt、.env、config/settings.py、app.py
**为什么重要：** 后续所有模块（Chroma、Retriever、QQ Bot）都依赖这个地基

### .env 文件
**是什么：** 存放 API 密钥等敏感信息的环境变量文件
**为什么不写进代码：** 防止密钥泄露。.env 列入 .gitignore 不上传 GitHub
**写什么：** DEEPSEEK_API_KEY=xxx、QQ_APP_ID=xxx 这类敏感配置
**规则：** 占位符填 `your_xxx`，真实密钥只存在本地

### config/settings.py + .env 的配合
**工作流：**
.env（键值对） → settings.py（Python类） → 其他模块用 settings.xxx
**怎么读：** Settings 类继承 BaseSettings，自动匹配 .env 里的变量名
**好处：** 所有配置集中管理，换配置只改 .env 不改代码

### reload=True
**是什么：** uvicorn.run() 的一个参数
**作用：** 代码有改动时自动重启服务器，不用手动关了再开
**适合：** 开发阶段。上线后要关掉

### __init__.py
**是什么：** 一个空文件，告诉 Python "这个目录是一个包"
**为什么需要：** 没有它，`from config import settings` 会报错
**规则：** 每个有 Python 代码的目录都要放一个

### FastAPI
**是什么：** Python 的异步 Web 框架
**用来干什么：** 跑一个 HTTP 服务，让外部能访问到我们的程序
**类比：** 就像开了一家店，FastAPI 是店门，顾客（QQ服务器）敲门，我们开门回应
**笔记：**




### 异步 Web 框架
**是什么：** 服务端在等待外部响应时能同时处理其他请求
**和传统同步的区别：**
- 同步：接一个请求 → 处理完 → 接下一个
- 异步：接一个请求 → 边等边接下一个
**为什么 RAG 需要异步：** 调 DeepSeek API 要等 1-3 秒，异步可以同时服务多个学生
**笔记：**




### pydantic-settings
**是什么：** 从 `.env` 文件读配置的库
**解决了什么问题：** 不用每个文件都自己写 `os.getenv("KEY")`
**怎么用：** 定义类继承 BaseSettings → 自动匹配 .env 里的变量名
**笔记：**




### 版本号
**格式：** `包名==大版本.小版本.补丁版`
**为什么要写死版本号：** 保证不同时间不同人装出来的东西一样，代码不会崩
**三段含义：**
- 补丁版：修 bug
- 小版本：加功能但兼容
- 大版本：不兼容的大改
**笔记：**




### 其他学到的东西

#### 2026-07-20


---
