# QQ Bot 接入踩坑记录

> 武科大 AI 助手 — QQ 机器人适配器开发过程中遇到的问题和解决方案

## 1. WatchFiles 无限 reload 循环

**现象：** 启动后日志疯狂刷 `1 change detected`，进程不断重启。

**原因：** `uvicorn.run(reload=True)` 监听了整个项目目录，`chroma_data/`、`__pycache__/` 等生成文件触发重复 reload。

**解决：** 默认关闭 reload，通过 `RELOAD=1` 环境变量控制是否开启热重载。

```python
reload_enabled = os.getenv("RELOAD", "").lower() in ("1", "true", "yes")
uvicorn.run("app:app", host="0.0.0.0", port=8001, reload=reload_enabled, ...)
```

## 2. 端口 8000 被幽灵进程占用

**现象：** `[Errno 10048]` 端口绑定失败，进程退出。

**原因：** WSL 或系统残留进程占用了 8000 端口，`netstat` 能查到 PID 但 `taskkill` 提示找不到进程。

**解决：** 换到 8001 端口。用 `netstat -ano | findstr :8000` 查端口占用，`taskkill /F /PID <PID>` 杀进程。

## 3. Token 错误 (401)

**现象：** `HTTP API 调用错误[401]，Token错误`，`err_code: 40012002`。

**原因：** qg_botsdk 初始化 BOT 时把 AppSecret 传给了 `bot_token` 参数。群机器人需要用 `bot_secret` 参数认证（SDK 内部会去 `bots.qq.com/app/getAppAccessToken` 换取 token）。

**解决：** 
```python
# ❌ 错误
BOT(bot_id=app_id, bot_token=app_secret)

# ✅ 正确（群机器人）
BOT(bot_id=app_id, bot_secret=app_secret)
```

**区分：**
| 参数 | 用途 | 对应凭据 |
|------|------|---------|
| `bot_token` | 频道机器人 | BotToken（令牌） |
| `bot_secret` | 群机器人 | AppSecret（应用密钥） |

## 4. 私聊无响应

**现象：** 用户私聊机器人没反应。

**原因：** 只绑定了 `bind_group_msg()`（群消息）和 `bind_msg()`（频道消息），没处理 C2C（私聊）消息。

**解决：** 添加 `bind_friend_msg()` 回调处理 `Model.C2C_MESSAGE` 事件。

```python
@bot.bind_friend_msg()
async def on_private_msg(data: Model.C2C_MESSAGE):
    await handler.handle_private(content, user_openid, reply_func)
```

## 5. `'NoneType' object can't be awaited`

**现象：** 机器人启动后报错。

**原因：** `BOT.start(is_blocking=False)` 不是 async 函数，返回 None，不能用 `await`。

**解决：** 去掉 `await`，直接调用。

```python
# ❌ 错误
await self._bot.start(is_blocking=False)

# ✅ 正确
self._bot.start(is_blocking=False)
```

## 6. Chroma telemetry 警告

**现象：** `Failed to send telemetry event ClientStartEvent: capture() takes 1 positional argument but 3 were given`

**原因：** Chroma 的 PostHog 遥测与 Python 版本不兼容。

**解决：** 已配置 `ChromaSettings(anonymized_telemetry=False)` 关闭遥测，不影响功能。

## 7. qg_botsdk pkg_resources 警告

**现象：** `UserWarning: pkg_resources is deprecated as an API`

**原因：** qg_botsdk 4.3.10 使用了已弃用的 `pkg_resources`。

**解决：** 不影响功能，等 SDK 版本更新修复。

## 8. BGE-M3 模型加载时间

**现象：** 首次启动需要 10-30 秒加载模型。

**原因：** BGE-M3 模型约 2GB，加载到内存需要时间。

**解决：** 第二次启动会从缓存加载（`Loading weights: 100% | 391/391` 速度很快）。
