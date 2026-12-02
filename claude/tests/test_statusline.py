"""Run with python3 -m unittest discover -s claude/tests -v. No live sessions required."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("statusline", Path(__file__).resolve().parents[1] / "statusline.py")
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)

URL = "https://claude.ai/artifact/AbCdEf123"


def call(tid, name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def result(tid, text, is_error=False):
    part = {"type": "tool_result", "tool_use_id": tid, "content": [{"type": "text", "text": text}]}
    if is_error: part["is_error"] = True
    return {"type": "user", "message": {"content": [part]}}


def mcp_answer(title, url=URL, **extra):
    return json.dumps({"slug": "11111111-2222-3333-4444-555555555555", "title": title, "url": url,
                       "version": "1-a", **extra}, ensure_ascii=False) + " Once this session's watch on this artifact connects, …"


class ArtifactTests(unittest.TestCase):
    """Artifacts this session published, as session_outputs reads them from the transcript."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        context = patch.object(sl, "_CACHE_DIR", os.path.join(tmp.name, "cache"))
        context.start()
        self.addCleanup(context.stop)
        self.transcript = os.path.join(tmp.name, "S1.jsonl")
        open(self.transcript, "w").close()

    def write(self, *lines):
        with open(self.transcript, "a", encoding="utf-8") as f:
            for line in lines: f.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n")

    def arts(self):
        return sl.session_outputs("S1", self.transcript)[1]

    def test_builtin_artifact_publish_still_counts(self):
        self.write(call("t1", "Artifact", title="개요"), result("t1", f"Published page.html at {URL} (Version 1)"))
        self.assertEqual(self.arts(), [[URL, "개요"]])

    def test_mcp_publish_files_counts(self):
        self.write(call("t1", "mcp__claude-artifacts__publish_files", title="새 페이지", files=[{"as": "index.html"}]),
                   result("t1", mcp_answer("새 페이지")))
        self.assertEqual(self.arts(), [[URL, "새 페이지"]])

    def test_mcp_republish_keeps_one_row_with_the_answers_title(self):
        self.write(call("t1", "mcp__claude-artifacts__publish_version", title="처음", content="<!DOCTYPE html>"),
                   result("t1", mcp_answer("처음")),
                   call("t2", "mcp__claude-artifacts__edit_version", slug="s", base_version="1-a", title="바꾼 제목"),
                   result("t2", mcp_answer("바꾼 제목")))
        self.assertEqual(self.arts(), [[URL, "바꾼 제목"]])

    def test_mcp_call_and_answer_in_different_ticks(self):
        self.write(call("t1", "mcp__claude-artifacts__publish_files", title="나중에 옴"))
        self.assertEqual(self.arts(), [])
        self.write(result("t1", mcp_answer("나중에 옴")))
        self.assertEqual(self.arts(), [[URL, "나중에 옴"]])

    def test_mcp_error_and_non_publish_calls_do_not_count(self):
        self.write(call("t1", "mcp__claude-artifacts__publish_files", title="실패"),
                   result("t1", mcp_answer("실패"), is_error=True),
                   call("t2", "mcp__claude-artifacts__get_artifact", slug="s"),
                   result("t2", mcp_answer("읽기만")),
                   call("t3", "mcp__claude-artifacts__publish_files", title="충돌"),
                   result("t3", "conflict: the live version is 2-b"))
        self.assertEqual(self.arts(), [])

    def test_mcp_answer_url_must_be_an_artifact_url(self):
        self.write(call("t1", "mcp__claude-artifacts__publish_files", title="엉뚱한 주소"),
                   result("t1", mcp_answer("엉뚱한 주소", url="https://example.com/x")))
        self.assertEqual(self.arts(), [])


if __name__ == "__main__":
    unittest.main()
