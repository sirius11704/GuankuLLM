"""Tests for server-enforced PPT HTML delivery."""
from pathlib import Path

from app.services.ppt_preview_delivery import finalize_ppt_delivery


def _valid_html() -> str:
    return "<!doctype html><html><body>" + '<section class="slide">ok</section>' * 20 + "</body></html>"


def test_returns_only_completion_and_file_marker_for_valid_deck(tmp_path):
    index = tmp_path / "ppt" / "index.html"
    index.parent.mkdir()
    index.write_text(_valid_html(), encoding="utf-8")

    reply = finalize_ppt_delivery(
        "预览：http://127.0.0.1:5200/ 是否导出PPT？",
        expected_index=index,
        renderer=lambda _: None,
    )

    assert reply == f"任务已完成！\nFILE_WRITTEN: {index}"


def test_rejects_deck_when_headless_render_fails(tmp_path):
    index = tmp_path / "ppt" / "index.html"
    index.parent.mkdir()
    index.write_text(_valid_html(), encoding="utf-8")

    def fail_render(_):
        raise ValueError("slide 2 failed")

    reply = finalize_ppt_delivery("完成", expected_index=index, renderer=fail_render)

    assert "任务未完成" in reply
    assert "FILE_WRITTEN" not in reply
