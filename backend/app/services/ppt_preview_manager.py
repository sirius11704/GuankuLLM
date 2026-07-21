"""Publish isolated, short-lived static previews for generated PPT decks."""
import argparse
import secrets
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional


DEFAULT_PREVIEW_ROOT = Path("/var/lib/guanku/ppt-previews")
DEFAULT_TTL_SECONDS = 30 * 60


@dataclass(frozen=True)
class PublishedPreview:
    """The opaque URL and server directory for one published presentation."""

    token: str
    directory: Path
    url: str


CleanupRunner = Callable[[Path, int], None]


def _schedule_cleanup(directory: Path, ttl_seconds: int) -> None:
    """Start an isolated cleanup process without involving a shell."""
    subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "cleanup",
            "--directory",
            str(directory),
            "--delay-seconds",
            str(ttl_seconds),
        ],
        close_fds=True,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def publish_preview(
    source: Path,
    preview_root: Path = DEFAULT_PREVIEW_ROOT,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    cleanup_runner: Optional[CleanupRunner] = None,
) -> PublishedPreview:
    """Copy a rendered deck to an opaque URL path and arrange its expiry."""
    source = Path(source)
    preview_root = Path(preview_root)
    if not source.is_dir():
        raise ValueError("preview source must be an existing directory")
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be positive")

    preview_root.mkdir(mode=0o750, parents=True, exist_ok=True)
    for _ in range(10):
        token = secrets.token_urlsafe(24)
        destination = preview_root / token
        try:
            shutil.copytree(source, destination, copy_function=shutil.copy2)
        except FileExistsError:
            continue
        url = f"/ppt/{token}/"
        preview = PublishedPreview(token=token, directory=destination, url=url)
        (cleanup_runner or _schedule_cleanup)(destination, ttl_seconds)
        return preview
    raise RuntimeError("could not allocate a unique preview URL")


def _cleanup(directory: Path, delay_seconds: int) -> None:
    time.sleep(delay_seconds)
    shutil.rmtree(directory, ignore_errors=True)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    publish = commands.add_parser("publish")
    publish.add_argument("--source", required=True, type=Path)
    publish.add_argument("--preview-root", type=Path, default=DEFAULT_PREVIEW_ROOT)
    publish.add_argument("--ttl-seconds", type=int, default=DEFAULT_TTL_SECONDS)
    cleanup = commands.add_parser("cleanup")
    cleanup.add_argument("--directory", required=True, type=Path)
    cleanup.add_argument("--delay-seconds", required=True, type=int)
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    if args.command == "cleanup":
        _cleanup(args.directory, args.delay_seconds)
        return 0
    preview = publish_preview(args.source, args.preview_root, args.ttl_seconds)
    print(f"PREVIEW_URL: {preview.url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
