"""Tests for server-enforced PPT HTML delivery."""
from pathlib import Path
import os
import time

from app.services.ppt_preview_delivery import finalize_ppt_delivery


def _valid_html() -> str:
    return (
        "<!doctype html><html><body><!-- dashi-ppt -->"
        + '<section class="slide">ok</section>' * 20
        + "</body></html>"
    )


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


def test_recovers_one_new_dashi_deck_when_skill_uses_its_own_output_directory(tmp_path):
    output_root = tmp_path / "output"
    expected_index = output_root / "ppt_7_expected" / "ppt" / "index.html"
    actual_index = output_root / "skill_selected_name" / "ppt" / "index.html"
    actual_index.parent.mkdir(parents=True)
    actual_index.write_text(_valid_html(), encoding="utf-8")
    started_at = time.time()

    reply = finalize_ppt_delivery(
        "done",
        expected_index=expected_index,
        task_started_at=started_at,
        renderer=lambda _: None,
    )

    assert reply.endswith(f"FILE_WRITTEN: {actual_index}")


def test_does_not_recover_stale_or_ambiguous_decks(tmp_path):
    output_root = tmp_path / "output"
    expected_index = output_root / "ppt_7_expected" / "ppt" / "index.html"
    stale_index = output_root / "stale" / "ppt" / "index.html"
    stale_index.parent.mkdir(parents=True)
    stale_index.write_text(_valid_html(), encoding="utf-8")
    started_at = time.time()
    os.utime(stale_index, (started_at - 30, started_at - 30))

    stale_reply = finalize_ppt_delivery(
        "done",
        expected_index=expected_index,
        task_started_at=started_at,
        renderer=lambda _: None,
    )
    assert "FILE_WRITTEN" not in stale_reply

    first_index = output_root / "first" / "ppt" / "index.html"
    second_index = output_root / "second" / "ppt" / "index.html"
    for index in (first_index, second_index):
        index.parent.mkdir(parents=True)
        index.write_text(_valid_html(), encoding="utf-8")

    ambiguous_reply = finalize_ppt_delivery(
        "done",
        expected_index=expected_index,
        task_started_at=started_at,
        renderer=lambda _: None,
    )
    assert "FILE_WRITTEN" not in ambiguous_reply
