"""Bytes from a repository to `<root>/raw/<repository>/<record>/<file>`, verified against the repository's
checksum. Idempotent: a file already on disk with the expected size and checksum is not fetched again."""

import hashlib
from pathlib import Path

import httpx

from bojagi.intake._resolve import IntakeError, RemoteFile


class TooLarge(IntakeError):
    pass


def _md5(path: Path) -> str:
    h = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _complete(path: Path, f: RemoteFile) -> bool:
    if not path.exists() or (f.size is not None and path.stat().st_size != f.size):
        return False
    return f.md5 is None or _md5(path) == f.md5


def fetch(client: httpx.Client, f: RemoteFile, dest: Path, *, max_bytes: int) -> bool:
    """True when bytes were downloaded, False when the verified file was already there."""
    if _complete(dest, f):
        return False
    if f.size is not None and f.size > max_bytes:
        raise TooLarge(f"{f.name}: {f.size:,} bytes is over the {max_bytes:,} byte limit")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".partial")
    got = 0
    with client.stream("GET", f.url, follow_redirects=True) as r, part.open("wb") as out:
        r.raise_for_status()
        for chunk in r.iter_bytes(1 << 20):
            got += len(chunk)
            if got > max_bytes:
                out.close()
                part.unlink()
                raise TooLarge(f"{f.name}: over the {max_bytes:,} byte limit while downloading")
            out.write(chunk)
    if f.md5 is not None and (have := _md5(part)) != f.md5:
        part.unlink()
        raise IntakeError(
            f"{f.name}: checksum mismatch (repository md5 {f.md5}, downloaded {have})"
        )
    part.replace(dest)
    return True
