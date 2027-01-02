#!/usr/bin/env python3
"""Automated PR Code Review Bot for HomeSlate (stdlib-only).

Runs deterministic static checks (secrets, dangerous patterns, missing tests,
schema/migration hints, debug leftovers, PR size) and combines them with CI
results (pytest, frontend builds). When LLM_API_KEY is configured, upgrades the
report with an OpenAI-compatible AI semantic review.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Severity = Literal["P0", "P1", "P2", "P3"]

MARKER = "<!-- homeslate-cr-bot -->"

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("疑似硬编码 OpenAI/LLM Key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("疑似硬编码 GitHub Token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("疑似硬编码 Songloft Token", re.compile(r"\bsl_pat_[A-Za-z0-9_-]{12,}\b")),
    ("疑似硬编码 AWS Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("疑似私钥内容", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)

_DANGEROUS_PATTERNS: tuple[tuple[str, re.Pattern[str], Severity, str], ...] = (
    (
        "动态代码执行 eval/exec",
        re.compile(r"(?<!\.)\b(?:eval|exec)\s*\("),
        "P0",
        "避免直接执行动态代码，改用显式解析或白名单映射。",
    ),
    (
        "不安全的 pickle 反序列化",
        re.compile(r"\bpickle\.loads?\s*\("),
        "P0",
        "避免对外部/不可信数据使用 pickle，改用 JSON。",
    ),
    (
        "子进程 shell=True",
        re.compile(r"shell\s*=\s*True"),
        "P0",
        "存在命令注入风险，改用参数列表并保持 shell=False。",
    ),
    (
        "DOM XSS 风险（dangerouslySetInnerHTML / innerHTML）",
        re.compile(r"(?:dangerouslySetInnerHTML|\.innerHTML\s*=)"),
        "P0",
        "改用 React 安全文本渲染或严格转义。",
    ),
    (
        "SQL f-string 拼接风险",
        re.compile(r"\.execute\s*\(\s*f[\"']"),
        "P0",
        "请确认全部变量走参数化占位符 `?`，避免拼接用户输入。",
    ),
    (
        "禁用 TLS 校验",
        re.compile(r"(?:verify\s*=\s*False|rejectUnauthorized\s*:\s*false)"),
        "P1",
        "不要关闭 TLS 证书校验，建议改为配置 CA 或仅在测试 mock 中使用。",
    ),
    (
        "硬编码本机绝对路径",
        re.compile(r"(?:/Users/(?!YOUR_USER)[A-Za-z0-9._-]+/|C:\\\\Users\\\\[A-Za-z0-9._-]+\\\\)"),
        "P1",
        "替换为相对路径、环境变量或占位符（如 YOUR_USER）。",
    ),
    (
        "疑似残留调试输出",
        re.compile(r"(?:\bconsole\.log\s*\(|\bbreakpoint\s*\(|\bpdb\.set_trace\s*\()"),
        "P2",
        "合并前建议移除临时调试语句或改为正式 logger。",
    ),
    (
        "新增 TODO/FIXME 标记",
        re.compile(r"\b(?:TODO|FIXME|HACK)\b"),
        "P3",
        "确认是否为预期后续项，必要时关联 Issue。",
    ),
)

_SENSITIVE_FILENAMES = (
    ".env",
    "family_profile.yaml",
    "cookies.json",
)


@dataclass(frozen=True)
class Finding:
    severity: Severity
    title: str
    location: str
    detail: str


@dataclass
class DiffLine:
    path: str
    line_no: int
    content: str


def parse_added_lines(diff_text: str) -> tuple[list[str], list[DiffLine], int, int]:
    files: list[str] = []
    added_lines: list[DiffLine] = []
    current_file = ""
    current_line = 0
    added_count = 0
    deleted_count = 0

    for raw in diff_text.splitlines():
        if raw.startswith("+++ b/"):
            current_file = raw[6:].strip()
            if current_file and current_file not in files:
                files.append(current_file)
            continue
        if raw.startswith("@@ "):
            match = re.search(r"\+(\d+)", raw)
            if match:
                current_line = int(match.group(1))
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            added_count += 1
            added_lines.append(
                DiffLine(path=current_file, line_no=current_line, content=raw[1:])
            )
            current_line += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            deleted_count += 1
    return files, added_lines, added_count, deleted_count


def _is_ignored_for_debug_or_secret(path: str) -> bool:
    return path.startswith("tests/") or path == "scripts/pr_review_bot.py"


def analyze_diff(
    diff_text: str,
    *,
    pytest_status: str = "skipped",
    build_status: str = "skipped",
    demo_build_status: str = "skipped",
) -> tuple[list[Finding], dict[str, int | list[str]]]:
    files, added_lines, added_count, deleted_count = parse_added_lines(diff_text)
    findings: list[Finding] = []
    seen_keys: set[tuple[str, str, str]] = set()

    def add(severity: Severity, title: str, location: str, detail: str) -> None:
        key = (severity, title, location)
        if key not in seen_keys:
            seen_keys.add(key)
            findings.append(Finding(severity, title, location, detail))

    # CI check failures are P0 blockers
    if pytest_status == "failure":
        add("P0", "后端测试未通过（pytest）", "CI / pytest", "必须修复失败用例后再合并。")
    if build_status == "failure":
        add("P0", "前端生产构建失败（tsc / vite build）", "CI / frontend-build", "必须修复类型或构建错误。")
    if demo_build_status == "failure":
        add("P0", "在线 Demo 构建失败（VITE_DEMO_MODE=true）", "CI / demo-build", "必须修复 Demo 构建错误以防 GitHub Pages 失效。")

    # Sensitive file paths
    for fpath in files:
        name = Path(fpath).name
        if (
            name in _SENSITIVE_FILENAMES
            or fpath.startswith(("data/", "logs/", "songloft/"))
            or name.endswith((".db", ".sqlite", ".sqlite3", ".pem", ".key"))
        ):
            add(
                "P0",
                "疑似提交敏感或本地运行文件",
                fpath,
                "应移出 Git 并加入 `.gitignore`，若已包含真实密钥请立即轮换。",
            )

    # Line-level scans on added lines only
    has_schema_change = False
    for dl in added_lines:
        loc = f"`{dl.path}:{dl.line_no}`"
        if not _is_ignored_for_debug_or_secret(dl.path):
            for label, pat in _SECRET_PATTERNS:
                if pat.search(dl.content):
                    add("P0", label, loc, "切勿将真实密钥/Token 写入仓库，请改用 `.env` 或 GitHub Secrets。")

            for label, pat, sev, hint in _DANGEROUS_PATTERNS:
                if pat.search(dl.content):
                    # Allow SQL f-string when it's strictly static column/clause interpolation in repository.py? Still flag once for awareness.
                    if label == "SQL f-string 拼接风险" and dl.path == "app/repository.py":
                        add("P2", "SQL f-string 动态片段（请核对白名单）", loc, "确认仅拼接受控列名/占位符，绝无用户输入。")
                    elif label == "疑似残留调试输出" and dl.path.startswith("scripts/"):
                        continue
                    elif label == "新增 TODO/FIXME 标记" and dl.path.endswith(".md"):
                        continue
                    else:
                        add(sev, label, loc, hint)

        if dl.path.startswith("app/") and re.search(r"\b(?:ALTER|DROP)\s+TABLE\b", dl.content, re.I):
            has_schema_change = True

    # Structural heuristics
    has_backend_code = any(p.startswith("app/") and p.endswith(".py") for p in files)
    has_tests = any(p.startswith("tests/") for p in files)
    has_api_or_plugins = any(p.startswith(("app/api/", "app/plugins/")) for p in files)
    has_docs = any(p.startswith("README") for p in files)

    if has_backend_code and not has_tests:
        add(
            "P1",
            "后端逻辑改动未附带测试",
            "tests/",
            "修改了 `app/` 下 Python 代码但未改动 `tests/`，建议补充针对性单元测试或集成测试。",
        )

    if added_count > 800:
        add(
            "P2",
            f"PR 改动规模较大（+{added_count} / -{deleted_count}）",
            "PR Scope",
            "建议按职责拆分更小 PR，便于人工审阅与回滚。",
        )

    if has_schema_change:
        add(
            "P2",
            "涉及数据库 Schema 变更",
            "app/database.py",
            "请确认迁移具备幂等性（重复启动不报错）并兼容旧版 SQLite 数据。",
        )

    if has_api_or_plugins and not has_docs:
        add(
            "P3",
            "API 或插件变更未同步更新 README",
            "README.md / README.zh-CN.md",
            "如对外行为或插件清单有变化，建议顺手更新中英双语文档。",
        )

    stats: dict[str, int | list[str]] = {
        "files": files,
        "file_count": len(files),
        "added": added_count,
        "deleted": deleted_count,
    }
    order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    findings.sort(key=lambda f: (order[f.severity], f.location))
    return findings, stats


def compute_verdict(findings: list[Finding]) -> tuple[str, str]:
    has_p0 = any(f.severity == "P0" for f in findings)
    has_p1 = any(f.severity == "P1" for f in findings)
    if has_p0:
        return "🛑 暂不建议合并", "存在 **P0 阻塞问题**（必须全部修复后再合并）。"
    if has_p1:
        return "⚠️ 建议修改后合并", "无阻塞构建/安全漏洞，但存在 **P1 重要问题**，建议修复或说明后再合并。"
    return "✅ 建议合并", "自动化检查通过，未发现 P0/P1 问题；其余为可选优化建议。"


def _status_badge(status: str) -> str:
    return {
        "success": "✅ 通过",
        "failure": "❌ 失败",
        "skipped": "⏭ 跳过",
    }.get(status, status)


def build_deterministic_report(
    findings: list[Finding],
    stats: dict[str, int | list[str]],
    *,
    pytest_status: str,
    build_status: str,
    demo_build_status: str,
    llm_note: str | None = None,
) -> str:
    verdict, verdict_reason = compute_verdict(findings)
    must_fix = [f for f in findings if f.severity in ("P0", "P1")]
    suggest_fix = [f for f in findings if f.severity in ("P2", "P3")]

    lines: list[str] = [
        MARKER,
        "## 🤖 HomeSlate 自动 Code Review",
        "",
        f"**变更规模**：`{stats['file_count']}` 个文件 · `+{stats['added']} / -{stats['deleted']}` 行",
        "",
        "### 自动化检查",
        "",
        "| 检查项 | 结果 |",
        "| --- | --- |",
        f"| 后端测试 (`pytest`) | {_status_badge(pytest_status)} |",
        f"| 前端生产构建 (`tsc + vite`) | {_status_badge(build_status)} |",
        f"| 在线 Demo 构建 (`VITE_DEMO_MODE=true`) | {_status_badge(demo_build_status)} |",
        "",
        "### 问题分级",
        "",
    ]

    if not findings:
        lines.append("- 未发现静态规则问题。")
    else:
        for f in findings:
            lines.append(f"- **`[{f.severity}]` {f.title}**（{f.location}）：{f.detail}")

    lines.extend(["", "### 必须修改（P0 / P1）", ""])
    if not must_fix:
        lines.append("- 无")
    else:
        for f in must_fix:
            lines.append(f"- **[{f.severity}]** {f.title}（{f.location}）— {f.detail}")

    lines.extend(["", "### 建议修改（P2 / P3）", ""])
    if not suggest_fix:
        lines.append("- 无")
    else:
        for f in suggest_fix:
            lines.append(f"- **[{f.severity}]** {f.title}（{f.location}）— {f.detail}")

    lines.extend(
        [
            "",
            "### 最终结论",
            "",
            f"**{verdict}** — {verdict_reason}",
        ]
    )
    if llm_note:
        lines.extend(["", f"> ℹ️ {llm_note}"])
    return "\n".join(lines) + "\n"


def try_llm_review(
    *,
    pr_title: str,
    pr_body: str,
    diff_text: str,
    findings: list[Finding],
    stats: dict[str, int | list[str]],
    pytest_status: str,
    build_status: str,
    demo_build_status: str,
) -> str | None:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        return None
    api_base = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1").strip().rstrip("/")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    bounded_diff = diff_text[:30000]
    static_summary = "\n".join(
        f"- [{f.severity}] {f.title} @ {f.location}: {f.detail}" for f in findings
    ) or "无静态问题"
    file_list = "\n".join(f"- {p}" for p in stats["files"][:50])  # type: ignore[index]

    prompt = f"""你是 HomeSlate 开源项目的资深 Code Reviewer。请用简洁清晰的中文输出本次 PR 的 Code Review。

必须严格包含以下章节：
1. **自动化检查**（直接引用下方状态表格）
2. **变更摘要与亮点**（1-3 句）
3. **问题分级**（严格按 P0 阻塞/安全/测试失败、P1 严重缺陷/逻辑 bug、P2 一般/可维护性、P3 细节/风格，每条注明文件路径和原因；不要编造不存在的问题）
4. **必须修改（P0 / P1）**（清晰列表，没有则写“无”）
5. **建议修改（P2 / P3）**（清晰列表，没有则写“无”）
6. **最终结论**：只能从 `✅ 建议合并`、`⚠️ 建议修改后合并`、`🛑 暂不建议合并` 中选一个，并给出 1 句依据。

PR 标题：{pr_title}
PR 说明：{pr_body[:1500]}
变更规模：{stats['file_count']} 个文件, +{stats['added']} / -{stats['deleted']}
自动化结果：pytest={pytest_status}, build={build_status}, demo_build={demo_build_status}

变更文件：
{file_list}

静态检查已发现：
{static_summary}

Diff（可能截断）：
```diff
{bounded_diff}
```"""

    payload = json.dumps(
        {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "你是严谨克制的中文 Code Review 机器人，重点抓真实缺陷、安全隐私、边界条件与回归风险。"},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{api_base}/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"].strip()
        if not content:
            return None
        return f"{MARKER}\n{content}\n"
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="HomeSlate PR Code Review Bot")
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--diff-file", default="")
    parser.add_argument("--output", default="pr_review.md")
    parser.add_argument("--pytest-status", default="skipped")
    parser.add_argument("--build-status", default="skipped")
    parser.add_argument("--demo-build-status", default="skipped")
    parser.add_argument("--pr-title", default="")
    parser.add_argument("--pr-body", default="")
    args = parser.parse_args()

    if args.diff_file:
        diff_text = Path(args.diff_file).read_text(encoding="utf-8", errors="replace")
    else:
        proc = subprocess.run(
            ["git", "diff", f"{args.base}...{args.head}"],
            capture_output=True,
            text=True,
            check=False,
        )
        diff_text = proc.stdout or ""

    findings, stats = analyze_diff(
        diff_text,
        pytest_status=args.pytest_status,
        build_status=args.build_status,
        demo_build_status=args.demo_build_status,
    )

    report = try_llm_review(
        pr_title=args.pr_title,
        pr_body=args.pr_body,
        diff_text=diff_text,
        findings=findings,
        stats=stats,
        pytest_status=args.pytest_status,
        build_status=args.build_status,
        demo_build_status=args.demo_build_status,
    )
    if report is None:
        has_key = bool(os.environ.get("LLM_API_KEY", "").strip())
        note = (
            "LLM 语义审阅调用失败，已自动回退为确定性静态审阅报告。"
            if has_key
            else "当前未配置 `LLM_API_KEY` Secret，已运行确定性静态审阅 + 自动化校验。在仓库 Settings → Secrets 中添加 `LLM_API_KEY`（可选 `LLM_API_BASE`、`LLM_MODEL`）即可解锁 AI 深度语义 CR。"
        )
        report = build_deterministic_report(
            findings,
            stats,
            pytest_status=args.pytest_status,
            build_status=args.build_status,
            demo_build_status=args.demo_build_status,
            llm_note=note,
        )

    Path(args.output).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
