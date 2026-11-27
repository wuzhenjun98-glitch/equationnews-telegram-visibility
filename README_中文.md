# EquationNews → Telegram（零服务器版）

本项目使用 GitHub Actions 定时轮询 EquationNews 的 15 个频道，并把新快讯发送到你的 Telegram 私聊。
不需要自购服务器；公开 GitHub 仓库的标准 GitHub-hosted runner 使用量免费。计划任务最短间隔为 5 分钟，因此不是毫秒级实时推送。

## 1. 创建 Telegram Bot

1. 在 Telegram 搜索官方账号 `@BotFather`，核对账号为 Telegram 官方认证账号。
2. 发送 `/newbot`。
3. 设置显示名称，例如 `My Crypto News Alert`。
4. 设置用户名，必须以 `bot` 结尾，例如 `my_eqn_alert_bot`。
5. BotFather 会返回一串 Token。把它当作密码保管，不要发给任何人，也不要提交到 GitHub 文件。

## 2. 启动 Bot 并取得 chat_id

1. 打开 BotFather 返回的 `t.me/...` 链接。
2. 点击 Start，或给 Bot 发送 `/start`。
3. 在浏览器地址栏打开下面的地址（把 TOKEN 替换成你的 Token；不要把含 Token 的地址截图或分享）：

   `https://api.telegram.org/botTOKEN/getUpdates`

4. 在返回 JSON 中找到 `message` → `chat` → `id`，这就是 `TG_CHAT_ID`。
5. 如果结果为空，先回 Telegram 再给 Bot 发一条普通消息，然后重新打开 getUpdates。

## 3. 创建 GitHub 仓库

1. 登录 GitHub，创建一个新仓库，例如 `equationnews-telegram`。
2. 为了避免 GitHub-hosted runner 的私有仓库免费额度限制，建议选择 **Public**。代码不包含任何密钥；密钥只放 GitHub Secrets。
3. 将压缩包中的文件上传到仓库，保持目录结构：
   - `monitor.py`
   - `requirements.txt`
   - `.github/workflows/monitor.yml`
4. 在仓库 Settings → Secrets and variables → Actions → New repository secret 添加：
   - `TG_BOT_TOKEN`：BotFather 给你的 Token
   - `TG_CHAT_ID`：上一步得到的 chat id

## 4. 启用并测试

1. 打开仓库 Actions 页面，确认允许 Actions 运行。
2. 选择 `EquationNews Telegram Monitor` → Run workflow，手动运行一次。
3. 第一次运行只建立最近新闻编号基线，不会把历史快讯刷屏。
4. 再手动运行一次；若有新快讯，会发送到 Telegram。之后按约每 5 分钟轮询。
5. 如果失败，打开该次 workflow 的日志查看错误；不要把包含 Token 的日志或 URL 分享出去。

## 5. 监控范围和限制

- 轮询频道：main、tradfi、binance、korea、pricechange、oi、major、tier2、tier3、alpha、cz、elon、earn、hl、tfmoves。
- 每个频道每轮取最新 50 条；使用新闻编号去重。
- AI summary / overview 有则附上；没有则省略。
- 级别标签采用关键词规则，并非真正的模型判断。
- GitHub Actions 的计划触发可能延迟，最短计划间隔 5 分钟；不保证精确时间。
- 此零服务器版本只用 REST 轮询全频道；不运行常驻 WebSocket。若以后需要秒级主频道推送及更稳定的 24/7 运行，再迁移到 VPS。
- 首次启动建立基线，不推送历史消息。GitHub 仓库的 `state.json` 保存去重编号，不含 Telegram Token。

## 6. 安全

- 绝不要把 `TG_BOT_TOKEN` 写进 Python、YAML 或 README。
- 如果 Token 泄露，在 BotFather 中使用 `/revoke` 撤销并生成新 Token，然后更新 GitHub Secret。
- 不要把机器人加入不必要的群组；私聊是最简单的配置。
