"""Tests for the tools — focusing on the sandboxes (run_python, read_file)."""

import os

import pytest

from agent.tools import build_tools, make_read_file, run_python


def test_run_python_captures_stdout():
    out = run_python("print(2 + 3)")
    assert out == "5"


def test_run_python_allows_safe_imports():
    out = run_python("import math\nprint(round(math.sqrt(16)))")
    assert out == "4"


def test_run_python_blocks_dangerous_imports():
    out = run_python("import os\nprint(os.listdir('/'))")
    assert "not allowed" in out.lower()


def test_run_python_reports_errors_without_crashing():
    out = run_python("print(1/0)")
    assert "ZeroDivisionError" in out


def test_run_python_times_out():
    out = run_python("while True:\n    pass", timeout=0.3)
    assert "timed out" in out.lower()


def test_read_file_within_sandbox(tmp_path):
    (tmp_path / "note.txt").write_text("hello world")
    reader = make_read_file(str(tmp_path))
    assert "hello world" in reader("note.txt")


def test_read_file_blocks_path_traversal(tmp_path):
    reader = make_read_file(str(tmp_path))
    with pytest.raises(PermissionError):
        reader("../../etc/passwd")


def test_read_file_missing(tmp_path):
    reader = make_read_file(str(tmp_path))
    with pytest.raises(FileNotFoundError):
        reader("nope.txt")


def test_build_tools_exposes_four_tools_with_schemas():
    sink = {}
    tools = build_tools(report_sink=sink)
    names = {t.name for t in tools}
    assert names == {"web_search", "read_file", "run_python", "write_report"}
    for t in tools:
        spec = t.spec()
        assert spec["input_schema"]["type"] == "object"
        assert "properties" in spec["input_schema"]


def test_write_report_populates_sink():
    sink = {}
    tools = build_tools(report_sink=sink)
    wr = next(t for t in tools if t.name == "write_report")
    msg = wr.run(title="Hello", markdown="# Hello\nbody text here")
    assert "saved" in msg.lower()
    assert sink["title"] == "Hello"
    assert "body text" in sink["markdown"]
