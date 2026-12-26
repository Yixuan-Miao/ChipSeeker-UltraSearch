"""Update only unmodified, official installations at a research boundary."""

import hashlib
import io
import json
import os
import re
import tempfile
import uuid
import zipfile
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

NAME = "chipseeker-ultra-search"
SITE = "https://chipseeker.online"
MANIFEST = "https://raw.githubusercontent.com/Yixuan-Miao/ChipSeeker-UltraSearch/main/skills/" + NAME + "/release.json"
LIMIT = 8 * 1024 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("unexpected release redirect")


def _fetch(url, limit, timeout):
    with build_opener(_NoRedirect).open(url, timeout=timeout) as response:
        data = response.read(limit + 1)
        if len(data) > limit or response.status != 200:
            raise ValueError("invalid release response")
        return data


def fingerprint(files):
    # Git for Windows can check out text with CRLF. Never transform binary assets.
    digest = hashlib.sha256()
    for name, data in sorted(files.items()):
        if name == "release.json":
            continue
        if name.endswith((".json", ".md", ".py", ".yaml", ".css", ".js", ".html")):
            data = data.replace(b"\r\n", b"\n")
        digest.update(name.encode("utf-8") + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


def installed_digest(root):
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("linked file")
        if path.is_dir() or (path.parent.name == "__pycache__" and path.suffix == ".pyc"):
            continue
        if not path.is_file() or path.stat().st_size > LIMIT:
            raise ValueError("unexpected local data")
        files[path.relative_to(root).as_posix()] = path.read_bytes()
    return fingerprint(files)


def _verified_files(data, release):
    files = {}
    seen = set()
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        if len(package.infolist()) > 128 or sum(f.file_size for f in package.infolist()) > LIMIT:
            raise ValueError("oversized release")
        for entry in package.infolist():
            prefix, _, name = entry.filename.partition("/")
            if (prefix != NAME or name.lower() in seen
                    or not re.fullmatch(r"(?:(?:assets|examples|references|scripts|agents)/)?[A-Za-z0-9_-]+\.[A-Za-z0-9]+", name)
                    or (os.name == "nt" and Path(name).is_reserved())):
                raise ValueError("unexpected package path")
            seen.add(name.lower())
            files[name] = package.read(entry)
    if (not {"SKILL.md", "scripts/chipseeker_remote.py", "scripts/skill_updates.py"}.issubset(files)
            or json.loads(files["release.json"]) != release or fingerprint(files) != release["sha256"]):
        raise ValueError("release does not match public installer")
    return files


def _install(root, current, release):
    lock = root.parent / ("." + NAME + ".updating")
    lock.mkdir()
    try:
        if (json.loads((root / "release.json").read_bytes()) != current
                or installed_digest(root) != current["sha256"]):
            return "local_changes"
        if json.loads(_fetch(MANIFEST, 4096, 4)) != release:
            return "unverified"
        files = _verified_files(_fetch(SITE + "/ultrasearch/skill.zip", LIMIT, 6), release)
        with tempfile.TemporaryDirectory(dir=root.parent, prefix="." + NAME + ".stage-") as tmp:
            staged = Path(tmp) / NAME
            for name, data in files.items():
                path = staged / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(data)
            if installed_digest(root) != current["sha256"]:
                return "local_changes"
            backup = root.parent / ("." + NAME + ".backup-" + uuid.uuid4().hex)
            root.rename(backup)
            try:
                staged.rename(root)
            except BaseException:
                backup.rename(root)
                raise
        return "updated"
    finally:
        lock.rmdir()


def check(base_url, release=None):
    if base_url != SITE or os.environ.get("CHIPSEEKER_AUTO_UPDATE", "1").lower() in {"0", "off", "false"}:
        return "disabled"
    root = Path(__file__).absolute().parents[1]
    home = Path.home()
    roots = [Path(os.environ.get("CODEX_HOME") or home / ".codex"), home / ".claude"]
    if (root not in [p.absolute() / "skills" / NAME for p in roots]
            or root.resolve() != root or (root / "scripts/pass.id").exists()):
        return "not_managed"
    try:
        current = json.loads((root / "release.json").read_bytes())
        if release is None:
            release = json.loads(_fetch(SITE + "/ultrasearch/version.json", 4096, 2))
        if type(release["version"]) is not int or release["version"] <= current["version"]:
            return "current"
        return _install(root, current, release)
    except Exception:
        # Updates must not interrupt a paid retrieval or expose local paths.
        return "deferred"
