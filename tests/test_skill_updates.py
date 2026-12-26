import importlib.util
import io
import json
import zipfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1] / "skills/chipseeker-ultra-search"
SPEC = importlib.util.spec_from_file_location("updates", ROOT / "scripts/skill_updates.py")
updates = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(updates)


def test_public_release_matches_tree():
    release = json.loads((ROOT / "release.json").read_bytes())
    assert release["sha256"] == updates.installed_digest(ROOT)
    assert updates.fingerprint({"a.py": b"a\r\n"}) == updates.fingerprint({"a.py": b"a\n"})


@pytest.fixture
def install(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    monkeypatch.delenv("CHIPSEEKER_AUTO_UPDATE", raising=False)
    root = tmp_path / "skills" / updates.NAME
    (root / "scripts").mkdir(parents=True)
    client = root / "scripts/chipseeker_remote.py"
    monkeypatch.setattr(updates, "__file__", str(root / "scripts/skill_updates.py"))
    client.write_bytes(b"previous")
    (root / "release.json").write_text(json.dumps({"version": 1, "sha256": updates.installed_digest(root)}))
    files = {"SKILL.md": b"rules", "scripts/chipseeker_remote.py": b"new", "scripts/skill_updates.py": b"updater"}
    release = {"version": 2, "sha256": updates.fingerprint(files)}
    manifest = json.dumps(release).encode()
    files["release.json"] = manifest

    def fetch(url, limit, timeout):
        if url in {updates.MANIFEST, updates.SITE + "/ultrasearch/version.json"}:
            return manifest
        assert url == updates.SITE + "/ultrasearch/skill.zip"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as package:
            for path, data in files.items():
                package.writestr(updates.NAME + "/" + path, data)
        return buf.getvalue()

    monkeypatch.setattr(updates, "_fetch", fetch)
    return root, client, release, files


def test_normal_install_with_backup_and_no_downgrade(install):
    root, client, release, files = install
    assert updates.check(updates.SITE) == "updated"
    assert client.read_bytes() == b"new"
    backup, = root.parent.glob(".*.backup-*")
    assert (backup / "scripts/chipseeker_remote.py").read_bytes() == b"previous"
    assert updates.check(updates.SITE, {"version": 1}) == "current"
    assert updates.check(updates.SITE, release) == "current"


@pytest.mark.parametrize("path", ["../file", "scripts/../../file", "scripts/chipseeker_remote.py", "C:/file", "scripts\\win.py"])
def test_invalid_or_tampered_archive_keeps_old_install(install, path):
    root, client, release, files = install
    files[path] = b"changed"
    assert updates.check(updates.SITE, release) == "deferred"
    assert client.read_bytes() == b"previous"
    assert not (root.parent / "file").exists()


def test_offline_customized_trial_and_opt_out(install, monkeypatch):
    root, client, release, files = install
    assert updates.check("https://other.invalid", release) == "disabled"
    assert updates.check(updates.SITE, dict(release, sha256="0"*64)) == "unverified"
    monkeypatch.setattr(updates, "_fetch", lambda *_: pytest.fail("unexpected download"))
    (root / "notes.txt").write_bytes(b"user data")
    assert updates.check(updates.SITE, release) == "local_changes"
    (root / "scripts/pass.id").touch()
    assert updates.check(updates.SITE, release) == "not_managed"
    monkeypatch.setenv("CHIPSEEKER_AUTO_UPDATE", "0")
    assert updates.check(updates.SITE) == "disabled"


def test_network_error_or_swap_failure_is_recoverable(install, monkeypatch):
    root, client, release, files = install
    original = Path.rename

    def rename(path, target):
        if ".stage-" in str(path.parent):
            raise PermissionError
        return original(path, target)
    monkeypatch.setattr(Path, "rename", rename)
    assert updates.check(updates.SITE, release) == "deferred"
    assert client.read_bytes() == b"previous"
    def offline(*_):
        raise TimeoutError
    monkeypatch.setattr(updates, "_fetch", offline)
    assert updates.check(updates.SITE) == "deferred"
    assert client.read_bytes() == b"previous"
