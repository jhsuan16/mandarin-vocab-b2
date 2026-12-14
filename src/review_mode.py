"""Review collected vocabulary mistakes in a compact table view."""

import os
from pathlib import Path

import pygame

from src.data_loader import VocabularyEntry
from src.listen_game import review_words
from src.ui_components import ANTIALIAS, Button, FontManager

BACKGROUND_COLOR = (245, 248, 252)
TEXT_COLOR = (30, 58, 90)
MUTED_COLOR = (105, 119, 137)
BUTTON_COLOR = (65, 105, 160)
BUTTON_HOVER_COLOR = (90, 140, 195)
CARD_COLOR = (255, 255, 255)
BORDER_COLOR = (218, 226, 236)
REMOVE_COLOR = (185, 89, 89)
REMOVE_HOVER_COLOR = (205, 112, 112)
ACTIVE_TAB_COLOR = (50, 90, 150)
INACTIVE_TAB_COLOR = (210, 222, 238)
INACTIVE_TAB_HOVER_COLOR = (190, 208, 232)
TAB_OPTIONS = (
    ("ALL", "全部 All"),
    ("L1", "L1"),
    ("L2", "L2"),
    ("L3", "L3"),
    ("L4", "L4"),
    ("L5", "L5"),
    ("L6", "L6"),
)


class ReviewMode:
    """Display and manage the session-wide saved vocabulary list."""

    def __init__(
        self,
        font_manager: FontManager,
        screen_size: tuple[int, int],
        words: list[VocabularyEntry] = review_words,
        project_root: str | Path | None = None,
    ) -> None:
        self.font_manager = font_manager
        self.screen_width, self.screen_height = screen_size
        self.words = words
        self.row_offset = 0
        self.selected_lesson = "ALL"
        self.project_root = (
            Path(project_root)
            if project_root is not None
            else Path(__file__).resolve().parent.parent
        )
        self.title_font = font_manager.get_font(25, bold=True)
        self.header_font = font_manager.get_font(16, bold=True)
        self.word_font = font_manager.get_font(20, bold=True)
        self.lesson_badge_font = font_manager.get_font(13, bold=True)
        self.pinyin_font = font_manager.get_pinyin_font(19, bold=True)
        self.button_font = font_manager.get_font(15, bold=True)
        self.back_button = Button(
            24,
            20,
            190,
            42,
            "← 回主頁 Home",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
        )
        self.audio_buttons: list[Button] = []
        self.remove_buttons: list[Button] = []
        self.filter_buttons: dict[str, Button] = {}
        self._audio_channel: pygame.mixer.Channel | None = None
        self._layout_rows()
        self._create_filter_buttons()
        self._sync_buttons()

    def _layout_rows(self) -> None:
        margin = 42
        content_width = self.screen_width - margin * 2
        column_gap = 12
        hanzi_width = max(140, int(content_width * 0.25))
        pinyin_width = max(180, int(content_width * 0.34))
        action_width = max(
            150,
            (content_width - hanzi_width - pinyin_width - column_gap * 3) // 2,
        )
        widths = (hanzi_width, pinyin_width, action_width, action_width)
        x = margin
        self.column_rects: list[pygame.Rect] = []
        for width in widths:
            self.column_rects.append(pygame.Rect(x, 0, width, 1))
            x += width + column_gap
        self.table_left = margin
        self.table_right = self.screen_width - margin
        self.header_y = 158
        self.first_row_y = 192
        self.row_height = min(52, max(42, (self.screen_height - 190) // 7))

    def _create_filter_buttons(self) -> None:
        tab_gap = 8
        tab_width = min(
            124,
            (self.screen_width - 2 * 42 - tab_gap * 6) // len(TAB_OPTIONS),
        )
        total_width = len(TAB_OPTIONS) * tab_width + (len(TAB_OPTIONS) - 1) * tab_gap
        start_x = (self.screen_width - total_width) // 2
        for index, (lesson, label) in enumerate(TAB_OPTIONS):
            button = Button(
                start_x + index * (tab_width + tab_gap),
                105,
                tab_width,
                36,
                label,
                INACTIVE_TAB_COLOR,
                INACTIVE_TAB_HOVER_COLOR,
                ACTIVE_TAB_COLOR,
                text_color=TEXT_COLOR,
            )
            button.selected = lesson == self.selected_lesson
            button.text_color = (
                (255, 255, 255) if button.selected else TEXT_COLOR
            )
            self.filter_buttons[lesson] = button

    @property
    def filtered_words(self) -> list[VocabularyEntry]:
        if self.selected_lesson == "ALL":
            return sorted(
                self.words,
                key=lambda word: self._lesson_sort_key(word),
            )
        return [
            word
            for word in self.words
            if str(word.get("lesson", "當代中文B2-L1")).endswith(
                self.selected_lesson
            )
        ]

    def _lesson_sort_key(self, word: VocabularyEntry) -> int:
        lesson = str(word.get("lesson", "當代中文B2-L1"))
        lesson_number = lesson.rsplit("L", 1)[-1]
        return int(lesson_number) if lesson_number.isdigit() else 99

    def _select_filter(self, lesson: str) -> None:
        self.selected_lesson = lesson
        self.row_offset = 0
        for key, button in self.filter_buttons.items():
            button.selected = key == lesson
            button.text_color = (
                (255, 255, 255) if button.selected else TEXT_COLOR
            )
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        """Keep action buttons aligned with current list entries."""
        button_width = self.column_rects[2].width
        remove_width = self.column_rects[3].width
        audio_x = self.column_rects[2].x
        remove_x = self.column_rects[3].x
        self.audio_buttons = []
        self.remove_buttons = []
        visible_rows = max(
            0,
            (self.screen_height - self.first_row_y - 34) // self.row_height,
        )
        visible_words = self.filtered_words[
            self.row_offset:self.row_offset + visible_rows
        ]
        for index in range(len(visible_words)):
            y = self.first_row_y + index * self.row_height + 7
            self.audio_buttons.append(
                Button(
                    audio_x,
                    y,
                    button_width,
                    self.row_height - 14,
                    "播放發音",
                    BUTTON_COLOR,
                    BUTTON_HOVER_COLOR,
                )
            )
            self.remove_buttons.append(
                Button(
                    remove_x,
                    y,
                    remove_width,
                    self.row_height - 14,
                    "移出錯題本",
                    REMOVE_COLOR,
                    REMOVE_HOVER_COLOR,
                )
            )
        self._buttons_signature = (
            self.row_offset,
            self.selected_lesson,
            len(self.filtered_words),
        )

    def _audio_path(self, word: VocabularyEntry) -> Path:
        lesson = str(word.get("lesson", "當代中文B2-L1"))
        lesson_number = lesson.rsplit("L", 1)[-1]
        hanzi = str(word.get("hanzi", "")).strip()
        return self.project_root / "sound" / f"L{lesson_number}" / f"{hanzi}.mp3"

    def _play_audio(self, word: VocabularyEntry) -> None:
        path = self._audio_path(word)
        if not path.is_file():
            raise FileNotFoundError(
                f"Review audio for {word.get('hanzi', '')!r} was not found: {path}"
            )
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        self.stop_audio()
        self._current_sound = pygame.mixer.Sound(os.fspath(path))
        self._audio_channel = self._current_sound.play()
        if self._audio_channel is None:
            raise RuntimeError(f"Could not play review audio: {path}")

    def stop_audio(self) -> None:
        """Stop the latest review-word playback, if one is active."""
        if self._audio_channel is not None:
            self._audio_channel.stop()
            self._audio_channel = None
        self._current_sound = None

    def handle_event(self, event: pygame.event.Event) -> str | None:
        """Handle home navigation, audio playback, and removal clicks."""
        if self.back_button.is_clicked(event):
            self.stop_audio()
            return "home"
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for lesson, button in self.filter_buttons.items():
                if button.is_clicked(event):
                    self._select_filter(lesson)
                    return None
        if event.type == pygame.MOUSEWHEEL:
            visible_rows = max(
                1,
                (self.screen_height - self.first_row_y - 34) // self.row_height,
            )
            max_offset = max(0, len(self.filtered_words) - visible_rows)
            self.row_offset = min(
                max(0, self.row_offset - event.y),
                max_offset,
            )
            signature = (
                self.row_offset,
                self.selected_lesson,
                len(self.filtered_words),
            )
            if signature != self._buttons_signature:
                self._sync_buttons()
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None

        for index, button in enumerate(self.audio_buttons):
            if button.is_clicked(event):
                self._play_audio(
                    self.filtered_words[self.row_offset + index]
                )
                return None
        for index, button in enumerate(self.remove_buttons):
            if button.is_clicked(event):
                target_word = self.filtered_words[self.row_offset + index]
                target_index = next(
                    source_index
                    for source_index, word in enumerate(self.words)
                    if word is target_word
                )
                del self.words[target_index]
                if (
                    self.row_offset >= len(self.filtered_words)
                    and self.row_offset
                ):
                    self.row_offset -= 1
                self._sync_buttons()
                return None
        return None

    def update(self) -> None:
        """Refresh action-button rows if the shared list changed elsewhere."""
        visible_rows = max(
            0,
            (self.screen_height - self.first_row_y - 34) // self.row_height,
        )
        self.row_offset = min(
            self.row_offset,
            max(0, len(self.filtered_words) - visible_rows),
        )
        signature = (
            self.row_offset,
            self.selected_lesson,
            len(self.filtered_words),
        )
        if signature != self._buttons_signature:
            self._sync_buttons()

    def draw(self, surface: pygame.Surface) -> None:
        """Draw a four-column table of the saved review words."""
        surface.fill(BACKGROUND_COLOR)
        self.back_button.draw(surface, self.header_font)
        title = self.title_font.render(
            "重點錯題複習區  Review Words",
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(title, title.get_rect(center=(self.screen_width // 2, 70)))

        for button in self.filter_buttons.values():
            button.draw(surface, self.header_font)

        words = self.filtered_words
        if not words:
            message = (
                "目前沒有錯題，繼續保持！"
                if self.selected_lesson == "ALL"
                else f"第 {self.selected_lesson[1:]} 課目前沒有錯題！"
            )
            empty = self.title_font.render(
                message,
                ANTIALIAS,
                MUTED_COLOR,
            )
            surface.blit(
                empty,
                empty.get_rect(center=(self.screen_width // 2, self.screen_height // 2)),
            )
            return

        headers = ("漢字", "拼音", "發音", "管理")
        for rect, label in zip(self.column_rects, headers):
            header = self.header_font.render(label, ANTIALIAS, MUTED_COLOR)
            surface.blit(header, header.get_rect(midleft=(rect.x + 12, self.header_y)))

        visible_words = words[
            self.row_offset:self.row_offset + len(self.audio_buttons)
        ]
        for index, word in enumerate(visible_words):
            row_y = self.first_row_y + index * self.row_height
            row_rect = pygame.Rect(
                self.table_left,
                row_y,
                self.table_right - self.table_left,
                self.row_height - 4,
            )
            pygame.draw.rect(surface, CARD_COLOR, row_rect, border_radius=9)
            pygame.draw.rect(surface, BORDER_COLOR, row_rect, width=1, border_radius=9)
            hanzi = self.word_font.render(
                str(word.get("hanzi", "")), ANTIALIAS, TEXT_COLOR
            )
            pinyin = self.pinyin_font.render(
                str(word.get("pinyin", "")), ANTIALIAS, TEXT_COLOR
            )
            hanzi_x = self.column_rects[0].x + 14
            if self.selected_lesson == "ALL":
                lesson = str(word.get("lesson", "當代中文B2-L1"))
                lesson_number = lesson.rsplit("L", 1)[-1]
                badge_text = (
                    f"L{lesson_number}"
                    if lesson_number.isdigit()
                    else "L?"
                )
                badge = self.lesson_badge_font.render(
                    badge_text,
                    ANTIALIAS,
                    (117, 156, 194),
                )
                surface.blit(
                    badge,
                    badge.get_rect(
                        midleft=(self.column_rects[0].x + 8, row_rect.centery)
                    ),
                )
                hanzi_x = self.column_rects[0].x + 54
            surface.blit(
                hanzi,
                hanzi.get_rect(
                    midleft=(hanzi_x, row_rect.centery)
                ),
            )
            surface.blit(
                pinyin,
                pinyin.get_rect(
                    midleft=(self.column_rects[1].x + 12, row_rect.centery)
                ),
            )
            self.audio_buttons[index].draw(surface, self.button_font)
            self.remove_buttons[index].draw(surface, self.button_font)
