"""Regression tests for isolated, expiring PPT preview publishing."""
from app.services import ppt_preview_manager as manager


def test_publish_creates_an_isolated_url_and_schedules_cleanup(tmp_path):
    source = tmp_path / "deck"
    source.mkdir()
    (source / "index.html").write_text("<h1>deck</h1>", encoding="utf-8")
    scheduled = []

    preview = manager.publish_preview(
        source=source,
        preview_root=tmp_path / "previews",
        ttl_seconds=1800,
        cleanup_runner=lambda path, ttl: scheduled.append((path, ttl)),
    )

    assert preview.url.startswith("/ppt/")
    assert preview.url.endswith("/")
    assert preview.token not in {"", "1", "user"}
    assert (preview.directory / "index.html").read_text(encoding="utf-8") == "<h1>deck</h1>"
    assert scheduled == [(preview.directory, 1800)]


def test_publish_rejects_missing_or_non_directory_source(tmp_path):
    try:
        manager.publish_preview(tmp_path / "missing", tmp_path / "previews")
    except ValueError as exc:
        assert "directory" in str(exc)
    else:
        raise AssertionError("missing source must be rejected")
