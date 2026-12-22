#!/usr/bin/env python3
"""Fetch GitHub Trending repositories (Android & AI) and send a Feishu interactive card."""

from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

DEFAULT_CHAT_ID = os.environ.get("FEISHU_CHAT_ID", "")
DEFAULT_USER_ID = os.environ.get("FEISHU_USER_ID", "")
FEISHU_APP_ID = os.environ.get("FEISHU_APP_ID", "").strip()
FEISHU_APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "").strip()
LARK_CLI_BIN = os.environ.get("LARK_CLI_BIN", "/opt/homebrew/bin/lark-cli")
_TENANT_ACCESS_TOKEN = ""
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

AI_KEYWORDS = (
    "ai", "llm", "agent", "gpt", "rag", "transformer", "diffusion",
    "machine-learning", "deep-learning", "mcp", "claude", "gemini",
    "openai", "langchain", "ollama", "vllm", "inference", "embedding",
)

ANDROID_KEYWORDS = (
    "android", "kotlin", "jetpack", "compose", "gradle", "apk", "adb", "kmp",
)


@dataclass
class RepoItem:
    name: str
    url: str
    description: str
    language: str
    stars_today: str
    total_stars: str


def fetch_html(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def clean_text(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_trending(page_html: str) -> list[RepoItem]:
    articles = re.findall(r"<article class=\"Box-row\">(.*?)</article>", page_html, re.S)
    items: list[RepoItem] = []

    for block in articles:
        href_match = re.search(r"<h2[^>]*>.*?<a[^>]*href=\"(/[^/\"]+/[^/\"]+)\"", block, re.S)
        if not href_match:
            continue
        repo_path = href_match.group(1).strip()
        name = repo_path.lstrip("/")
        url = f"https://github.com{repo_path}"

        desc_match = re.search(r"<p class=\"col-9[^\"]*\">(.*?)</p>", block, re.S)
        description = clean_text(desc_match.group(1)) if desc_match else "暂无简介"

        lang_match = re.search(r"<span itemprop=\"programmingLanguage\">(.*?)</span>", block, re.S)
        language = clean_text(lang_match.group(1)) if lang_match else "Unknown"

        total_match = re.search(r"href=\"/[^/]+/[^/]+/stargazers\"[^>]*>(.*?)</a>", block, re.S)
        total_stars = clean_text(total_match.group(1)) if total_match else "-"

        today_match = re.search(r"([0-9,]+)\s+stars\s+(?:today|this week)", block, re.I)
        stars_today = f"+{today_match.group(1)} this week" if today_match else ""

        items.append(
            RepoItem(
                name=name,
                url=url,
                description=description,
                language=language,
                stars_today=stars_today,
                total_stars=total_stars,
            )
        )
    return items


def matches_keywords(item: RepoItem, keywords: tuple[str, ...]) -> bool:
    haystack = f"{item.name} {item.description} {item.language}".lower()
    return any(kw in haystack for kw in keywords)


def summarize_with_llm(items: list[RepoItem], category: str) -> dict[str, str]:
    """Optionally summarize repo descriptions in Chinese using an OpenAI-compatible API."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key or not items:
        return {}

    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    payload_items = [
        {"name": item.name, "description": item.description, "language": item.language}
        for item in items
    ]
    prompt = (
        f"请为以下 {category} 方向的 GitHub 热门项目生成简短中文摘要（每个不超过 35 字，突出核心用途）。"
        "严格返回 JSON 对象，key 为项目 name，value 为中文摘要：\n"
        + json.dumps(payload_items, ensure_ascii=False)
    )

    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"].strip()
        content = re.sub(r"^```json\s*|\s*```$", "", content)
        parsed = json.loads(content)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def build_section_elements(
    title: str,
    items: list[RepoItem],
    summaries: dict[str, str],
) -> list[dict]:
    elements: list[dict] = [
        {"tag": "markdown", "content": f"**{title}**"},
    ]
    if not items:
        elements.append({"tag": "markdown", "content": "今日暂无匹配项目。"})
        return elements

    for idx, item in enumerate(items, start=1):
        desc = summaries.get(item.name, item.description)
        meta_parts = [item.language, f"⭐ {item.total_stars}"]
        if item.stars_today:
            meta_parts.append(f"🔥 {item.stars_today}")
        meta = " · ".join(meta_parts)

        elements.append(
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"**{idx}. [{item.name}]({item.url})**\n{meta}\n{desc}",
                },
                "extra": {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "查看"},
                    "type": "default",
                    "url": item.url,
                },
            }
        )
    return elements


def fetch_android_weekly() -> tuple[str, list[tuple[str, list[dict[str, str]]]]]:
    """Fetch the latest Android Weekly issue title and categorized non-ad articles via RSS."""
    import xml.etree.ElementTree as ET

    root = ET.fromstring(fetch_html("https://androidweekly.net/rss.xml"))
    first_item = root.find("./channel/item")
    if first_item is None:
        return ("Android Weekly", [])

    issue_title = (first_item.findtext("title") or "Android Weekly").strip()
    issue_rss_url = (first_item.findtext("link") or "").strip()
    if not issue_rss_url:
        return (issue_title, [])

    issue_root = ET.fromstring(fetch_html(issue_rss_url))
    desc = issue_root.findtext("./channel/item/description") or ""

    token_pattern = re.compile(
        r'<span[^>]*font-size:\s*18px;\s*color:\s*rgb\(255,\s*255,\s*255\)[^>]*>(.*?)</span>'
        r'|<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>\s*</div>\s*<div>(.*?)</div>',
        re.S,
    )

    categories: list[tuple[str, list[dict[str, str]]]] = []
    current_cat = "精选内容"
    current_items: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for match in token_pattern.finditer(desc):
        cat_raw, link, raw_title, raw_summary = match.groups()
        if cat_raw is not None:
            cat_name = clean_text(cat_raw)
            if cat_name and "sponsored" not in cat_name.lower():
                if current_items:
                    categories.append((current_cat, current_items))
                    current_items = []
                current_cat = cat_name
            continue

        lower_link = link.lower()
        if "androidweekly.net/" in lower_link or "utm_medium=sponsor" in lower_link or link in seen_urls:
            continue
        title = clean_text(raw_title)
        if not title or len(title) < 6 or "sponsored" in title.lower():
            continue
        summary = clean_text(raw_summary)
        seen_urls.add(link)
        current_items.append({"title": title, "url": link, "summary": summary})

    if current_items:
        categories.append((current_cat, current_items))

    return (issue_title, categories)


def build_weekly_section(
    issue_title: str,
    categories: list[tuple[str, list[dict[str, str]]]],
) -> list[dict]:
    elements: list[dict] = [
        {"tag": "markdown", "content": f"**📰 {issue_title}**"},
    ]
    if not categories:
        elements.append({"tag": "markdown", "content": "暂未获取到最新一期内容。"})
        return elements

    for cat_name, articles in categories:
        lines = [f"**📂 {cat_name}**"]
        for idx, art in enumerate(articles, start=1):
            lines.append(f"{idx}. [{art['title']}]({art['url']})")
            if art.get("summary"):
                lines.append(f"   {art['summary']}")
        elements.append({"tag": "markdown", "content": "\n".join(lines)})
    return elements


def fetch_kotlin_weekly() -> tuple[str, list[dict[str, str]]]:
    """Fetch the latest Kotlin Weekly issue title and articles."""
    home_html = fetch_html("https://kotlinweekly.net/")
    match = re.search(r'href="(https://mailchi\.mp/kotlinweekly/kotlin-weekly-\d+)"', home_html, re.I)
    if not match:
        return ("Kotlin Weekly", [])

    issue_url = match.group(1)
    issue_num = issue_url.rsplit("-", 1)[-1]
    issue_title = f"Kotlin Weekly #{issue_num}"

    issue_html = fetch_html(issue_url)
    articles: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for link, raw_title in re.findall(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', issue_html, re.S):
        lower_link = link.lower()
        if any(
            skip in lower_link
            for skip in (
                "kotlinweekly.net",
                "mailchi.mp",
                "list-manage.com",
                "mailchimp.com",
                "twitter.com",
                "x.com",
                "facebook.com",
                "linkedin.com",
                "bsky.app",
            )
        ):
            continue
        if link in seen_urls:
            continue
        title = clean_text(raw_title)
        if not title or len(title) < 8 or "sponsored" in title.lower():
            continue
        seen_urls.add(link)
        articles.append({"title": title, "url": link})
        if len(articles) >= 12:
            break
    return (issue_title, articles)


def build_kotlin_weekly_card(issue_title: str, articles: list[dict[str, str]]) -> dict:
    lines = [f"{idx}. [{art['title']}]({art['url']})" for idx, art in enumerate(articles, start=1)]
    elements: list[dict] = [
        {"tag": "markdown", "content": "\n".join(lines)},
        {
            "tag": "note",
            "elements": [
                {"tag": "plain_text", "content": "来源：Kotlin Weekly · 每周一 10:00 自动推送"}
            ],
        },
    ]
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "purple",
            "title": {"tag": "plain_text", "content": f"🟣 {issue_title}"},
        },
        "elements": elements,
    }


def fetch_hf_daily_papers(limit: int = 5) -> list[dict[str, str]]:
    """Fetch HuggingFace Daily Papers (tries huggingface.co then hf-mirror.com)."""
    for host in ("https://huggingface.co", "https://hf-mirror.com"):
        try:
            raw = fetch_html(f"{host}/api/daily_papers", timeout=10)
            data = json.loads(raw)
            papers: list[dict[str, str]] = []
            for entry in data[:limit]:
                paper = entry.get("paper") or {}
                pid = paper.get("id", "")
                title = (paper.get("title") or "").strip()
                summary = (paper.get("summary") or "").strip()
                upvotes = paper.get("upvotes", entry.get("numUpvotes", 0))
                if title and pid:
                    papers.append(
                        {
                            "title": title,
                            "url": f"https://huggingface.co/papers/{pid}",
                            "summary": summary[:160] + ("..." if len(summary) > 160 else ""),
                            "upvotes": str(upvotes),
                        }
                    )
            if papers:
                return papers
        except Exception:
            continue
    return []


def build_weekly_card(
    issue_title: str,
    weekly_categories: list[tuple[str, list[dict[str, str]]]],
) -> dict:
    elements = build_weekly_section(issue_title, weekly_categories)
    elements.append(
        {
            "tag": "note",
            "elements": [
                {"tag": "plain_text", "content": "来源：Android Weekly · 每周一 10:00 自动推送"}
            ],
        }
    )
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "green",
            "title": {"tag": "plain_text", "content": f"📰 {issue_title}"},
        },
        "elements": elements,
    }


def build_github_card(android_items: list[RepoItem], ai_items: list[RepoItem]) -> dict:
    today = datetime.date.today().strftime("%Y-%m-%d")
    android_summaries = summarize_with_llm(android_items, "Android / Kotlin")
    ai_summaries = summarize_with_llm(ai_items, "AI / LLM")

    elements: list[dict] = []
    elements.extend(build_section_elements("🤖 Android / Kotlin 周榜", android_items, android_summaries))
    elements.append({"tag": "hr"})
    elements.extend(build_section_elements("🧠 AI / LLM 周榜", ai_items, ai_summaries))
    elements.append(
        {
            "tag": "note",
            "elements": [
                {"tag": "plain_text", "content": "来源：GitHub Trending (Weekly) · 每周一 10:00 自动推送"}
            ],
        }
    )
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "blue",
            "title": {"tag": "plain_text", "content": f"🔥 GitHub 每周热榜（{today}）"},
        },
        "elements": elements,
    }


def build_hf_card(papers: list[dict[str, str]]) -> dict:
    today = datetime.date.today().strftime("%Y-%m-%d")
    elements: list[dict] = []
    for idx, paper in enumerate(papers, start=1):
        elements.append(
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"**{idx}. [{paper['title']}]({paper['url']})**  👍 {paper['upvotes']}\n{paper['summary']}",
                },
            }
        )
    elements.append(
        {
            "tag": "note",
            "elements": [
                {"tag": "plain_text", "content": "来源：HuggingFace Daily Papers · 每周一 10:00 自动推送"}
            ],
        }
    )
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "orange",
            "title": {"tag": "plain_text", "content": f"📄 HuggingFace AI 论文精选（{today}）"},
        },
        "elements": elements,
    }


def resolve_target() -> tuple[str, str]:
    """Return (cli_flag, target_id) for lark-cli, preferring group chat over personal DM."""
    if DEFAULT_CHAT_ID:
        return ("--chat-id", DEFAULT_CHAT_ID)
    if DEFAULT_USER_ID:
        return ("--user-id", DEFAULT_USER_ID)
    raise RuntimeError("Missing target: set FEISHU_CHAT_ID or FEISHU_USER_ID")


def _feishu_post_json(url: str, payload: dict, headers: dict[str, str] | None = None) -> dict:
    """Send a JSON POST request to Feishu Open Platform and return the parsed response."""
    req_headers = {"Content-Type": "application/json; charset=utf-8"}
    if headers:
        req_headers.update(headers)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Feishu API HTTP {exc.code}: {err_body}") from exc
    result = json.loads(body)
    if result.get("code", 0) != 0:
        raise RuntimeError(f"Feishu API error ({result.get('code')}): {result.get('msg') or body}")
    return result


def get_tenant_access_token() -> str:
    """Fetch and cache the Feishu app tenant_access_token for the current run."""
    global _TENANT_ACCESS_TOKEN
    if _TENANT_ACCESS_TOKEN:
        return _TENANT_ACCESS_TOKEN
    resp = _feishu_post_json(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        {"app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET},
    )
    token = resp.get("tenant_access_token", "")
    if not token:
        raise RuntimeError(f"Feishu API did not return tenant_access_token: {resp}")
    _TENANT_ACCESS_TOKEN = token
    return token


def send_card_via_api(card: dict, target_flag: str, target_id: str) -> None:
    """Send an interactive card via Feishu Open Platform HTTP API."""
    receive_id_type = "chat_id" if target_flag == "--chat-id" else "open_id"
    token = get_tenant_access_token()
    resp = _feishu_post_json(
        f"https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type={receive_id_type}",
        {
            "receive_id": target_id,
            "msg_type": "interactive",
            "content": json.dumps(card, ensure_ascii=False),
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    print(json.dumps(resp, ensure_ascii=False))


def send_card(
    card: dict,
    target_flag: str,
    target_id: str,
    *,
    mode: str = "auto",
    dry_run: bool = False,
) -> None:
    if dry_run:
        title = card.get("header", {}).get("title", {}).get("content", "untitled")
        print(f"[dry-run] mode={mode} target={target_flag}:{target_id} title={title}")
        return

    if mode == "auto":
        if bool(FEISHU_APP_ID) != bool(FEISHU_APP_SECRET):
            raise RuntimeError("Both FEISHU_APP_ID and FEISHU_APP_SECRET must be set for HTTP API mode")
        resolved_mode = "api" if (FEISHU_APP_ID and FEISHU_APP_SECRET) else "cli"
    else:
        resolved_mode = mode

    if resolved_mode == "api":
        if not (FEISHU_APP_ID and FEISHU_APP_SECRET):
            raise RuntimeError("Mode 'api' requires both FEISHU_APP_ID and FEISHU_APP_SECRET")
        send_card_via_api(card, target_flag, target_id)
        return

    cmd = [
        LARK_CLI_BIN,
        "im",
        "+messages-send",
        "--as",
        "bot",
        target_flag,
        target_id,
        "--msg-type",
        "interactive",
        "--content",
        json.dumps(card, ensure_ascii=False),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"lark-cli failed ({result.returncode}): {result.stderr or result.stdout}")
    print(result.stdout.strip())


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch weekly tech digests and send Feishu interactive cards.",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "api", "cli"),
        default="auto",
        help="Sending mode: 'auto' uses OpenAPI when FEISHU_APP_ID/SECRET are set, otherwise lark-cli (default: auto).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and build cards without actually sending them to Feishu.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    target_flag, target_id = resolve_target()
    try:
        all_trending = parse_trending(fetch_html("https://github.com/trending?since=weekly"))
        kotlin_trending = parse_trending(fetch_html("https://github.com/trending/kotlin?since=weekly"))
        python_trending = parse_trending(fetch_html("https://github.com/trending/python?since=weekly"))
    except urllib.error.URLError as exc:
        print(f"Failed to fetch GitHub Trending: {exc}", file=sys.stderr)
        return 1

    try:
        weekly_title, weekly_categories = fetch_android_weekly()
    except Exception as exc:
        print(f"Warning: failed to fetch Android Weekly: {exc}", file=sys.stderr)
        weekly_title, weekly_categories = ("Android Weekly", [])

    # Android: prefer Kotlin trending + Android-related from overall trending
    android_seen: set[str] = set()
    android_items: list[RepoItem] = []
    for item in [i for i in all_trending if matches_keywords(i, ANDROID_KEYWORDS)] + kotlin_trending:
        if item.name not in android_seen:
            android_seen.add(item.name)
            android_items.append(item)
        if len(android_items) >= 5:
            break

    # AI: prefer AI-related from overall trending + Python trending
    ai_seen: set[str] = set()
    ai_items: list[RepoItem] = []
    for item in [i for i in all_trending + python_trending if matches_keywords(i, AI_KEYWORDS)]:
        if item.name not in ai_seen:
            ai_seen.add(item.name)
            ai_items.append(item)
        if len(ai_items) >= 5:
            break

    if weekly_categories:
        send_card(
            build_weekly_card(weekly_title, weekly_categories),
            target_flag,
            target_id,
            mode=args.mode,
            dry_run=args.dry_run,
        )

    try:
        kw_title, kw_articles = fetch_kotlin_weekly()
        if kw_articles:
            send_card(
                build_kotlin_weekly_card(kw_title, kw_articles),
                target_flag,
                target_id,
                mode=args.mode,
                dry_run=args.dry_run,
            )
    except Exception as exc:
        print(f"Warning: failed to fetch Kotlin Weekly: {exc}", file=sys.stderr)

    send_card(
        build_github_card(android_items, ai_items),
        target_flag,
        target_id,
        mode=args.mode,
        dry_run=args.dry_run,
    )

    hf_papers = fetch_hf_daily_papers(limit=5)
    if hf_papers:
        send_card(
            build_hf_card(hf_papers),
            target_flag,
            target_id,
            mode=args.mode,
            dry_run=args.dry_run,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
