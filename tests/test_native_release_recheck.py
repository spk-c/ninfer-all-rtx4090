"""CPU checks for bounded native rechecks without changing the original results."""
from pathlib import Path
import hashlib
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bench/agentic_ab"))
from native_release_recheck import select, verify_artifacts


def inventory():
    return [{"name":"short"},{"name":"long","properties":[{"name":"TIMEOUT","value":1800}]},
            {"name":"wide","properties":[{"name":"TIMEOUT","value":7200}]}]


def test_bounded_selection_respects_explicit_timeout():
    assert select(inventory(),["short"],1500,3000)==["short"]
    assert select(inventory(),["long"],1500,3000)==["long"]
    with pytest.raises(ValueError,match="exceeds bounded"):
        select(inventory(),["short","long"],1500,3000)
    with pytest.raises(ValueError,match="exceeds bounded"):
        select(inventory(),["wide"],1500,3000)


@pytest.mark.parametrize("names",[[],["unknown"],["short","short"]])
def test_bad_selection(names):
    with pytest.raises(ValueError,match="selection"):
        select(inventory(),names,1500,3000)


def test_frozen_hashes(tmp_path):
    p=tmp_path/"test.exe"
    p.write_bytes(b"fixture")
    hashes={"test.exe":hashlib.sha256(b"fixture").hexdigest()}
    verify_artifacts(tmp_path,hashes)
    p.write_bytes(b"changed")
    with pytest.raises(ValueError,match="changed"):
        verify_artifacts(tmp_path,hashes)
    p.unlink()
    with pytest.raises(ValueError,match="missing"):
        verify_artifacts(tmp_path,hashes)


def test_empty_manifest(tmp_path):
    with pytest.raises(ValueError,match="empty"):
        verify_artifacts(tmp_path,{})


def test_explicit_aggregate_cap_does_not_shorten_individual_limits():
    assert select(inventory(),["short","long"],1500,3000,True)==["short","long"]
    with pytest.raises(ValueError,match="exceeds bounded"):
        select(inventory(),["wide"],1500,3000,True)
