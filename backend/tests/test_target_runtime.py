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



def test_sealed_readback_retains_private_mode_and_checks_digest(tmp_path, monkeypatch):
    from qaforge import target_sealed_runtime as sealed
    plan = prepare()
    path = tmp_path / 'launch.json'
    stage_manifest(path, plan.encode(), plan.digest)
    monkeypatch.setattr(sealed, 'PLAN_PATH', path)
    calls = []
    monkeypatch.setattr(sealed, 'sealed_namespace', lambda **kw: calls.append(kw))
    assert sealed.read_staged(plan.digest) == plan.encode()
    assert calls == [{'uid': sealed.UID}]
    assert stat.S_IMODE(path.stat().st_mode) == 0o400
    with pytest.raises(ValueError):
        sealed.read_staged('0' * 64)


@pytest.mark.parametrize('operation', ['install', 'inspect'])
def test_sealed_kernel_role_consumes_exact_input_without_volume(operation, tmp_path, monkeypatch):
    from qaforge import target_sealed_runtime as sealed
    from test_target_kernel import raw, ruleset
    plan = prepare()
    namespace = 'net:[42]'
    checks = []
    monkeypatch.setattr(sealed, 'sealed_namespace', lambda **kw: checks.append(kw))
    monkeypatch.setattr(sealed, 'PRIVATE_DIRS', (str(tmp_path / 'absent'),))
    monkeypatch.setattr(sealed, 'load_manifest', lambda *args: pytest.fail('Privileged role read a volume'))
    snapshot = (b'{"nftables":[]}' if operation == 'install'
                else raw(ruleset(plan.binding.addresses)))
    monkeypatch.setattr(sealed, '_kernel_snapshot', lambda: snapshot)
    commands = []
    monkeypatch.setattr(sealed, '_nft', lambda *args, **kw: commands.append((args, kw)))
    role = getattr(sealed, operation)
    report = role(plan.digest, namespace, plan.encode())
    assert report['manifest_sha256'] == plan.digest
    assert report['external_execution'] is False
    assert report['kernel_verified'] is (operation == 'inspect')
    assert checks == [{'uid': 0, 'capability': sealed.NET_ADMIN, 'expected': namespace}]
    assert len(commands) == (1 if operation == 'install' else 0)
    commands.clear()
    with pytest.raises(ValueError):
        role(plan.digest, namespace, plan.encode() + b' ')
    with pytest.raises(ValueError):
        role('0' * 64, namespace, plan.encode())
    with pytest.raises(ValueError):
        role(plan.digest, namespace, b'x' * (sealed.MAX_PLAN_BYTES + 1))
    assert commands == []
    (tmp_path / 'absent').mkdir()
    with pytest.raises(ValueError):
        role(plan.digest, namespace, plan.encode())
    assert commands == []
