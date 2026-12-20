"""PowerPoint tools built with python-pptx (themes: dark, light, ENTC blue)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

from loupe.tools.base import RiskLevel, ToolRegistry, WorkspaceGuard, tool
from loupe.tools.office import format_created_message, resolve_output_path


@dataclass(frozen=True, slots=True)
class SlideTheme:
    """Color palette applied to generated slides."""

    name: str
    background: RGBColor
    title: RGBColor
    body: RGBColor
    accent: RGBColor
    muted: RGBColor


THEMES: dict[str, SlideTheme] = {
    "dark": SlideTheme(
        name="dark",
        background=RGBColor(0x0F, 0x17, 0x2A),
        title=RGBColor(0xF8, 0xFA, 0xFC),
        body=RGBColor(0xCB, 0xD5, 0xE1),
        accent=RGBColor(0x38, 0xBD, 0xF8),
        muted=RGBColor(0x94, 0xA3, 0xB8),
    ),
    "light": SlideTheme(
        name="light",
        background=RGBColor(0xFF, 0xFF, 0xFF),
        title=RGBColor(0x0F, 0x17, 0x2A),
        body=RGBColor(0x33, 0x41, 0x55),
        accent=RGBColor(0x25, 0x63, 0xEB),
        muted=RGBColor(0x64, 0x74, 0x8B),
    ),
    "entc_blue": SlideTheme(
        name="entc_blue",
        background=RGBColor(0x0B, 0x25, 0x45),
        title=RGBColor(0xFF, 0xFF, 0xFF),
        body=RGBColor(0xDB, 0xEA, 0xFE),
        accent=RGBColor(0x3B, 0x82, 0xF6),
        muted=RGBColor(0x93, 0xC5, 0xFD),
    ),
}

ThemeName = Literal["dark", "light", "entc_blue"]


def _resolve_theme(theme: str) -> SlideTheme:
    key = theme.strip().lower().replace(" ", "_").replace("-", "_")
    if key in ("entc", "entcblue"):
        key = "entc_blue"
    if key not in THEMES:
        raise ValueError(f"Unknown slide theme {theme!r}. Choose from: dark, light, entc_blue.")
    return THEMES[key]


def _apply_background(slide: Any, theme: SlideTheme) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = theme.background


def _add_accent_bar(slide: Any, theme: SlideTheme) -> None:
    bar = slide.shapes.add_shape(1, Inches(0.0), Inches(0.0), Inches(13.333), Inches(0.12))
    bar.fill.solid()
    bar.fill.fore_color.rgb = theme.accent
    bar.line.fill.background()


def _set_notes(slide: Any, notes: str | None) -> None:
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def _populate_title_slide(slide: Any, spec: dict[str, Any], theme: SlideTheme) -> None:
    _apply_background(slide, theme)
    _add_accent_bar(slide, theme)

    title_box = slide.shapes.add_textbox(Inches(0.9), Inches(2.2), Inches(11.5), Inches(1.8))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = str(spec.get("title", "Untitled Deck"))
    p.font.size = Pt(44)
    p.font.bold = True
    p.font.color.rgb = theme.title

    subtitle = spec.get("subtitle")
    if subtitle:
        sub_box = slide.shapes.add_textbox(Inches(0.9), Inches(4.1), Inches(11.5), Inches(1.0))
        stf = sub_box.text_frame
        stf.word_wrap = True
        sp = stf.paragraphs[0]
        sp.text = str(subtitle)
        sp.font.size = Pt(22)
        sp.font.color.rgb = theme.muted

    _set_notes(slide, spec.get("notes"))


def _populate_bullet_slide(slide: Any, spec: dict[str, Any], theme: SlideTheme) -> None:
    _apply_background(slide, theme)
    _add_accent_bar(slide, theme)

    title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.5), Inches(11.7), Inches(1.0))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = str(spec.get("title", "Slide"))
    p.font.size = Pt(32)
    p.font.bold = True
    p.font.color.rgb = theme.title

    body_box = slide.shapes.add_textbox(Inches(0.95), Inches(1.75), Inches(11.3), Inches(4.9))
    btf = body_box.text_frame
    btf.word_wrap = True
    bullets = [str(item) for item in spec.get("bullets", [])]
    for idx, bullet in enumerate(bullets):
        bp = btf.paragraphs[0] if idx == 0 else btf.add_paragraph()
        bp.text = f"•  {bullet}"
        bp.font.size = Pt(20)
        bp.font.color.rgb = theme.body
        bp.space_after = Pt(12)

    _set_notes(slide, spec.get("notes"))


def _populate_image_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: SlideTheme,
    *,
    workspace: WorkspaceGuard | None = None,
) -> None:
    _apply_background(slide, theme)
    _add_accent_bar(slide, theme)

    title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.45), Inches(11.7), Inches(0.9))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = str(spec.get("title", "Image"))
    p.font.size = Pt(30)
    p.font.bold = True
    p.font.color.rgb = theme.title

    raw_img = spec.get("image_path")
    if raw_img:
        img_path = workspace.resolve(raw_img) if workspace is not None else Path(raw_img)
        if not img_path.is_file():
            raise FileNotFoundError(f"Slide image not found: {img_path}")
        slide.shapes.add_picture(str(img_path), Inches(1.2), Inches(1.55), width=Inches(10.9))

    caption = spec.get("caption")
    if caption:
        cap_box = slide.shapes.add_textbox(Inches(1.2), Inches(6.65), Inches(10.9), Inches(0.5))
        cp = cap_box.text_frame.paragraphs[0]
        cp.text = str(caption)
        cp.font.size = Pt(14)
        cp.font.color.rgb = theme.muted

    _set_notes(slide, spec.get("notes"))


def _add_slide_from_spec(
    prs: Presentation,
    spec: dict[str, Any],
    theme: SlideTheme,
    *,
    workspace: WorkspaceGuard | None = None,
) -> Any:
    blank = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank)
    kind = str(spec.get("type", "bullets")).lower()
    if kind == "title":
        _populate_title_slide(slide, spec, theme)
    elif kind == "image":
        _populate_image_slide(slide, spec, theme, workspace=workspace)
    else:
        _populate_bullet_slide(slide, spec, theme)
    return slide


def build_presentation(
    output_path: Path,
    slides: list[dict[str, Any]],
    *,
    theme: str = "entc_blue",
    workspace: WorkspaceGuard | None = None,
) -> Path:
    """Create a 16:9 PowerPoint deck from a structured slide outline."""
    palette = _resolve_theme(theme)
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    for spec in slides:
        _add_slide_from_spec(prs, spec, palette, workspace=workspace)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    return output_path


def change_slide_title(deck_path: Path, slide_number: int, new_title: str) -> Path:
    """Update the title text of 1-indexed ``slide_number`` inside an existing deck."""
    prs = Presentation(str(deck_path))
    idx = slide_number - 1
    if idx < 0 or idx >= len(prs.slides):
        raise IndexError(f"Slide {slide_number} out of range (deck has {len(prs.slides)} slides).")

    slide = prs.slides[idx]
    if slide.shapes.title is not None:
        slide.shapes.title.text = new_title
    else:
        updated = False
        for shape in slide.shapes:
            if shape.has_text_frame:
                shape.text_frame.paragraphs[0].text = new_title
                updated = True
                break
        if not updated:
            box = slide.shapes.add_textbox(Inches(0.8), Inches(0.5), Inches(11.7), Inches(1.0))
            box.text_frame.paragraphs[0].text = new_title

    prs.save(str(deck_path))
    return deck_path


def insert_slide_after(
    deck_path: Path,
    after_slide: int,
    title: str,
    *,
    bullets: list[str] | None = None,
    notes: str | None = None,
    theme: str = "entc_blue",
) -> Path:
    """Insert a new bullet slide immediately after 1-indexed ``after_slide``."""
    prs = Presentation(str(deck_path))
    if after_slide < 0 or after_slide > len(prs.slides):
        raise IndexError(
            f"after_slide={after_slide} out of range (deck has {len(prs.slides)} slides)."
        )

    palette = _resolve_theme(theme)
    spec: dict[str, Any] = {"type": "bullets", "title": title, "bullets": bullets or []}
    if notes:
        spec["notes"] = notes
    _add_slide_from_spec(prs, spec, palette)

    # Move the newly appended slide XML element into position right after after_slide.
    slide_id_list = prs.slides._sldIdLst
    new_elem = slide_id_list[-1]
    slide_id_list.remove(new_elem)
    slide_id_list.insert(after_slide, new_elem)

    prs.save(str(deck_path))
    return deck_path


def register_slide_tools(
    registry: ToolRegistry,
    *,
    output_workspace: WorkspaceGuard | None = None,
) -> None:
    """Register PowerPoint creation and editing tools on ``registry``."""

    @tool(
        name="create_deck",
        risk=RiskLevel.WRITE,
        summarize=lambda args: f"I'll create presentation {args['filename']}. Confirm?",
        touched_paths=lambda args: (
            [resolve_output_path(args["filename"], workspace=output_workspace, extension=".pptx")]
            if output_workspace is not None
            else []
        ),
    )
    def create_deck(
        filename: str,
        slides: list[dict[str, Any]],
        theme: ThemeName = "entc_blue",
    ) -> str:
        """Create a PowerPoint deck (.pptx) with dark, light, or entc_blue theme."""
        path = resolve_output_path(filename, workspace=output_workspace, extension=".pptx")
        build_presentation(path, slides, theme=theme, workspace=output_workspace)
        return format_created_message(path, summary=f"Created {len(slides)}-slide deck.")

    @tool(
        name="edit_slide_title",
        risk=RiskLevel.WRITE,
        summarize=lambda args: (
            f"I'll change slide {args['slide_number']}'s title in {args['filename']}. Confirm?"
        ),
        touched_paths=lambda args: (
            [resolve_output_path(args["filename"], workspace=output_workspace, extension=".pptx")]
            if output_workspace is not None
            else []
        ),
    )
    def edit_slide_title(filename: str, slide_number: int, new_title: str) -> str:
        """Change the title of an existing slide (1-indexed)."""
        path = resolve_output_path(filename, workspace=output_workspace, extension=".pptx")
        change_slide_title(path, slide_number, new_title)
        return f"Updated slide {slide_number}'s title in {path.name}."

    @tool(
        name="add_slide_after",
        risk=RiskLevel.WRITE,
        summarize=lambda args: (
            f"I'll add a slide after slide {args['after_slide']} in {args['filename']}. Confirm?"
        ),
        touched_paths=lambda args: (
            [resolve_output_path(args["filename"], workspace=output_workspace, extension=".pptx")]
            if output_workspace is not None
            else []
        ),
    )
    def add_slide_after(
        filename: str,
        after_slide: int,
        title: str,
        bullets: list[str] | None = None,
        notes: str | None = None,
        theme: ThemeName = "entc_blue",
    ) -> str:
        """Insert a new bullet slide after the specified slide number (1-indexed)."""
        path = resolve_output_path(filename, workspace=output_workspace, extension=".pptx")
        insert_slide_after(path, after_slide, title, bullets=bullets, notes=notes, theme=theme)
        return f"Added slide '{title}' after slide {after_slide} in {path.name}."

    for fn in (create_deck, edit_slide_title, add_slide_after):
        registry.register(fn)
