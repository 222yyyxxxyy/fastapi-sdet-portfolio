import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from qa_triage.analysis import analyze
from qa_triage.cli import main
from qa_triage.markdown import make_markdown


FIXTURES = Path(__file__).parent / "fixtures"
HISTORICAL = FIXTURES / "historical"
SIMULATED = FIXTURES / "simulated"
SIMULATED_ID = "qa_tests.test_api::test_unknown_item_returns_not_found"


def report(path, cases):
    """在测试临时目录中生成模拟报告。"""
    suite = ET.Element("testsuite", name="模拟")
    for name, status, message, exception_type in cases:
        case = ET.SubElement(suite, "testcase", classname="qa.sample", name=name)
        if status:
            ET.SubElement(case, status, message=message, type=exception_type)
    ET.ElementTree(suite).write(path, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("filenames", "expected_count"), [
        (["api.xml"], 9),
        (["ui.xml"], 3),
        (["api.xml", "ui.xml"], 12),
        (["regression.xml"], 12),
    ],
)
def test_historical_reports(filenames, expected_count):
    result = analyze([HISTORICAL / filename for filename in filenames], None)
    assert result["current"]["counts"] == {
        "total": expected_count, "passed": expected_count, "failed": 0, "error": 0, "skipped": 0,
    }
    assert result["baseline"] is None
    assert result["changes"] is None
    assert result["warnings"] == []
    markdown = make_markdown(result)
    assert "无基线" in markdown
    assert "状态变化" not in markdown


def test_historical_mixed_directory_and_file_on_each_side():
    split = [HISTORICAL / "api.xml", HISTORICAL / "ui.xml"]
    result = analyze([HISTORICAL], [*split, HISTORICAL / "regression.xml"])
    assert result["current"]["counts"]["total"] == result["baseline"]["counts"]["total"] == 12
    assert all(not items for items in result["changes"].values())
    for side in ("本次报告", "上次报告"):
        warnings = [line for line in result["warnings"] if line.startswith(side)]
        assert len(warnings) == 12
        assert all("重复用例" in warning and "结果冲突" not in warning for warning in warnings)


def test_duplicate_file_argument_is_reported_once():
    path = HISTORICAL / "regression.xml"
    result = analyze([path, path], None)
    assert result["current"]["counts"]["total"] == 12
    assert len(result["warnings"]) == 1
    assert "报告路径重复" in result["warnings"][0]


def test_same_id_conflict_keeps_error_and_preserves_parameters(tmp_path):
    first = report(tmp_path / "a.xml", [
        ("test_case[value]", None, "", ""),
        ("test_case[other]", "skipped", "模拟跳过", ""),
    ])
    second = report(tmp_path / "b.xml", [
        ("test_case[value]", "failure", "assert 模拟断言", ""),
        ("test_case[value]", "error", "模拟连接被拒绝", ""),
        ("test_case[other]", None, "", ""),
    ])
    result = analyze([first, second], None)
    assert result["current"]["counts"] == {
        "total": 2, "passed": 0, "failed": 0, "error": 1, "skipped": 1,
    }
    cases = {case["id"]: case for case in result["current"]["cases"]}
    assert cases["qa.sample::test_case[value]"]["hint"]["category"] == "环境"
    assert cases["qa.sample::test_case[other]"]["status"] == "skipped"
    assert len(result["warnings"]) == 2
    assert all("重复用例，结果冲突" in message for message in result["warnings"])


def test_scope_rename_missing_and_skip(tmp_path):
    prior_run = tmp_path / "20261225T060817910-local-regression"
    current_run = tmp_path / "20261225T060915870-local-drill"
    prior_run.mkdir()
    current_run.mkdir()
    prior = report(prior_run / "old.xml", [
        ("test_old_name", "failure", "模拟失败", ""),
        ("test_will_skip", "failure", "模拟失败", ""),
        ("test_will_pass", "error", "模拟错误", ""),
        ("test_persists", "error", "模拟错误", ""),
    ])
    current = report(current_run / "new.xml", [
        ("test_new_name", "failure", "assert 模拟断言", ""),
        ("test_will_skip", "skipped", "模拟跳过", ""),
        ("test_will_pass", None, "", ""),
        ("test_persists", "failure", "assert 模拟断言", ""),
    ])
    result = analyze([current], [prior])
    assert result["changes"] == {
        "new_failures": ["qa.sample::test_new_name"],
        "persistent_failures": ["qa.sample::test_persists"],
        "recovered": ["qa.sample::test_will_pass"],
        "added": ["qa.sample::test_new_name"],
        "removed": ["qa.sample::test_old_name"],
    }
    assert result["current"]["skipped"] == ["qa.sample::test_will_skip"]
    assert "改名" in result["warnings"][0]
    assert "local/drill" in result["warnings"][1]
    assert "## 本次跳过" in make_markdown(result)


@pytest.mark.parametrize(
    ("message", "exception_type", "expected"), [
        ("AssertionError: 模拟按钮缺失\nCall log: with timeout 1000ms", "", "断言"),
        ("assert 500 == 404", "", "断言"),
        ("模拟异常", "builtins.AssertionError", "断言"),
        ("Locator.click: Timeout 30000ms exceeded.", "", "超时"),
        ("模拟异常", "httpx.ReadTimeout", "超时"),
        ("[WinError 10061] 模拟连接拒绝", "", "环境"),
        ("模拟数据库错误", "psycopg.OperationalError", "环境"),
        ("BrowserType.launch: Executable doesn't exist", "", "环境"),
        ("ValueError: 模拟输入错误", "", "未知"),
        ("", "", "未知"),
    ],
)
def test_failure_categories(tmp_path, message, exception_type, expected):
    path = report(tmp_path / "simulated.xml", [("test_sample", "failure", message, exception_type)])
    hint = analyze([path], None)["current"]["cases"][0]["hint"]
    assert hint["category"] == expected
    assert hint["message"]


def test_failure_rule_finds_error_in_detail_if_message_is_generic(tmp_path):
    path = tmp_path / "simulated.xml"
    path.write_text(
        '<testsuite><!-- 模拟 --><testcase classname="qa.sample" name="test_setup">'
        '<error message="setup failed">E TimeoutError: simulated dependency delay</error>'
        '</testcase></testsuite>',
        encoding="utf-8",
    )
    case = analyze([path], None)["current"]["cases"][0]
    assert case["status"] == "error"
    assert case["hint"]["category"] == "超时"


def test_current_run_evidence_and_properties(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run = tmp_path / "artifacts" / "runs" / "20261225T060915870-local-drill"
    folder = run / "playwright" / "case-chromium"
    folder.mkdir(parents=True)
    unrelated = run.parent / "unrelated"
    unrelated.mkdir()
    unrelated_trace = unrelated / "trace.zip"
    unrelated_trace.touch()
    screenshot = folder / "test-failed-1.png"
    trace = folder / "trace.zip"
    unlinked_screenshot = folder / "test-failed-2.png"
    log = run / "server.log"
    for path in (screenshot, trace, unlinked_screenshot, log):
        path.touch()

    suite = ET.Element("testsuite")
    case = ET.SubElement(suite, "testcase", classname="qa.sample", name="test_sample[chromium]")
    props = ET.SubElement(case, "properties")
    for kind, value in [
        ("playwright_screenshot", str(screenshot.relative_to(tmp_path)).replace("/", "\\")),
        ("playwright_trace", trace.relative_to(run).as_posix()),
        ("playwright_trace", str(unrelated_trace)),
        ("playwright_screenshot", "playwright/absent.png"),
    ]:
        ET.SubElement(props, "property", name=kind, value=value)
    ET.SubElement(case, "failure", message="AssertionError: 模拟故障")
    ET.ElementTree(suite).write(run / "ui.xml", encoding="utf-8")
    elsewhere = tmp_path / "other-working-directory"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    result = analyze([run], None)
    assert result["current"]["cases"][0]["evidence"] == [
        {"kind": "screenshot", "path": screenshot.as_posix()},
        {"kind": "trace", "path": trace.as_posix()},
    ]
    assert {item["path"] for item in result["current"]["evidence"]} == {
        path.as_posix() for path in (screenshot, trace, unlinked_screenshot, log)
    }
    markdown = make_markdown(result)
    assert markdown.count(screenshot.as_posix()) == 1
    assert log.as_posix() in markdown


@pytest.mark.parametrize(
    ("content", "expected"), [
        ("<testsuites>", "XML 格式错误"),
        ("", "XML 格式错误"),
        ('<?xml version="1.0" encoding="unrecognized"?><testsuite />', "XML 格式错误"),
        ("<html />", "JUnit 根元素"),
        ('<testsuite><testcase classname="qa.sample" /></testsuite>', "缺少 name"),
    ],
)
def test_invalid_xml_exits_2(tmp_path, capsys, content, expected):
    path = tmp_path / "simulated-invalid.xml"
    path.write_text(content, encoding="utf-8")
    assert main(["--current", str(path)]) == 2
    captured = capsys.readouterr()
    assert expected in captured.err
    assert path.name in captured.err
    assert not captured.out


@pytest.mark.parametrize("missing", [True, False])
def test_missing_path_or_xml_directory_exits_2(tmp_path, capsys, missing):
    path = tmp_path / "missing.xml" if missing else tmp_path
    assert main(["--current", str(path)]) == 2
    assert ("不存在" if missing else "目录没有 XML") in capsys.readouterr().err


def test_valid_empty_report_is_accepted_with_warning(tmp_path, capsys):
    path = report(tmp_path / "simulated-empty.xml", [])
    assert main(["--current", str(path), "--json", "-"]) == 0
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["current"]["counts"]["total"] == 0
    assert "空报告" in result["warnings"][0]


def test_namespaced_report_accepts_missing_classname_and_keeps_full_id(tmp_path):
    path = tmp_path / "simulated.xml"
    path.write_text(
        '<testsuite xmlns="urn:junit" tests="999"><testcase name="test_unicode[条目]" /></testsuite>',
        encoding="utf-8",
    )
    result = analyze([path], None)
    assert result["current"]["counts"]["total"] == 1
    assert result["current"]["cases"][0]["id"] == "::test_unicode[条目]"
    assert "缺少 classname" in result["warnings"][0]


def test_simulated_failure_lifecycle(tmp_path):
    first, second, third = sorted(SIMULATED.glob("*.xml"))
    baseline_root = ET.parse(third).getroot()
    baseline_root.set("name", "模拟初始通过")
    baseline = tmp_path / "simulated-baseline.xml"
    ET.ElementTree(baseline_root).write(baseline, encoding="utf-8")

    for now, prior, change in [
        (first, baseline, "new_failures"),
        (second, first, "persistent_failures"),
        (third, second, "recovered"),
    ]:
        result = analyze([now], [prior])
        assert result["current"]["counts"]["total"] == result["baseline"]["counts"]["total"] == 25
        assert result["changes"][change] == [SIMULATED_ID]
        assert all(not items for key, items in result["changes"].items() if key != change)
        assert result["warnings"] == []


def test_exit_gate_writes_both_formats(tmp_path):
    first, second, third = sorted(SIMULATED.glob("*.xml"))
    markdown = tmp_path / "summary.md"
    json_output = tmp_path / "summary.json"
    for path, baseline, expected in [
        (first, third, 1),
        (second, first, 0),
        (third, second, 0),
    ]:
        assert main([
            "--current", str(path), "--baseline", str(baseline), "--fail-on-new-failure",
            "--markdown", str(markdown), "--json", str(json_output),
        ]) == expected
        assert "## 状态变化" in markdown.read_text(encoding="utf-8")
        assert json.loads(json_output.read_text(encoding="utf-8"))["current"]["counts"]["total"] == 25


def test_default_exit_is_zero_for_new_failure(capsys):
    first, _, third = sorted(SIMULATED.glob("*.xml"))
    assert main(["--current", str(first), "--baseline", str(third)]) == 0
    assert "新增失败 1 条" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("options", "expected"), [
        (["--fail-on-new-failure"], "需要 --baseline"),
        (["--markdown", "-", "--json", "-"], "不能同时"),
    ],
)
def test_argument_errors(capsys, options, expected):
    with pytest.raises(SystemExit) as error:
        main(["--current", str(HISTORICAL / "api.xml"), *options])
    assert error.value.code == 2
    assert expected in capsys.readouterr().err


def test_cannot_overwrite_input_report(tmp_path, capsys):
    path = report(tmp_path / "simulated.xml", [])
    before = path.read_bytes()
    assert main(["--current", str(path), "--markdown", str(path)]) == 2
    assert "同路径" in capsys.readouterr().err
    assert path.read_bytes() == before


def test_output_write_error_exits_2(tmp_path, capsys):
    path = report(tmp_path / "simulated.xml", [])
    assert main(["--current", str(path), "--json", str(tmp_path / "missing" / "summary.json")]) == 2
    assert "summary.json" in capsys.readouterr().err
