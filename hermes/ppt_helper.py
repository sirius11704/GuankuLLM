"""
PPT Helper — python-pptx 封装库，供 Hermes Agent 调用。

设计目标：将 LLM 手写 200 行 python-pptx 代码降低到 15-20 行调用。
提供：主题系统、常用幻灯片模式、图表生成、格式诊断与修复。

用法示例（生成新 PPT）:
    from ppt_helper import PPTBuilder, Theme, ChartHelper
    ppt = PPTBuilder(Theme.PROFESSIONAL_BLUE)
    ppt.add_cover("东城区体育产业发展潜力分析报告", "2026年7月 · 诚崽咨询")
    ppt.add_toc(["产业现状", "政策环境", "市场需求", "发展建议"])
    ppt.add_section("一、产业现状")
    ppt.add_content_slide("体育产业规模持续增长",
        ["2025年产业规模达1200亿元", "年均增长率15.3%", "占GDP比重逐年提升"])
    ppt.add_chart_slide("营收增长趋势（2019-2025）",
        ChartHelper.bar(["2019","2020","2021","2022","2023","2024","2025"],
                        [580,620,720,850,950,1080,1200], "营收（亿元）"))
    ppt.add_summary(["产业前景广阔，建议加大投入", "政策支持力度持续增强"])
    ppt.save("/output/report.pptx")

用法示例（修复已有 PPT）:
    from ppt_helper import FormatDoctor
    doctor = FormatDoctor("/input/ugly.pptx")
    issues = doctor.diagnose()
    doctor.fix_all()
    doctor.save("/output/beautiful.pptx")
"""

from __future__ import annotations

import io
import logging
import os
from collections import Counter
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Optional, Union

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Cm, Emu, Inches, Pt

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════
# 颜色工具
# ═══════════════════════════════════════════════════════════════════


def rgb(r: int, g: int, b: int) -> RGBColor:
    """RGBColor(r, g, b) 快捷构造"""
    return RGBColor(r, g, b)


def hex_to_rgb(h: str) -> RGBColor:
    """#RRGGBB → RGBColor"""
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# ═══════════════════════════════════════════════════════════════════
# 主题系统
# ═══════════════════════════════════════════════════════════════════


@dataclass
class ThemeColors:
    """配色方案"""
    name: str
    primary: RGBColor
    primary_dark: RGBColor
    accent: RGBColor
    background: RGBColor
    title_text: RGBColor
    body_text: RGBColor
    subtitle_text: RGBColor
    table_header_bg: RGBColor
    table_border: RGBColor
    chart_colors: list[RGBColor] = field(default_factory=list)

    def chart_color(self, index: int) -> RGBColor:
        if self.chart_colors:
            return self.chart_colors[index % len(self.chart_colors)]
        return self.accent


class Theme:
    """预置主题"""

    PROFESSIONAL_BLUE = ThemeColors(
        name="专业深蓝",
        primary=rgb(0, 51, 102),
        primary_dark=rgb(0, 32, 64),
        accent=rgb(212, 175, 55),
        background=rgb(248, 249, 250),
        title_text=rgb(255, 255, 255),
        body_text=rgb(33, 37, 41),
        subtitle_text=rgb(108, 117, 125),
        table_header_bg=rgb(0, 51, 102),
        table_border=rgb(200, 200, 200),
        chart_colors=[rgb(0, 51, 102), rgb(212, 175, 55), rgb(52, 152, 219),
                      rgb(231, 76, 60), rgb(46, 204, 113), rgb(155, 89, 182)],
    )

    GOVERNMENT_RED = ThemeColors(
        name="政务红",
        primary=rgb(139, 0, 0),
        primary_dark=rgb(100, 0, 0),
        accent=rgb(218, 165, 32),
        background=rgb(255, 255, 255),
        title_text=rgb(255, 255, 255),
        body_text=rgb(51, 51, 51),
        subtitle_text=rgb(128, 128, 128),
        table_header_bg=rgb(139, 0, 0),
        table_border=rgb(180, 180, 180),
        chart_colors=[rgb(139, 0, 0), rgb(218, 165, 32), rgb(52, 152, 219),
                      rgb(46, 204, 113), rgb(230, 126, 34), rgb(142, 68, 173)],
    )

    MODERN_GRAY = ThemeColors(
        name="现代灰",
        primary=rgb(44, 62, 80),
        primary_dark=rgb(30, 39, 46),
        accent=rgb(41, 128, 185),
        background=rgb(250, 250, 250),
        title_text=rgb(255, 255, 255),
        body_text=rgb(52, 73, 94),
        subtitle_text=rgb(149, 165, 166),
        table_header_bg=rgb(44, 62, 80),
        table_border=rgb(189, 195, 199),
        chart_colors=[rgb(44, 62, 80), rgb(41, 128, 185), rgb(39, 174, 96),
                      rgb(231, 76, 60), rgb(243, 156, 18), rgb(142, 68, 173)],
    )

    FRESH_GREEN = ThemeColors(
        name="清爽绿",
        primary=rgb(0, 77, 64),
        primary_dark=rgb(0, 51, 43),
        accent=rgb(0, 150, 136),
        background=rgb(248, 251, 249),
        title_text=rgb(255, 255, 255),
        body_text=rgb(33, 37, 41),
        subtitle_text=rgb(108, 117, 125),
        table_header_bg=rgb(0, 77, 64),
        table_border=rgb(200, 210, 205),
        chart_colors=[rgb(0, 77, 64), rgb(0, 150, 136), rgb(76, 175, 80),
                      rgb(255, 193, 7), rgb(33, 150, 243), rgb(156, 39, 176)],
    )

    @classmethod
    def get(cls, name: str) -> ThemeColors:
        mapping = {
            "professional_blue": cls.PROFESSIONAL_BLUE,
            "government_red": cls.GOVERNMENT_RED,
            "modern_gray": cls.MODERN_GRAY,
            "fresh_green": cls.FRESH_GREEN,
            "专业深蓝": cls.PROFESSIONAL_BLUE,
            "政务红": cls.GOVERNMENT_RED,
            "现代灰": cls.MODERN_GRAY,
            "清爽绿": cls.FRESH_GREEN,
        }
        return mapping.get(name.lower().replace(" ", "_"), cls.PROFESSIONAL_BLUE)


# ═══════════════════════════════════════════════════════════════════
# 图表生成器
# ═══════════════════════════════════════════════════════════════════

plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "WenQuanYi Micro Hei",
                                    "Noto Sans CJK SC", "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


class ChartHelper:
    """生成 matplotlib 图表 PNG 字节流，直接嵌入 PPTX。

    所有方法返回 io.BytesIO。
    """

    DEFAULT_FIGSIZE = (8.0, 4.8)
    DEFAULT_DPI = 150
    CHART_STYLE = "seaborn-v0_8-whitegrid"

    @staticmethod
    def _create_figure(figsize=None, dpi=None):
        figsize = figsize or ChartHelper.DEFAULT_FIGSIZE
        dpi = dpi or ChartHelper.DEFAULT_DPI
        try:
            plt.style.use(ChartHelper.CHART_STYLE)
        except Exception:
            pass
        fig, ax = plt.subplots(figsize=figsize, dpi=dpi)
        return fig, ax

    @staticmethod
    def _finalize(fig, ax, title="", xlabel="", ylabel="",
                  accent_color="#003366") -> io.BytesIO:
        ax.set_title(title, fontsize=14, fontweight="bold", color=accent_color, pad=12)
        if xlabel:
            ax.set_xlabel(xlabel, fontsize=10)
        if ylabel:
            ax.set_ylabel(ylabel, fontsize=10)
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=fig.dpi, bbox_inches="tight",
                     facecolor="white", edgecolor="none")
        buf.seek(0)
        plt.close(fig)
        return buf

    @classmethod
    def bar(cls, labels, values, title="", xlabel="", ylabel="",
            color="#003366", horizontal=False, figsize=None) -> io.BytesIO:
        """柱状图。labels: X轴标签, values: 数值列表"""
        fig, ax = cls._create_figure(figsize)
        if horizontal:
            ax.barh(labels, values, color=color, edgecolor="white", height=0.6)
        else:
            bars = ax.bar(labels, values, color=color, edgecolor="white", width=0.6)
            for b in bars:
                h = b.get_height()
                ax.text(b.get_x() + b.get_width() / 2, h + max(values) * 0.01,
                        f"{h:.1f}", ha="center", va="bottom", fontsize=9)
        return cls._finalize(fig, ax, title, xlabel, ylabel, color)

    @classmethod
    def grouped_bar(cls, categories, groups, title="", xlabel="", ylabel="",
                    colors=None, figsize=None) -> io.BytesIO:
        """分组柱状图。groups: {"系列名": [值...], ...}"""
        fig, ax = cls._create_figure(figsize)
        n_groups = len(categories)
        n_series = len(groups)
        default_colors = ["#003366", "#D4AF37", "#3498DB", "#E74C3C", "#2ECC71"]
        colors = colors or default_colors[:n_series]
        bar_w = 0.8 / n_series
        x = np.arange(n_groups)
        for i, (name, vals) in enumerate(groups.items()):
            offset = (i - n_series / 2 + 0.5) * bar_w
            ax.bar(x + offset, vals, bar_w * 0.9, label=name, color=colors[i % len(colors)],
                   edgecolor="white")
        ax.set_xticks(x)
        ax.set_xticklabels(categories)
        ax.legend(fontsize=9)
        return cls._finalize(fig, ax, title, xlabel, ylabel)

    @classmethod
    def line(cls, x, y, title="", xlabel="", ylabel="",
             color="#003366", marker="o", fill=False, figsize=None) -> io.BytesIO:
        """折线图"""
        fig, ax = cls._create_figure(figsize)
        ax.plot(x, y, color=color, marker=marker, linewidth=2.5, markersize=8)
        if fill:
            ax.fill_between(range(len(y)) if isinstance(x[0], str) else x,
                            y, alpha=0.15, color=color)
        for i, (xi, yi) in enumerate(zip(x if isinstance(x[0], str) else range(len(y)), y)):
            ax.annotate(f"{yi:.1f}", (xi, yi), textcoords="offset points",
                        xytext=(0, 12), ha="center", fontsize=9)
        return cls._finalize(fig, ax, title, xlabel, ylabel, color)

    @classmethod
    def pie(cls, labels, values, title="", colors=None, explode=None,
            figsize=None) -> io.BytesIO:
        """饼图"""
        fig, ax = cls._create_figure(figsize or (7.0, 5.5))
        default_colors = ["#003366", "#D4AF37", "#3498DB", "#E74C3C", "#2ECC71",
                          "#9B59B6", "#F39C12", "#1ABC9C"]
        colors = colors or default_colors[:len(labels)]
        explode = explode or [0.02] * len(labels)
        wedges, texts, autotexts = ax.pie(
            values, labels=labels, colors=colors, explode=explode,
            autopct="%1.1f%%", startangle=90, pctdistance=0.6,
            wedgeprops={"edgecolor": "white", "linewidth": 1.5})
        for at in autotexts:
            at.set_fontsize(9)
            at.set_fontweight("bold")
        return cls._finalize(fig, ax, title, "", "", colors[0])

    @classmethod
    def scatter(cls, x, y, title="", xlabel="", ylabel="",
                color="#003366", sizes=None, labels=None,
                trend=False, figsize=None) -> io.BytesIO:
        """散点图，可选趋势线"""
        fig, ax = cls._create_figure(figsize)
        s = sizes or [80] * len(x)
        ax.scatter(x, y, s=s, c=color, alpha=0.7, edgecolors="white", linewidth=0.5)
        if labels:
            for xi, yi, lb in zip(x, y, labels):
                ax.annotate(lb, (xi, yi), textcoords="offset points",
                            xytext=(5, 5), fontsize=8, alpha=0.8)
        if trend and len(x) > 1:
            z = np.polyfit(x, y, 1)
            p = np.poly1d(z)
            x_line = np.linspace(min(x), max(x), 100)
            ax.plot(x_line, p(x_line), "--", color="#E74C3C", alpha=0.6,
                    linewidth=1.5, label=f"趋势 y={z[0]:.2f}x+{z[1]:.1f}")
            ax.legend(fontsize=8)
        return cls._finalize(fig, ax, title, xlabel, ylabel, color)

    @classmethod
    def table_chart(cls, headers, rows, title="", col_widths=None) -> io.BytesIO:
        """数据表格渲染为 PNG，适合嵌入 PPT"""
        n_rows = len(rows) + 1
        n_cols = len(headers)
        figsize = (max(8, n_cols * 2.2), max(2.5, n_rows * 0.45))
        fig, ax = cls._create_figure(figsize)
        ax.axis("off")
        cell_text = [headers] + [[str(c) for c in row] for row in rows]
        tbl = ax.table(cellText=cell_text, cellLoc="center", loc="center",
                       colWidths=col_widths or [1.0 / n_cols] * n_cols)
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(9)
        tbl.scale(1.0, 1.5)
        for i in range(len(cell_text)):
            for j in range(n_cols):
                cell = tbl[(i, j)]
                if i == 0:
                    cell.set_facecolor("#003366")
                    cell.set_text_props(color="white", fontweight="bold")
                elif i % 2 == 0:
                    cell.set_facecolor("#EDF2F7")
                else:
                    cell.set_facecolor("white")
                cell.set_edgecolor("#CCCCCC")
                cell.set_linewidth(0.5)
        ax.set_title(title, fontsize=13, fontweight="bold", color="#003366",
                     pad=20, loc="center")
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight",
                     facecolor="white", edgecolor="none")
        buf.seek(0)
        plt.close(fig)
        return buf


# ═══════════════════════════════════════════════════════════════════
# PPT 构建器
# ═══════════════════════════════════════════════════════════════════

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
CN_FONT = "微软雅黑"
CN_FONT_BOLD = "微软雅黑"
EN_FONT = "Arial"


class PPTBuilder:
    """高层 PPT 构建器。每个方法返回 slide 以供高级定制。"""

    def __init__(self, theme=None):
        if theme is None:
            theme = Theme.PROFESSIONAL_BLUE
        elif isinstance(theme, str):
            theme = Theme.get(theme)
        self.theme: ThemeColors = theme
        self.prs = Presentation()
        self.prs.slide_width = SLIDE_W
        self.prs.slide_height = SLIDE_H
        self._slide_count = 0
        self._page_num = 0

    # ── 底层工具 ──

    def _blank_slide(self):
        layout = self.prs.slide_layouts[6]
        slide = self.prs.slides.add_slide(layout)
        self._slide_count += 1
        self._page_num += 1
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = self.theme.background
        return slide

    def _add_title_bar(self, slide, title, subtitle=""):
        """深色标题栏 + 底部金色细线"""
        bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), SLIDE_W, Inches(1.15))
        bar.fill.solid()
        bar.fill.fore_color.rgb = self.theme.primary
        bar.line.fill.background()
        bar.shadow.inherit = False
        tf = bar.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.8)
        tf.margin_top = Inches(0.15)
        p = tf.paragraphs[0]
        p.text = title
        p.font.size = Pt(26)
        p.font.bold = True
        p.font.color.rgb = self.theme.title_text
        p.font.name = CN_FONT_BOLD
        self._set_ea_font(p, CN_FONT_BOLD)
        if subtitle:
            p2 = tf.add_paragraph()
            p2.text = subtitle
            p2.font.size = Pt(13)
            p2.font.color.rgb = rgb(220, 220, 230)
            p2.font.name = CN_FONT
            self._set_ea_font(p2, CN_FONT)
        # 金色细线
        line = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.15), Inches(2.5), Pt(3))
        line.fill.solid()
        line.fill.fore_color.rgb = self.theme.accent
        line.line.fill.background()
        return bar

    def _add_page_number(self, slide):
        txBox = slide.shapes.add_textbox(
            Inches(11.8), Inches(7.05), Inches(1.2), Inches(0.35))
        p = txBox.text_frame.paragraphs[0]
        p.text = str(self._page_num)
        p.font.size = Pt(9)
        p.font.color.rgb = self.theme.subtitle_text
        p.font.name = EN_FONT
        p.alignment = PP_ALIGN.RIGHT

    @staticmethod
    def _set_ea_font(paragraph, font_name):
        """设置东亚字体（python-pptx XML 层）"""
        for run in paragraph.runs:
            rPr = run._r.get_or_add_rPr()
            ea = rPr.makeelement(qn("a:ea"), {})
            ea.set("typeface", font_name)
            rPr.append(ea)

    def _add_body_text(self, slide, items, left=0.8, top=1.6,
                       width=11.7, height=5.0, font_size=14, bullet="•"):
        txBox = slide.shapes.add_textbox(
            Inches(left), Inches(top), Inches(width), Inches(height))
        tf = txBox.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.1)
        for i, item in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f"{bullet} {item}"
            p.font.size = Pt(font_size)
            p.font.color.rgb = self.theme.body_text
            p.font.name = CN_FONT
            p.space_after = Pt(8)
            p.line_spacing = Pt(int(font_size * 1.6))
            self._set_ea_font(p, CN_FONT)

    # ── 高层幻灯片 ──

    def add_cover(self, title, subtitle="", date_str="", company="诚崽咨询"):
        """封面页：深色背景 + 大标题 + 金色副标题"""
        slide = self._blank_slide()
        bg_shape = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), SLIDE_W, SLIDE_H)
        bg_shape.fill.solid()
        bg_shape.fill.fore_color.rgb = self.theme.primary_dark
        bg_shape.line.fill.background()
        # 左侧金线
        accent_bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.15), SLIDE_H)
        accent_bar.fill.solid()
        accent_bar.fill.fore_color.rgb = self.theme.accent
        accent_bar.line.fill.background()
        # 标题
        txBox = slide.shapes.add_textbox(Inches(1.2), Inches(1.8), Inches(10.5), Inches(2.5))
        tf = txBox.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.font.size = Pt(38)
        p.font.bold = True
        p.font.color.rgb = self.theme.title_text
        p.font.name = CN_FONT_BOLD
        self._set_ea_font(p, CN_FONT_BOLD)
        if subtitle:
            p2 = tf.add_paragraph()
            p2.text = subtitle
            p2.font.size = Pt(18)
            p2.font.color.rgb = self.theme.accent
            p2.font.name = CN_FONT
            p2.space_before = Pt(8)
            self._set_ea_font(p2, CN_FONT)
        # 底部信息
        bottom_text = " · ".join(filter(None, [date_str, company]))
        txBox2 = slide.shapes.add_textbox(Inches(1.2), Inches(6.3), Inches(6), Inches(0.5))
        p3 = txBox2.text_frame.paragraphs[0]
        p3.text = bottom_text
        p3.font.size = Pt(13)
        p3.font.color.rgb = rgb(180, 190, 210)
        p3.font.name = CN_FONT
        self._set_ea_font(p3, CN_FONT)
        return slide

    def add_toc(self, sections, title="目  录"):
        """目录页"""
        slide = self._blank_slide()
        self._add_title_bar(slide, title)
        self._add_page_number(slide)
        txBox = slide.shapes.add_textbox(Inches(1.5), Inches(2.0), Inches(10), Inches(4.5))
        tf = txBox.text_frame
        tf.word_wrap = True
        for i, section in enumerate(sections):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f"{i + 1:02d}    {section}"
            p.font.size = Pt(18)
            p.font.color.rgb = self.theme.body_text
            p.font.name = CN_FONT
            p.space_after = Pt(18)
            self._set_ea_font(p, CN_FONT)
        return slide

    def add_section(self, title, subtitle=""):
        """章节分隔页"""
        slide = self._blank_slide()
        block = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.7), SLIDE_H)
        block.fill.solid()
        block.fill.fore_color.rgb = self.theme.primary
        block.line.fill.background()
        txBox = slide.shapes.add_textbox(Inches(1.8), Inches(2.5), Inches(9.5), Inches(2.0))
        tf = txBox.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = title
        p.font.size = Pt(36)
        p.font.bold = True
        p.font.color.rgb = self.theme.primary
        p.font.name = CN_FONT_BOLD
        self._set_ea_font(p, CN_FONT_BOLD)
        if subtitle:
            p2 = tf.add_paragraph()
            p2.text = subtitle
            p2.font.size = Pt(16)
            p2.font.color.rgb = self.theme.subtitle_text
            p2.font.name = CN_FONT
            p2.space_before = Pt(8)
            self._set_ea_font(p2, CN_FONT)
        deco = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(1.8), Inches(4.8), Inches(3.0), Pt(3))
        deco.fill.solid()
        deco.fill.fore_color.rgb = self.theme.accent
        deco.line.fill.background()
        self._add_page_number(slide)
        return slide

    def add_content_slide(self, title, bullet_points, subtitle="", font_size=14):
        """文字内容页：标题栏 + 项目符号"""
        slide = self._blank_slide()
        self._add_title_bar(slide, title, subtitle)
        self._add_body_text(slide, bullet_points, font_size=font_size)
        self._add_page_number(slide)
        return slide

    def add_two_column_slide(self, title, left_items, right_items,
                              left_header="", right_header=""):
        """双栏内容页"""
        slide = self._blank_slide()
        self._add_title_bar(slide, title)
        self._add_page_number(slide)
        if left_header:
            hdr = slide.shapes.add_textbox(Inches(0.8), Inches(1.5), Inches(5.5), Inches(0.4))
            hp = hdr.text_frame.paragraphs[0]
            hp.text = left_header
            hp.font.size = Pt(16)
            hp.font.bold = True
            hp.font.color.rgb = self.theme.primary
            hp.font.name = CN_FONT_BOLD
            self._set_ea_font(hp, CN_FONT_BOLD)
        self._add_body_text(slide, left_items, left=0.8, top=2.0, width=5.5, height=4.5)
        if right_header:
            hdr2 = slide.shapes.add_textbox(Inches(7.0), Inches(1.5), Inches(5.5), Inches(0.4))
            hp2 = hdr2.text_frame.paragraphs[0]
            hp2.text = right_header
            hp2.font.size = Pt(16)
            hp2.font.bold = True
            hp2.font.color.rgb = self.theme.primary
            hp2.font.name = CN_FONT_BOLD
            self._set_ea_font(hp2, CN_FONT_BOLD)
        self._add_body_text(slide, right_items, left=7.0, top=2.0, width=5.5, height=4.5)
        # 分隔线
        div = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(6.55), Inches(1.8), Pt(0.5), Inches(5.0))
        div.fill.solid()
        div.fill.fore_color.rgb = self.theme.table_border
        div.line.fill.background()
        return slide

    def add_chart_slide(self, title, chart_buf, notes=None, subtitle=""):
        """图表页：标题栏 + 图表 + 可选注释"""
        slide = self._blank_slide()
        self._add_title_bar(slide, title, subtitle)
        chart_left = Inches(0.8)
        chart_top = Inches(1.55)
        chart_width = Inches(8.5) if notes else Inches(11.5)
        chart_height = Inches(5.0)
        slide.shapes.add_picture(chart_buf, chart_left, chart_top, chart_width, chart_height)
        if notes:
            txBox = slide.shapes.add_textbox(Inches(9.8), Inches(1.55), Inches(3.0), Inches(5.0))
            tf = txBox.text_frame
            tf.word_wrap = True
            for i, note in enumerate(notes):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.text = f"▸ {note}"
                p.font.size = Pt(11)
                p.font.color.rgb = self.theme.body_text
                p.font.name = CN_FONT
                p.space_after = Pt(10)
                self._set_ea_font(p, CN_FONT)
        self._add_page_number(slide)
        return slide

    def add_table_slide(self, title, headers, rows, subtitle="", notes=""):
        """表格页：原生 pptx 表格 + 交替行色"""
        slide = self._blank_slide()
        self._add_title_bar(slide, title, subtitle)
        n_rows = len(rows) + 1
        n_cols = len(headers)
        table_shape = slide.shapes.add_table(
            n_rows, n_cols, Inches(0.8), Inches(1.6), Inches(11.7),
            Inches(min(n_rows * 0.45, 5.2)))
        table = table_shape.table
        for j, hdr in enumerate(headers):
            cell = table.cell(0, j)
            cell.text = hdr
            cell.fill.solid()
            cell.fill.fore_color.rgb = self.theme.table_header_bg
            for para in cell.text_frame.paragraphs:
                para.font.size = Pt(12)
                para.font.bold = True
                para.font.color.rgb = self.theme.title_text
                para.font.name = CN_FONT_BOLD
                para.alignment = PP_ALIGN.CENTER
                PPTBuilder._set_ea_font(para, CN_FONT_BOLD)
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                cell = table.cell(i + 1, j)
                cell.text = str(val)
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb(245, 247, 250) if i % 2 == 0 else rgb(255, 255, 255)
                for para in cell.text_frame.paragraphs:
                    para.font.size = Pt(11)
                    para.font.color.rgb = self.theme.body_text
                    para.font.name = CN_FONT
                    para.alignment = PP_ALIGN.CENTER
                    PPTBuilder._set_ea_font(para, CN_FONT)
        if notes:
            note_box = slide.shapes.add_textbox(Inches(0.8), Inches(6.5), Inches(11.5), Inches(0.5))
            np = note_box.text_frame.paragraphs[0]
            np.text = f"注：{notes}"
            np.font.size = Pt(9)
            np.font.color.rgb = self.theme.subtitle_text
            np.font.name = CN_FONT
            PPTBuilder._set_ea_font(np, CN_FONT)
        self._add_page_number(slide)
        return slide

    def add_image_slide(self, title, image_path, caption="", subtitle=""):
        """图片页"""
        slide = self._blank_slide()
        self._add_title_bar(slide, title, subtitle)
        try:
            from PIL import Image as PILImage
            img = PILImage.open(image_path)
            img_w, img_h = img.size
            max_w, max_h_inches = 11.5, 4.8
            dpi = img.dpi[0] if img.dpi and img.dpi[0] > 0 else 150
            scale = min(max_w / (img_w / dpi), max_h_inches / (img_h / dpi), 1.0)
            pic_w = Inches(img_w / dpi * scale)
            pic_h = Inches(img_h / dpi * scale)
        except Exception:
            pic_w = Inches(8)
            pic_h = Inches(5)
        pic_left = int((SLIDE_W - pic_w) / 2)
        slide.shapes.add_picture(image_path, pic_left, Inches(1.5), pic_w, pic_h)
        if caption:
            cap_box = slide.shapes.add_textbox(Inches(0.8), Inches(6.2), Inches(11.5), Inches(0.4))
            cp = cap_box.text_frame.paragraphs[0]
            cp.text = caption
            cp.font.size = Pt(10)
            cp.font.color.rgb = self.theme.subtitle_text
            cp.font.name = CN_FONT
            cp.alignment = PP_ALIGN.CENTER
            PPTBuilder._set_ea_font(cp, CN_FONT)
        self._add_page_number(slide)
        return slide

    def add_summary(self, key_points, title="总结与建议", next_steps=None):
        """总结页"""
        slide = self._blank_slide()
        self._add_title_bar(slide, title)
        self._add_page_number(slide)
        txBox = slide.shapes.add_textbox(Inches(1.0), Inches(1.7), Inches(11.3), Inches(3.5))
        tf = txBox.text_frame
        tf.word_wrap = True
        for i, point in enumerate(key_points):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f"✓  {point}"
            p.font.size = Pt(16)
            p.font.color.rgb = self.theme.body_text
            p.font.name = CN_FONT
            p.font.bold = True
            p.space_after = Pt(14)
            self._set_ea_font(p, CN_FONT)
        if next_steps:
            txBox2 = slide.shapes.add_textbox(Inches(1.0), Inches(5.0), Inches(11.3), Inches(1.8))
            tf2 = txBox2.text_frame
            p2 = tf2.paragraphs[0]
            p2.text = "下一步工作："
            p2.font.size = Pt(13)
            p2.font.bold = True
            p2.font.color.rgb = self.theme.primary
            p2.font.name = CN_FONT_BOLD
            self._set_ea_font(p2, CN_FONT_BOLD)
            for ns in (next_steps or []):
                p3 = tf2.add_paragraph()
                p3.text = f"  → {ns}"
                p3.font.size = Pt(12)
                p3.font.color.rgb = self.theme.body_text
                p3.font.name = CN_FONT
                self._set_ea_font(p3, CN_FONT)
        return slide

    def add_thank_you(self, contact="", company="诚崽咨询"):
        """感谢页"""
        slide = self._blank_slide()
        bg = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), SLIDE_W, SLIDE_H)
        bg.fill.solid()
        bg.fill.fore_color.rgb = self.theme.primary_dark
        bg.line.fill.background()
        txBox = slide.shapes.add_textbox(Inches(2), Inches(2.5), Inches(9.3), Inches(2.0))
        tf = txBox.text_frame
        p = tf.paragraphs[0]
        p.text = "感谢聆听"
        p.font.size = Pt(48)
        p.font.bold = True
        p.font.color.rgb = self.theme.title_text
        p.font.name = CN_FONT_BOLD
        p.alignment = PP_ALIGN.CENTER
        self._set_ea_font(p, CN_FONT_BOLD)
        if contact:
            p2 = tf.add_paragraph()
            p2.text = contact
            p2.font.size = Pt(16)
            p2.font.color.rgb = self.theme.accent
            p2.font.name = CN_FONT
            p2.alignment = PP_ALIGN.CENTER
            p2.space_before = Pt(16)
            self._set_ea_font(p2, CN_FONT)
        txBox2 = slide.shapes.add_textbox(Inches(2), Inches(6.0), Inches(9.3), Inches(0.5))
        p3 = txBox2.text_frame.paragraphs[0]
        p3.text = company
        p3.font.size = Pt(14)
        p3.font.color.rgb = rgb(160, 170, 190)
        p3.font.name = CN_FONT
        p3.alignment = PP_ALIGN.CENTER
        self._set_ea_font(p3, CN_FONT)
        return slide

    def save(self, filepath):
        """保存 PPT，返回绝对路径"""
        filepath = os.path.abspath(filepath)
        os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
        self.prs.save(filepath)
        logger.info(f"PPT saved: {filepath} ({self._slide_count} slides)")
        return filepath


# ═══════════════════════════════════════════════════════════════════
# 格式诊断与修复器
# ═══════════════════════════════════════════════════════════════════


@dataclass
class FormatIssue:
    slide_num: int
    shape_name: str
    issue_type: str
    severity: str
    description: str
    suggestion: str = ""


class FormatDoctor:
    """格式诊断 + 自动修复。

    用于执行秘书 Agent 打开已有 PPT → 诊断 → 自动修复的完整工作流。
    """

    MIN_FONT_SIZE = 12
    TOLERANCE = Inches(0.05)

    def __init__(self, filepath):
        self.filepath = filepath
        self.prs = Presentation(filepath)
        self.slide_w = self.prs.slide_width
        self.slide_h = self.prs.slide_height
        self.issues: list[FormatIssue] = []

    # ── 诊断 ──

    def diagnose(self) -> list[FormatIssue]:
        """逐页扫描，列出所有格式问题"""
        self.issues = []
        for i, slide in enumerate(self.prs.slides, 1):
            self._check_overflow(slide, i)
            self._check_font_sizes(slide, i)
            self._check_overlap(slide, i)
        # 结构检查
        n = len(self.prs.slides)
        has_chart = False
        for slide in self.prs.slides:
            for shape in slide.shapes:
                if hasattr(shape, "image") and shape.image:
                    has_chart = True
                    break
        if n >= 4 and not has_chart:
            self.issues.append(FormatIssue(
                0, "整体", "missing_chart", "info",
                f"PPT 共 {n} 页，未检测到任何图表", "建议添加图表替代纯文字页"))
        return self.issues

    def diagnose_report(self) -> str:
        """生成可读诊断报告"""
        self.diagnose()
        if not self.issues:
            return "✅ 未检测到格式问题，PPT 排版良好。"
        errors = [i for i in self.issues if i.severity == "error"]
        warnings = [i for i in self.issues if i.severity == "warning"]
        infos = [i for i in self.issues if i.severity == "info"]
        lines = [
            f"📋 PPT 格式诊断报告",
            f"文件：{os.path.basename(self.filepath)}",
            f"页数：{len(self.prs.slides)} | 问题：{len(self.issues)} 处 "
            f"（🔴{len(errors)} ⚠{len(warnings)} ℹ{len(infos)}）",
            "=" * 60,
        ]
        for cat, label in [(errors, "🔴 严重"), (warnings, "⚠ 警告"), (infos, "ℹ 建议")]:
            if cat:
                lines.append(f"\n{label} ({len(cat)}处):")
                for issue in cat:
                    lines.append(f"  页{issue.slide_num} [{issue.shape_name}] {issue.description}")
                    if issue.suggestion:
                        lines.append(f"      → {issue.suggestion}")
        return "\n".join(lines)

    def _check_overflow(self, slide, slide_num):
        for shape in slide.shapes:
            right = shape.left + shape.width
            bottom = shape.top + shape.height
            if right > self.slide_w + int(self.TOLERANCE):
                over = Emu(right - self.slide_w).inches
                self.issues.append(FormatIssue(
                    slide_num, shape.name, "overflow", "error",
                    f"右侧出框 {over:.1f}\"", f"将宽度减少 {over:.1f}\" 或左移"))
            if bottom > self.slide_h + int(self.TOLERANCE):
                over = Emu(bottom - self.slide_h).inches
                self.issues.append(FormatIssue(
                    slide_num, shape.name, "overflow", "error",
                    f"底部出框 {over:.1f}\"", f"将高度减少 {over:.1f}\" 或上移"))
            if shape.left < 0:
                over = Emu(-shape.left).inches
                self.issues.append(FormatIssue(
                    slide_num, shape.name, "overflow", "warning",
                    f"左侧出框 {over:.1f}\"", "右移至页边界内"))

    def _check_font_sizes(self, slide, slide_num):
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for para in shape.text_frame.paragraphs:
                txt = para.text.strip()
                if not txt:
                    continue
                for run in para.runs:
                    if run.font.size:
                        pt_val = run.font.size / 12700
                        if pt_val < 10:
                            self.issues.append(FormatIssue(
                                slide_num, shape.name, "small_text", "error",
                                f"字号 {pt_val:.0f}pt 过小: \"{txt[:30]}\"",
                                "至少提升到 12pt"))
                        elif pt_val < self.MIN_FONT_SIZE:
                            self.issues.append(FormatIssue(
                                slide_num, shape.name, "small_text", "warning",
                                f"字号 {pt_val:.0f}pt 偏小: \"{txt[:30]}\"",
                                f"建议提升到 {self.MIN_FONT_SIZE}pt+"))

    def _check_overlap(self, slide, slide_num):
        shapes_list = list(slide.shapes)
        for i in range(len(shapes_list)):
            for j in range(i + 1, len(shapes_list)):
                s1, s2 = shapes_list[i], shapes_list[j]
                if s1.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and s1.width >= self.slide_w * 0.95:
                    continue
                if s2.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and s2.width >= self.slide_w * 0.95:
                    continue
                if self._rects_overlap(
                    (s1.left, s1.top, s1.left + s1.width, s1.top + s1.height),
                    (s2.left, s2.top, s2.left + s2.width, s2.top + s2.height),
                ):
                    if s1.has_text_frame and s2.has_text_frame:
                        xo = max(0, min(s1.left + s1.width, s2.left + s2.width) - max(s1.left, s2.left))
                        yo = max(0, min(s1.top + s1.height, s2.top + s2.height) - max(s1.top, s2.top))
                        overlap_area = Emu(xo).inches * Emu(yo).inches
                        if overlap_area > 0.5:
                            self.issues.append(FormatIssue(
                                slide_num, f"{s1.name} ↔ {s2.name}", "overlap", "warning",
                                f"\"{s1.name}\" 与 \"{s2.name}\" 重叠",
                                "调整位置使不重叠"))

    @staticmethod
    def _rects_overlap(r1, r2):
        return not (r1[2] < r2[0] or r2[2] < r1[0] or r1[3] < r2[1] or r2[3] < r1[1])

    # ── 修复 ──

    def fix_all(self, theme: ThemeColors | None = None) -> int:
        """自动修复所有可修复的格式问题。返回修复数量。"""
        self.diagnose()
        fixed = 0
        for slide in self.prs.slides:
            fixed += self._fix_overflow(slide)
        for slide in self.prs.slides:
            fixed += self._fix_font_sizes(slide)
        if theme:
            for slide in self.prs.slides:
                fixed += self._apply_theme_colors(slide, theme)
        return fixed

    def _fix_overflow(self, slide) -> int:
        fixed = 0
        for shape in slide.shapes:
            modified = False
            right = shape.left + shape.width
            bottom = shape.top + shape.height
            if right > self.slide_w:
                excess = right - self.slide_w
                if shape.width > excess + Inches(2):
                    shape.width = max(Inches(2), shape.width - excess)
                else:
                    shape.left = max(0, shape.left - excess)
                modified = True
            if bottom > self.slide_h:
                excess = bottom - self.slide_h
                if shape.height > excess + Inches(1):
                    shape.height = max(Inches(1), shape.height - excess)
                else:
                    shape.top = max(0, shape.top - excess)
                modified = True
            if shape.left < 0:
                shape.left = 0
                modified = True
            if modified:
                fixed += 1
        return fixed

    def _fix_font_sizes(self, slide) -> int:
        fixed = 0
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            for para in shape.text_frame.paragraphs:
                for run in para.runs:
                    if run.font.size and run.font.size / 12700 < self.MIN_FONT_SIZE:
                        run.font.size = Pt(self.MIN_FONT_SIZE)
                        fixed += 1
        return fixed

    def _apply_theme_colors(self, slide, theme: ThemeColors) -> int:
        fixed = 0
        for shape in slide.shapes:
            if (shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE
                    and shape.top < Inches(2) and shape.width > Inches(10)):
                if shape.has_text_frame:
                    shape.fill.solid()
                    shape.fill.fore_color.rgb = theme.primary
                    for para in shape.text_frame.paragraphs:
                        for run in para.runs:
                            if run.font.size and run.font.size / 12700 >= 18:
                                run.font.color.rgb = theme.title_text
                    fixed += 1
        return fixed

    def resize_images_to_fit(self, max_w=11.5, max_h=5.5) -> int:
        """将图片调整到合适大小，维持宽高比"""
        fixed = 0
        for slide in self.prs.slides:
            for shape in slide.shapes:
                if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    scale = min(1.0,
                                Inches(max_w) / shape.width if shape.width > Inches(max_w) else 1.0,
                                Inches(max_h) / shape.height if shape.height > Inches(max_h) else 1.0)
                    if scale < 1.0:
                        shape.width = int(shape.width * scale)
                        shape.height = int(shape.height * scale)
                        shape.left = int((self.slide_w - shape.width) / 2)
                        fixed += 1
        return fixed

    def save(self, filepath=None) -> str:
        filepath = filepath or self.filepath
        filepath = os.path.abspath(filepath)
        os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
        self.prs.save(filepath)
        logger.info(f"Fixed PPT saved: {filepath}")
        return filepath


# ═══════════════════════════════════════════════════════════════════
# 快捷函数（最小化 LLM 代码量）
# ═══════════════════════════════════════════════════════════════════


def quick_report(filename, title, sections, theme="professional_blue",
                 charts=None, summary_points=None) -> str:
    """快捷生成报告型 PPT。

    Example:
        quick_report("/out/report.pptx", "市场分析报告",
            {"市场概况": ["规模1200亿", "+15%增长"],
             "竞争格局": ["Top3占60%", "新进入者增加"]},
            summary_points=["市场前景广阔", "建议加大投入"])
    """
    ppt = PPTBuilder(Theme.get(theme))
    ppt.add_cover(title, f"共{len(sections)}个章节 · {len(sections) * 2}页")
    toc = list(sections.keys())
    ppt.add_toc(toc)
    chart_idx = 0
    chart_keys = list(charts.keys()) if charts else []
    for section_title, bullets in sections.items():
        ppt.add_section(section_title)
        ppt.add_content_slide(f"{section_title} — 核心要点", bullets)
        if chart_idx < len(chart_keys):
            ppt.add_chart_slide(chart_keys[chart_idx], charts[chart_keys[chart_idx]])
            chart_idx += 1
    if summary_points:
        ppt.add_summary(summary_points)
    ppt.add_thank_you()
    return ppt.save(filename)


def quick_fix(filename, output_filename=None) -> str:
    """快捷诊断 + 修复已有 PPT"""
    doctor = FormatDoctor(filename)
    report = doctor.diagnose_report()
    fixed = doctor.fix_all()
    out = output_filename or filename
    doctor.save(out)
    return f"{report}\n\n✅ 已自动修复 {fixed} 处问题，保存至: {out}"
