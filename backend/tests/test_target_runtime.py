from hashlib import sha256
from pathlib import Path
import stat

import pytest
from qaforge.target_runtime import load_manifest, stage_manifest
from test_target_launch import prepare


def test_stage_and_load_exact_plan(tmp_path):
    plan = prepare()
    path = tmp_path / 'launch.json'
    assert stage_manifest(path, plan.encode(), plan.digest) == plan
    assert path.read_bytes() == plan.encode()
    assert stat.S_IMODE(path.stat().st_mode) == 0o400
    assert load_manifest(path, plan.digest) == plan
    with pytest.raises(FileExistsError):
        stage_manifest(path, plan.encode(), plan.digest)


@pytest.mark.parametrize('bad', [b'', b'x', b'x'*65537])
def test_invalid_stage_leaves_no_file(tmp_path, bad):
    path = tmp_path / 'launch.json'
    with pytest.raises(ValueError):
        stage_manifest(path, bad, sha256(bad).hexdigest())
    assert not path.exists()


def test_digest_mismatch_and_changed_bytes(tmp_path):
    plan = prepare()
    path = tmp_path / 'launch.json'
    with pytest.raises(ValueError):
        stage_manifest(path, plan.encode(), '0'*64)
    path.write_bytes(plan.encode() + b' ')
    with pytest.raises(ValueError):
        load_manifest(path, plan.digest)


def test_never_overwrite_link(tmp_path):
    plan = prepare()
    target = tmp_path / 'target'
    target.write_bytes(b'unchanged')
    link = tmp_path / 'launch.json'
    link.symlink_to(target)
    with pytest.raises(FileExistsError):
        stage_manifest(link, plan.encode(), plan.digest)
    assert target.read_bytes() == b'unchanged'
