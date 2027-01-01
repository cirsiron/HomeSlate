from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "pr_review_bot.py"
_SPEC = importlib.util.spec_from_file_location("pr_review_bot", _SCRIPT)
assert _SPEC and _SPEC.loader
bot = importlib.util.module_from_spec(_SPEC)
import sys
sys.modules["pr_review_bot"] = bot
_SPEC.loader.exec_module(bot)


def test_clean_pr_approves():
    diff = """diff --git a/docs/note.md b/docs/note.md
+++ b/docs/note.md
@@ -1,1 +1,2 @@
+hello world
"""
    findings, stats = bot.analyze_diff(
        diff,
        pytest_status="success",
        build_status="success",
        demo_build_status="success",
    )
    assert findings == []
    assert stats["file_count"] == 1
    verdict, _ = bot.compute_verdict(findings)
    assert verdict == "✅ 建议合并"
    md = bot.build_deterministic_report(
        findings,
        stats,
        pytest_status="success",
        build_status="success",
        demo_build_status="success",
    )
    assert bot.MARKER in md
    assert "### 必须修改" in md
    assert "### 建议修改" in md
    assert "✅ 建议合并" in md


def test_secret_and_failed_pytest_are_p0_blockers():
    fake_token = "ghp_" + "A" * 24
    diff = f"""diff --git a/app/services/demo.py b/app/services/demo.py
+++ b/app/services/demo.py
@@ -1,1 +1,2 @@
+TOKEN = "{fake_token}"
"""
    findings, stats = bot.analyze_diff(
        diff,
        pytest_status="failure",
        build_status="success",
        demo_build_status="success",
    )
    sevs = [f.severity for f in findings]
    assert "P0" in sevs
    assert "P1" in sevs  # missing tests for app/*.py
    verdict, _ = bot.compute_verdict(findings)
    assert verdict == "🛑 暂不建议合并"
    md = bot.build_deterministic_report(
        findings,
        stats,
        pytest_status="failure",
        build_status="success",
        demo_build_status="success",
    )
    assert "后端测试未通过" in md
    assert "疑似硬编码 GitHub Token" in md


def test_missing_tests_triggers_p1_modify_before_merge():
    diff = """diff --git a/app/services/helper.py b/app/services/helper.py
+++ b/app/services/helper.py
@@ -1,1 +1,3 @@
+def add(a, b):
+    return a + b
"""
    findings, _ = bot.analyze_diff(
        diff,
        pytest_status="success",
        build_status="success",
        demo_build_status="success",
    )
    assert any(f.severity == "P1" for f in findings)
    assert not any(f.severity == "P0" for f in findings)
    verdict, _ = bot.compute_verdict(findings)
    assert verdict == "⚠️ 建议修改后合并"


def test_debug_console_log_is_p2():
    diff = """diff --git a/frontend/src/App.tsx b/frontend/src/App.tsx
+++ b/frontend/src/App.tsx
@@ -10,1 +10,2 @@
+console.log("debug");
"""
    findings, _ = bot.analyze_diff(
        diff,
        pytest_status="success",
        build_status="success",
        demo_build_status="success",
    )
    assert any(f.severity == "P2" and "调试" in f.title for f in findings)
    verdict, _ = bot.compute_verdict(findings)
    assert verdict == "✅ 建议合并"


def test_regex_exec_is_not_flagged_as_p0():
    diff = """diff --git a/frontend/src/demo/mockApi.ts b/frontend/src/demo/mockApi.ts
+++ b/frontend/src/demo/mockApi.ts
@@ -10,1 +10,2 @@
+const match = /foo/.exec(text);
"""
    findings, _ = bot.analyze_diff(
        diff,
        pytest_status="success",
        build_status="success",
        demo_build_status="success",
    )
    assert not any(f.severity == "P0" for f in findings)

