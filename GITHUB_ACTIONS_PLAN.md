# GitHub Actions 云端定时推送改造方案

## 1. 背景与现状

- **当前方案**：通过本机 macOS `launchd`（`~/Library/LaunchAgents/<your-job>.plist`）在每周一 `10:00` 执行本地 `send_trending.py`，调用本机 `lark-cli` 以应用机器人身份将早报卡片推送至目标飞书群（通过环境变量 `FEISHU_CHAT_ID` 指定）。
- **主要局限**：依赖本机处于开机状态；如果周一上午电脑休眠或关机，推送会延迟或错过。
- **改造目标**：将定时执行迁移至 GitHub Actions 云端托管，每周一北京时间 `10:00` 准时推送，同时保留本地 `lark-cli` 调试能力。

---

## 2. 飞书发送方案选型

GitHub Actions 运行环境没有本机 `lark-cli` 登录态，需要将消息发送逻辑改为纯 HTTP 请求（Python 标准库 `urllib.request` 即可，继续保持零第三方依赖）：

| 方案 | 原理 | 优点 | 缺点 |
| --- | --- | --- | --- |
| **方案 A：复用飞书自建应用 API（推荐）** | 使用当前 CLI 所在应用的 `App ID` + `App Secret` 换取 `tenant_access_token`，调用 `POST /open-apis/im/v1/messages` | 直接复用已入群的 CLI 机器人，无需在群里新加机器人；支持交互卡片且与现有一致 | 需在飞书开放平台后台查看并配置两个 Secret |
| **方案 B：群自定义机器人 Webhook** | 在目标群设置中添加「自定义机器人」获取 Webhook URL，直接 POST 卡片 JSON | 配置最简单，只需 1 个 Secret | 群内会多出一个自定义机器人，与现有 CLI 机器人分离 |

> 建议采用 **方案 A**，无缝衔接当前已在目标群聊中的机器人。

---

## 3. 具体改造步骤（方案 A）

### 步骤 1：在 `send_trending.py` 中增加开放平台 HTTP API 发送通道

保留现有 `lark-cli` 调用作为本地兜底，当检测到环境变量 `FEISHU_APP_ID` 和 `FEISHU_APP_SECRET` 时，直接通过 HTTP API 发送：

1. **获取 `tenant_access_token`**
   - 接口：`POST https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal`
   - 请求体：`{"app_id": "...", "app_secret": "..."}`
2. **发送交互卡片消息**
   - 接口：`POST https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id`（个人私聊时 `receive_id_type=open_id`）
   - 请求头：`Authorization: Bearer <tenant_access_token>`
   - 请求体：
     ```json
     {
       "receive_id": "oc_xxxxxxxxxxxxxxxx",
       "msg_type": "interactive",
       "content": "<json.dumps(card)>"
     }
     ```
3. **双模式切换逻辑**
   - 若 `FEISHU_APP_ID` 与 `FEISHU_APP_SECRET` 均非空：走飞书开放平台 HTTP API（用于 GitHub Actions）。
   - 否则：继续调用 `lark-cli im +messages-send --as bot`（用于本地运行与调试）。

### 步骤 2：新增 GitHub Actions 工作流

新增 `.github/workflows/weekly-digest.yml`：

- **定时触发**：`cron: '0 2 * * 1'`（UTC `02:00` = 北京时间每周一 `10:00`）。
- **手动触发**：开启 `workflow_dispatch`，方便随时在 GitHub 页面手动测试。
- **运行环境**：`ubuntu-latest` + `actions/setup-python@v5`（Python 3.11+），无需 `pip install` 任何依赖，直接执行 `python3 send_trending.py`。

示例配置：

```yaml
name: Feishu Weekly Digest

on:
  schedule:
    # UTC 02:00 every Monday = Beijing Time (UTC+8) 10:00
    - cron: "0 2 * * 1"
  workflow_dispatch:

jobs:
  send-digest:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Run weekly digest
        env:
          FEISHU_APP_ID: ${{ secrets.FEISHU_APP_ID }}
          FEISHU_APP_SECRET: ${{ secrets.FEISHU_APP_SECRET }}
          FEISHU_CHAT_ID: ${{ secrets.FEISHU_CHAT_ID }}
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
          OPENAI_BASE_URL: ${{ vars.OPENAI_BASE_URL }}
          OPENAI_MODEL: ${{ vars.OPENAI_MODEL }}
        run: python3 send_trending.py
```

### 步骤 3：配置 GitHub 仓库 Secrets / Variables

在 GitHub 仓库 `Settings -> Secrets and variables -> Actions` 中配置：

- **Secrets（必填）**：
  - `FEISHU_APP_ID`：飞书自建应用的 App ID
  - `FEISHU_APP_SECRET`：飞书自建应用的 App Secret
  - `FEISHU_CHAT_ID`：目标飞书群聊 ID（`oc_xxxxxxxxxxxxxxxx`）
- **Secrets / Variables（可选）**：
  - `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL`：用于 GitHub Trending 中文摘要

### 步骤 4：停用本机 `launchd` 任务（避免重复推送）

GitHub Actions 验证通过后，在本地执行以下操作停用本机定时任务：

```bash
launchctl unload ~/Library/LaunchAgents/<your-job>.plist
```

---

## 4. 验证清单

1. 提交并推送代码到 GitHub 后，在 Actions 页面手动触发一次 `Run workflow`。
2. 确认 Actions 日志无报错，且目标飞书群内正常收到 4 张卡片（Android Weekly、Kotlin Weekly、GitHub 每周热榜、HuggingFace 论文精选）。
3. 停用本机 `launchd` 定时任务，观察下周一北京时间 `10:00` 前后的云端自动触发情况（注：GitHub Actions 的 `schedule` 在整点高峰期通常有几分钟到十几分钟的排队延迟，属于正常现象）。
