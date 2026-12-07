# Feishu Weekly Digest

基于 `lark-cli` 的每周技术早报推送脚本（Python 3 标准库实现，零第三方依赖），每周一自动抓取并发送独立主题卡片到飞书：

- **Android Weekly**：自动抓取最新一期，按原生分类整理并附带简介（过滤赞助/广告链接）
- **Kotlin Weekly**：自动抓取最新一期（需网络可达 `mailchi.mp`）
- **GitHub Trending (Weekly)**：筛选 Android / Kotlin 与 AI / LLM 方向周榜，支持可选 `OPENAI_API_KEY` 中文摘要
- **HuggingFace Daily Papers**：抓取 AI 热门论文精选（支持 `hf-mirror.com` 自动回退）

## 使用方法

1. 确保本机已安装并登录 [`lark-cli`](https://github.com/larksuite/lark-cli)。
2. 配置环境变量并运行：

```bash
export FEISHU_USER_ID="ou_xxxxxxxxxxxxxxxx"
python3 send_trending.py
```

可选环境变量：
- `LARK_CLI_BIN`：`lark-cli` 路径，默认 `/opt/homebrew/bin/lark-cli`
- `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL`：用于生成 GitHub 项目的中文摘要
