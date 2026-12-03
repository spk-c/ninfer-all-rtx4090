"""Offline validation of native test inventory and CTest JUnit accounting."""
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from native_release_regression import build_targets,validate_inventory,parse_junit


def test_standalone_targets(tmp_path):
    build=tmp_path/"build"
    directory=build/"tests"
    directory.mkdir(parents=True)
    exe=directory/"ninfer_tests.exe"
    exe.touch()
    cases=[{"name":"ninfer_bundled","command":[str(exe),"ninfer_bundled"]},
           {"name":"ninfer_standalone"},
           {"name":"ninfer_script","command":[sys.executable,"fixture.py"]}]
    targets=build_targets(cases,build)
    assert "ninfer_standalone" in targets
    assert "ninfer_bundled" not in targets
    assert "ninfer_script" not in targets
    assert "ninfer_stage_test_runtime_dlls" in targets
    with pytest.raises(ValueError,match="missing executable"):
        validate_inventory(cases,cases,build)
    extra=directory/"ninfer_standalone.exe"
    extra.touch()
    cases[1]["command"]=[str(extra)]
    assert set(validate_inventory(cases,cases,build))=={exe,extra}


def test_script_dependency_checked(tmp_path):
    directory=tmp_path/"tests"
    directory.mkdir()
    tests=[{"name":"interop","command":[sys.executable,"fixture.py",
                                     str(directory/"missing.exe")]}]
    with pytest.raises(ValueError,match="executable argument"):
        validate_inventory(tests,tests,tmp_path)


def test_inventory_change_rejected(tmp_path):
    with pytest.raises(ValueError,match="inventory changed"):
        validate_inventory([{"name":"other"}],[{"name":"original"}],tmp_path)


def test_junit_pass_fail_skip_missing(tmp_path):
    p=tmp_path/"ctest.xml"
    p.write_text("""<testsuite>
      <testcase name="a" time="1" status="run"><system-out>PASS</system-out></testcase>
      <testcase name="b" time="0" status="notrun"><skipped message="artifact missing"/>
      <system-out>no artifact configured</system-out></testcase>
      <testcase name="c" time="2" status="fail"><failure message="exit1"/>
      <system-out>failure detail</system-out></testcase>
      <testcase name="d" time="0" status="notrun"><error message="not runnable"/></testcase>
      </testsuite>""")
    result=parse_junit(p,{"a","b","c","d","e"})
    assert result["recorded"]==4 and result["expected"]==5
    assert result["passed"]==1 and result["skipped"]==1 and result["failed"]==2
    assert result["missing"]==["e"]
    assert result["tests"][1]["reason"]=="artifact missing"
    assert result["tests"][2]["output_tail"]=="failure detail"


@pytest.mark.parametrize("body",[
    '<testcase name="a" status="run"/><testcase name="a" status="run"/>',
    '<testcase name="other" status="run"/>',
    '<testcase name="a" status="notrun"/>',
])
def test_bad_result_rejected(tmp_path,body):
    p=tmp_path/"ctest.xml"
    p.write_text("<testsuite>"+body+"</testsuite>")
    with pytest.raises(ValueError):
        parse_junit(p,{"a"})


def test_missing_stress_alias_resolves_shared_executable(tmp_path):
    cases=[{"name":"ninfer_artifact_selected_upload_stress_test"},
           {"name":"ninfer_artifact_materialization_test"}]
    targets=build_targets(cases,tmp_path)
    assert "ninfer_artifact_materialization_test" in targets
    assert "ninfer_artifact_selected_upload_stress_test" not in targets


def test_unknown_ninja_targets_rejected():
    from native_release_regression import validate_targets
    help_text="ninfer_tests: phony\nninfer_artifact_materialization_test: phony\n"
    validate_targets(["ninfer_tests"],help_text)
    with pytest.raises(ValueError,match="unresolved native build targets"):
        validate_targets(["ninfer_tests","ninfer_missing"],help_text)
