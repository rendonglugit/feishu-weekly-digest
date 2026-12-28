# Feishu Weekly Digest

每周技术早报自动推送脚本（Python 3 标准库实现，零第三方依赖），每周一自动抓取并发送独立主题卡片到飞书：

- **Android Weekly**：自动抓取最新一期，按原生分类整理并附带简介（过滤赞助/广告链接）
- **Kotlin Weekly**：自动抓取最新一期（需网络可达 `mailchi.mp`）
- **GitHub Trending (Weekly)**：筛选 Android / Kotlin 与 AI / LLM 方向周榜，支持可选 `OPENAI_API_KEY` 中文摘要
- **HuggingFace Daily Papers**：抓取 AI 热门论文精选（支持 `hf-mirror.com` 自动回退）

---

## 方式一：GitHub Actions 云端定时推送（推荐）

不依赖本地电脑开机或登录态，由 [weekly-digest.yml](.github/workflows/weekly-digest.yml) 在每周一北京时间 `09:47`（UTC `01:47`，避开整点高峰）自动运行，也支持在 Actions 页面手动触发。

### 1. 配置仓库 Secrets / Variables

在 GitHub 仓库的 `Settings -> Secrets and variables -> Actions` 中添加：

- **Secrets（必填）**：
  - `FEISHU_APP_ID`：飞书自建应用的 App ID
  - `FEISHU_APP_SECRET`：飞书自建应用的 App Secret
  - `FEISHU_CHAT_ID`：目标飞书群聊 ID（`oc_xxxxxxxxxxxxxxxx`）
- **Secrets / Variables（可选）**：
  - `OPENAI_API_KEY`（Secret）：用于生成 GitHub 项目的中文摘要
  - `OPENAI_BASE_URL` / `OPENAI_MODEL`（Variables）：自定义 OpenAI 兼容接口地址与模型

### 2. 手动验证

推送代码后，进入 GitHub 仓库 `Actions -> Feishu Weekly Digest -> Run workflow` 手动运行一次，确认目标群正常收到卡片即可。

---

## 方式二：本地运行与调试

### 1. 前置条件

- **群聊 / 私聊目标**：设置 `FEISHU_CHAT_ID`（推荐，优先于 `FEISHU_USER_ID`）或 `FEISHU_USER_ID`。
- **发送通道**：
  - **OpenAPI 模式**：设置 `FEISHU_APP_ID` 和 `FEISHU_APP_SECRET`，直接调用飞书开放平台 HTTP API。
  - **CLI 模式（默认兜底）**：未设置上述凭证时，自动调用本机已登录的 [`lark-cli`](https://github.com/larksuite/lark-cli)（需机器人已加入目标群聊）。

### 2. 常用命令

```bash
export FEISHU_CHAT_ID="oc_xxxxxxxxxxxxxxxx"

# 默认自动模式（有 App ID/Secret 走 OpenAPI，否则走 lark-cli）
python3 send_trending.py

# 显式指定发送模式（auto / api / cli）
python3 send_trending.py --mode cli
python3 send_trending.py --mode api

# 仅抓取并构建卡片，不实际发送到飞书（用于本地调试）
python3 send_trending.py --dry-run
```

### 3. 环境变量说明

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `FEISHU_CHAT_ID` | 二选一 | 目标群聊 ID（`oc_xxx`，优先于 `FEISHU_USER_ID`） |
| `FEISHU_USER_ID` | 二选一 | 个人私聊 `open_id`（`ou_xxx`） |
| `FEISHU_APP_ID` | API 模式必填 | 飞书自建应用 App ID |
| `FEISHU_APP_SECRET` | API 模式必填 | 飞书自建应用 App Secret |
| `LARK_CLI_BIN` | 否 | `lark-cli` 路径，默认 `/opt/homebrew/bin/lark-cli` |
| `OPENAI_API_KEY` | 否 | 用于生成 GitHub 项目中文摘要 |
| `OPENAI_BASE_URL` | 否 | OpenAI 兼容接口地址 |
| `OPENAI_MODEL` | 否 | 摘要模型名称 |
