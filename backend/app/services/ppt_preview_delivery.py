"""Validate and deliver a self-contained Dashi PPT HTML file."""
import subprocess
import tempfile
import re
import json
import logging
from pathlib import Path
from typing import Callable, Optional


DASHI_PROJECT = Path("/root/.hermes/skills/dashi-ppt/project")
SELF_CONTAINED_MARKER = '<meta name="guanku-ppt-self-contained" content="1">'

_INITIAL_SCRIPTS = (
    "assets/imported-theme-runtime.js",
    "assets/vendor/gsap.min.js",
)
_EXPORT_SCRIPTS = (
    "assets/vendor/html-to-image.js",
    "assets/vendor/pptxgen.bundle.js",
    "assets/vendor/editable-pptx-browser.js",
    "assets/vendor/pdf-lib.min.js",
)
_SKIP_ON_MISSING = {*_INITIAL_SCRIPTS, *_EXPORT_SCRIPTS}

logger = logging.getLogger("ppt.preview_delivery")


def _safe_inline_script(source: str) -> str:
    return source.replace("</script", "<\\/script")


def _make_self_contained(index_path: Path) -> None:
    """Inline every runtime needed for offline viewing and PPTX export."""
    html = index_path.read_text(encoding="utf-8", errors="replace")
    deck_dir = index_path.parent
    if SELF_CONTAINED_MARKER in html:
        return

    for relative in _INITIAL_SCRIPTS:
        asset = deck_dir / relative
        if not asset.is_file():
            # Dashi 0.4.5+ may already inline this runtime while rendering.
            continue
        source = _safe_inline_script(asset.read_text(encoding="utf-8", errors="replace"))
        pattern = re.compile(
            rf"<script\s+src=[\"']{re.escape(relative)}[\"']\s*></script>",
            re.IGNORECASE,
        )
        html, count = pattern.subn(lambda _: f"<script>\n{source}\n</script>", html)
        if count != 1 and relative in _SKIP_ON_MISSING:
            # The script tag is absent when the runtime was already inlined.
            continue
        if count != 1:
            raise ValueError(f"could not inline required deck asset: {relative}")

    export_bundle = []
    for relative in _EXPORT_SCRIPTS:
        asset = deck_dir / relative
        if not asset.is_file():
            # Dashi 0.4.5+ may already inline this runtime while rendering.
            continue
        source = _safe_inline_script(asset.read_text(encoding="utf-8", errors="replace"))
        export_bundle.append(f"<!-- inlined {relative} -->\n<script>\n{source}\n</script>")
    marker = "</head>"
    if marker not in html.lower():
        raise ValueError("deck HTML has no head element")
    position = html.lower().index(marker)
    html = (
        html[:position]
        + "\n"
        + SELF_CONTAINED_MARKER
        + "\n"
        + "\n".join(export_bundle)
        + "\n"
        + html[position:]
    )

    # Fonts and decorative icons may remain relative, but must never control
    # slide rendering.  The runtime and export engines above are fully inline.
    index_path.write_text(html, encoding="utf-8")


def _browser_page_test(index_path: Path) -> None:
    """Open the delivered file and reject runtime fallback/error slides."""
    script = r"""
const { chromium } = require('playwright-core');
(async () => {
  const browser = await chromium.launch({headless: true});
  const page = await browser.newPage({viewport: {width: 1440, height: 900}});
  const pageErrors = [];
  page.on('pageerror', error => pageErrors.push(String(error)));
  await page.goto(process.argv[1], {waitUntil: 'networkidle', timeout: 60000});
  await page.waitForTimeout(1500);
  const result = await page.evaluate(() => {
    const slides = [...document.querySelectorAll('section.slide')];
    return {
      slideCount: slides.length,
      bodyText: (document.body.innerText || '').slice(0, 200000),
      slides: slides.map((slide, index) => ({
        index: index + 1,
        text: (slide.innerText || '').trim().slice(0, 5000),
        htmlLength: slide.innerHTML.length
      })),
      runtimeReady: typeof window.__getVisibleSlides === 'function',
      exportReady: Boolean(window.htmlToImage && typeof window.PptxGenJS === 'function' && window.__editablePptxBrowser)
    };
  });
  result.pageErrors = pageErrors;
  process.stdout.write(JSON.stringify(result));
  await browser.close();
})().catch(error => { console.error(error); process.exit(1); });
"""
    result = subprocess.run(
        ["node", "-e", script, index_path.resolve().as_uri()],
        cwd=str(DASHI_PROJECT),
        capture_output=True,
        text=True,
        timeout=90,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise ValueError((result.stderr or "browser validation failed")[-500:])
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("browser validation returned invalid data") from exc

    failure_phrases = ("该页面渲染失败", "内容已跳过", "页面渲染失败", "render failed")
    failure_phrases = failure_phrases + (
        "该页面渲染失败",
        "该页渲染失败",
        "内容已跳过",
        "页面渲染失败",
    )
    failure_phrases = failure_phrases + (
        "该页面渲染失败",
        "该页渲染失败",
        "内容已跳过",
        "页面渲染失败",
    )
    body_text = report.get("bodyText", "")
    failed_slides = [
        slide.get("index")
        for slide in report.get("slides", [])
        if any(phrase.lower() in slide.get("text", "").lower() for phrase in failure_phrases)
        or slide.get("htmlLength", 0) < 20
    ]
    if any(phrase.lower() in body_text.lower() for phrase in failure_phrases) or failed_slides:
        raise ValueError(f"runtime fallback detected on slides: {failed_slides or 'unknown'}")
    if not report.get("slideCount"):
        raise ValueError("browser found no rendered slides")
    if not report.get("runtimeReady"):
        raise ValueError("inlined slide runtime did not initialize")
    if not report.get("exportReady"):
        raise ValueError("inlined PPTX export runtime did not initialize")


def _render_smoke_test(index_path: Path) -> None:
    """Export a temporary PPTX so every HTML slide is rendered headlessly."""
    _make_self_contained(index_path)
    # Validate a copied HTML in an empty directory. This accurately simulates
    # a Feishu recipient opening only the downloaded attachment.
    with tempfile.TemporaryDirectory(prefix="guanku-ppt-offline-") as offline_dir:
        offline_index = Path(offline_dir) / "index.html"
        offline_index.write_bytes(index_path.read_bytes())
        _browser_page_test(offline_index)
    with tempfile.TemporaryDirectory(prefix="guanku-ppt-check-") as temp_dir:
        output = Path(temp_dir) / "render-check.pptx"
        result = subprocess.run(
            [
                "npm",
                "--prefix",
                str(DASHI_PROJECT),
                "run",
                "export:pptx",
                "--",
                str(index_path.parent),
                str(output),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0 or not output.is_file() or output.stat().st_size < 1024:
            detail = (result.stderr or result.stdout or "PPTX render produced no output")[-500:]
            raise ValueError(detail)


def prepare_ppt_html_attachment(index_path: Path) -> None:
    """Mandatory final upload gate for every Dashi PPT HTML attachment."""
    index_path = Path(index_path)
    html = index_path.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"<section\b[^>]*\bclass=[\"'][^\"']*\bslide\b", html, re.IGNORECASE):
        return
    _render_smoke_test(index_path)
    final_html = index_path.read_text(encoding="utf-8", errors="replace")
    if SELF_CONTAINED_MARKER not in final_html:
        # Newer Dashi renderers can produce an inlined deck themselves, without
        # our marker.  Accept it only when the required runtimes are present.
        has_runtime = (
            "importedThemeRuntime" in final_html
            or "window.__renderRuntimeSlide" in final_html
        )
        has_export = (
            "htmlToImage" in final_html
            or "exportEditablePptxInBrowser" in final_html
        )
        if not has_runtime or not has_export:
            raise ValueError("PPT HTML lacks runtime or export scripts")
    if index_path.stat().st_size < 500_000:
        raise ValueError("PPT HTML was not converted to a self-contained attachment")


def _has_slide_markup(html: str) -> bool:
    return bool(
        re.search(
            r"<section\b[^>]*\bclass=[\"'][^\"']*\bslide\b",
            html,
            re.IGNORECASE,
        )
    )


def _is_dashi_deck(index_path: Path) -> bool:
    """Check that a fallback candidate is a rendered Dashi deck, not an arbitrary HTML file."""
    try:
        html = index_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return (
        len(html) >= 500
        and _has_slide_markup(html)
        and (
            "imported-theme-runtime" in html
            or "dashi-ppt" in html.lower()
            or "__getVisibleSlides" in html
        )
    )


def _find_single_recent_deck(expected_index: Path, task_started_at: Optional[float]) -> Optional[Path]:
    """Recover a Dashi deck written to its own output directory after a skill upgrade.

    The model is instructed to use ``expected_index``.  Dashi 0.4.5 can still
    choose a fresh ``output/<deck>/ppt/index.html`` directory.  Only accept a
    single Dashi deck created after this request began; ambiguity is rejected
    rather than risking delivery of another user's file.
    """
    if task_started_at is None:
        return None

    try:
        output_root = expected_index.parents[2]
    except IndexError:
        return None
    if output_root.name != "output" or not output_root.is_dir():
        return None

    # Allow a small timestamp tolerance for filesystems with coarse mtimes.
    not_before = task_started_at - 5
    candidates = []
    for candidate in output_root.glob("*/ppt/index.html"):
        try:
            if candidate.resolve() == expected_index.resolve():
                continue
            if candidate.stat().st_mtime < not_before:
                continue
        except OSError:
            continue
        if _is_dashi_deck(candidate):
            candidates.append(candidate)

    if len(candidates) != 1:
        if candidates:
            logger.warning(
                "PPT fallback rejected ambiguous candidates | expected=%s count=%d",
                expected_index,
                len(candidates),
            )
        return None

    resolved = candidates[0]
    logger.warning(
        "PPT delivery recovered skill-selected output | expected=%s actual=%s",
        expected_index,
        resolved,
    )
    return resolved


def finalize_ppt_delivery(
    reply: str,
    *,
    expected_index: Path,
    task_started_at: Optional[float] = None,
    renderer: Optional[Callable[[Path], None]] = None,
) -> str:
    """Return a safe attachment marker after validating this request's deck."""
    expected_index = Path(expected_index)
    if not expected_index.is_file():
        recovered_index = _find_single_recent_deck(expected_index, task_started_at)
        if recovered_index is None:
            return "任务未完成：未找到本次生成的 PPT HTML，未发送无效文件。"
        expected_index = recovered_index

    html = expected_index.read_text(encoding="utf-8", errors="replace")
    if len(html) < 500 or not _has_slide_markup(html):
        return "任务未完成：HTML 演示文稿结构不完整，未发送损坏文件。"

    try:
        (renderer or prepare_ppt_html_attachment)(expected_index)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return f"任务未完成：HTML 页面渲染校验失败，未发送损坏文件。错误：{str(exc)[-300:]}"

    return f"任务已完成！\nFILE_WRITTEN: {expected_index}"
