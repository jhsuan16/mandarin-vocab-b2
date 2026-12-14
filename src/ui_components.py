"""Reusable Pygame UI components for text and clickable buttons."""

from pathlib import Path

import pygame

from src.config import WHITE

ANTIALIAS = True
REPLAY_BUTTON_Y = 495
REPLAY_BUTTON_HEIGHT = 58
REPLAY_BUTTON_TEXT_OFFSET_Y = -3
PINYIN_TONE_CHARACTERS = "āáǎàōóǒòēéěèīíǐìūúǔùǖǘǚǜ"
PINYIN_RENDER_SAMPLE = "ǜ ā ǒ ǔ"
PINYIN_FONT_PATH = (
    Path(__file__).resolve().parent.parent
    / "fonts"
    / "static"
    / "NotoSans-Regular.ttf"
)
PINYIN_FONT_FAMILIES = ("Segoe UI", "Arial", "Microsoft JhengHei")


class FontManager:
    """Find and cache a system font suitable for rendering Chinese text."""

    FONT_PATHS = (
        Path("C:/Windows/Fonts/msjh.ttc"),
        Path("C:/Windows/Fonts/msjhl.ttc"),
        Path("C:/Windows/Fonts/simhei.ttf"),
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/System/Library/Fonts/STHeiti Light.ttc"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
    )
    FONT_FAMILIES = (
        "Microsoft JhengHei",
        "PingFang TC",
        "Heiti TC",
        "SimHei",
        "Arial Unicode MS",
        "Arial",
    )
    LATIN_FONT_FAMILIES = ("Arial", "Segoe UI", "Calibri", "sans-serif")

    def __init__(self) -> None:
        if not pygame.font.get_init():
            pygame.font.init()
        self._font_path = self._find_font_path()
        self._fonts: dict[tuple[int, bool], pygame.font.Font] = {}
        self._noto_fonts: dict[tuple[int, bool], pygame.font.Font] = {}
        self._pinyin_fonts: dict[tuple[int, bool], pygame.font.Font] = {}

    def _find_font_path(self) -> str:
        """Locate a CJK-capable system font or report a useful error."""
        for path in self.FONT_PATHS:
            if path.is_file():
                return str(path)

        for family in self.FONT_FAMILIES:
            matched_path = pygame.font.match_font(family)
            if matched_path:
                return matched_path

        raise RuntimeError(
            "找不到可用的中文字型。請安裝微軟正黑體、黑體或 Arial 字型。"
        )

    def get_font(self, size: int, bold: bool = False) -> pygame.font.Font:
        """Return a cached font at the requested size and weight."""
        if size <= 0:
            raise ValueError("Font size must be greater than zero")

        key = (size, bold)
        if key not in self._fonts:
            self._fonts[key] = pygame.font.Font(self._font_path, size)
            self._fonts[key].set_bold(bold)
        return self._fonts[key]

    def get_noto_font(self, size: int, bold: bool = False) -> pygame.font.Font:
        """Load the bundled Noto Sans font for pinyin and CJK text."""
        if size <= 0:
            raise ValueError("Font size must be greater than zero")

        key = (size, bold)
        if key not in self._noto_fonts:
            try:
                # 確認專案字型同時涵蓋拼音聲調和常用中文字形。
                if not PINYIN_FONT_PATH.is_file():
                    raise FileNotFoundError(PINYIN_FONT_PATH)

                font = pygame.font.Font(str(PINYIN_FONT_PATH), size)
                glyph_metrics = font.metrics(PINYIN_TONE_CHARACTERS)
                cjk_metrics = font.metrics("學習生詞中文")
                if (
                    not glyph_metrics
                    or any(metric is None for metric in glyph_metrics)
                    or not cjk_metrics
                    or any(metric is None for metric in cjk_metrics)
                ):
                    raise RuntimeError("Noto Sans 缺少拼音聲調或中文字形")
            except (OSError, pygame.error, RuntimeError) as error:
                print(
                    f"無法載入拼音字型 {PINYIN_FONT_PATH}（{error}），"
                    "改用系統預設字型。"
                )
                font = pygame.font.Font(None, size)

            font.set_bold(bold)
            self._noto_fonts[key] = font

        return self._noto_fonts[key]

    def get_latin_font(self, size: int, bold: bool = False) -> pygame.font.Font:
        """Return the bundled Noto Sans font for Latin and pinyin text."""
        return self.get_noto_font(size, bold)

    def get_pinyin_font(self, size: int, bold: bool = False) -> pygame.font.Font:
        """Choose a system Unicode font containing every pinyin tone glyph."""
        if size <= 0:
            raise ValueError("Font size must be greater than zero")

        key = (size, bold)
        if key not in self._pinyin_fonts:
            font: pygame.font.Font | None = None
            for family in PINYIN_FONT_FAMILIES:
                font_path = pygame.font.match_font(family)
                if not font_path:
                    continue

                candidate = pygame.font.Font(font_path, size)
                tone_metrics = candidate.metrics(PINYIN_TONE_CHARACTERS)
                sample_metrics = candidate.metrics(PINYIN_RENDER_SAMPLE)
                if (
                    tone_metrics
                    and all(metric is not None for metric in tone_metrics)
                    and sample_metrics
                    and all(metric is not None for metric in sample_metrics)
                ):
                    font = candidate
                    break

            if font is None:
                if not PINYIN_FONT_PATH.is_file():
                    raise RuntimeError(
                        "找不到包含完整拼音聲調字形的系統字型或專案 Noto Sans"
                    )
                font = pygame.font.Font(str(PINYIN_FONT_PATH), size)
                tone_metrics = font.metrics(PINYIN_TONE_CHARACTERS)
                sample_metrics = font.metrics(PINYIN_RENDER_SAMPLE)
                if (
                    not tone_metrics
                    or any(metric is None for metric in tone_metrics)
                    or not sample_metrics
                    or any(metric is None for metric in sample_metrics)
                ):
                    raise RuntimeError(
                        "系統字型與專案 Noto Sans 均缺少拼音聲調字形"
                    )

            font.set_bold(bold)
            self._pinyin_fonts[key] = font

        return self._pinyin_fonts[key]


class Button:
    """A rectangular button with hover feedback and left-click detection."""

    def __init__(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        text: str,
        background_color: tuple[int, int, int],
        hover_color: tuple[int, int, int],
        selected_color: tuple[int, int, int] | None = None,
        text_color: tuple[int, int, int] = WHITE,
        subtitle: str | None = None,
    ) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("Button width and height must be greater than zero")

        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.background_color = background_color
        self.hover_color = hover_color
        self.selected_color = selected_color or hover_color
        self.text_color = text_color
        self.subtitle = subtitle
        self.selected = False

    def draw(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        subtitle_font: pygame.font.Font | None = None,
        content_offset_y: int = 0,
    ) -> None:
        """Draw centered button text with optional bilingual subtitle."""
        mouse_over = self.rect.collidepoint(pygame.mouse.get_pos())
        if self.selected:
            color = self.selected_color
        elif mouse_over:
            color = self.hover_color
        else:
            color = self.background_color

        pygame.draw.rect(surface, color, self.rect, border_radius=10)
        label = font.render(self.text, ANTIALIAS, self.text_color)
        if self.subtitle:
            secondary_font = subtitle_font or font
            subtitle = secondary_font.render(
                self.subtitle, ANTIALIAS, self.text_color
            )
            line_gap = 2
            total_height = label.get_height() + line_gap + subtitle.get_height()
            top = (
                self.rect.centery
                - total_height // 2
                + content_offset_y
            )
            surface.blit(
                label,
                label.get_rect(
                    center=(self.rect.centerx, top + label.get_height() // 2)
                ),
            )
            subtitle_top = top + label.get_height() + line_gap
            surface.blit(
                subtitle,
                subtitle.get_rect(
                    center=(
                        self.rect.centerx,
                        subtitle_top + subtitle.get_height() // 2,
                    )
                ),
            )
        else:
            surface.blit(label, label.get_rect(center=self.rect.center))

    def is_clicked(self, event: pygame.event.Event) -> bool:
        """Return whether this button received a left mouse-button press."""
        return (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        )
