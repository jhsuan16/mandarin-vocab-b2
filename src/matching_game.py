"""Three-mode Chinese vocabulary matching game."""

import random
from dataclasses import dataclass

import pygame

from src.data_loader import VocabularyEntry
from src.data_logger import DataLogger
from src.listen_game import review_words
from src.ui_components import (
    ANTIALIAS,
    REPLAY_BUTTON_HEIGHT,
    REPLAY_BUTTON_TEXT_OFFSET_Y,
    REPLAY_BUTTON_Y,
    Button,
    FontManager,
)

BACKGROUND_COLOR = (245, 248, 252)
TEXT_COLOR = (30, 58, 90)
MUTED_COLOR = (105, 119, 137)
ASSESSMENT_BLUE = (50, 103, 178)
BUTTON_COLOR = (65, 105, 160)
BUTTON_HOVER_COLOR = (90, 140, 195)
SELECTED_COLOR = (218, 235, 250)
ACTIVE_MODE_COLOR = (50, 90, 150)
INACTIVE_MODE_COLOR = (210, 222, 238)
INACTIVE_MODE_HOVER_COLOR = (190, 208, 232)
HOME_BUTTON_COLOR = (50, 90, 150)
MATCHED_COLOR = (35, 145, 105)
ERROR_COLOR = (190, 77, 77)
CARD_COLOR = (255, 255, 255)
CARD_BORDER_COLOR = (218, 226, 236)
REVIEW_STAR_COLOR = (244, 184, 48)
REVIEW_STAR_BORDER_COLOR = (179, 125, 25)
REVIEW_CARD_MARGIN = 80
REVIEW_CARD_HEIGHT = 38
REVIEW_ROW_SPACING = 42
REVIEW_VISIBLE_LIMIT = 5
REVIEW_LIST_TOP = 270
REVIEW_LIST_BOTTOM = 510
REVIEW_HINT_Y = 484

PRACTICE_MODE = "practice"
SPEED_MODE = "speed"
MEMORY_MODE = "memory"
MODE_OPTIONS = (
    (PRACTICE_MODE, "輕鬆練習", "Practice"),
    (SPEED_MODE, "限時挑戰", "Speed Match"),
    (MEMORY_MODE, "翻卡記憶", "Memory Match"),
)


@dataclass
class MatchingCard:
    """One face-up vocabulary card."""

    pair_index: int
    text: str
    kind: str
    rect: pygame.Rect
    revealed: bool = True
    matched: bool = False


class MatchingGame:
    """Let learners match Chinese and pinyin using three play modes."""

    PAIR_COUNT = 10
    SPEED_DURATION_MS = 60_000
    MEMORY_PREVIEW_MS = 3_000
    MEMORY_READY_PROMPT_MS = 1_200
    MISMATCH_DELAY_MS = 800
    FEEDBACK_DELAY_MS = 650

    def __init__(
        self,
        lesson: str,
        words: list[VocabularyEntry],
        font_manager: FontManager,
        screen_size: tuple[int, int],
        participant_id: str = "S001",
        data_logger: DataLogger | None = None,
    ) -> None:
        self.lesson = lesson
        self.participant_id = participant_id
        self.data_logger = data_logger or DataLogger()
        self._research_logged = False
        self.screen_width, self.screen_height = screen_size
        self.font_manager = font_manager
        self.title_font = font_manager.get_font(24, bold=True)
        self.body_font = font_manager.get_font(20)
        self.card_font = font_manager.get_font(22, bold=True)
        self.pinyin_font = font_manager.get_pinyin_font(20, bold=True)
        self.subtitle_font = font_manager.get_font(15)
        self.small_font = font_manager.get_font(16)
        self.feedback_font = font_manager.get_font(19, bold=True)
        self.review_font = font_manager.get_font(18, bold=True)
        self.review_pinyin_font = font_manager.get_pinyin_font(18, bold=True)
        self.review_button_font = font_manager.get_font(15, bold=True)
        self.lesson_number = lesson.rsplit("L", 1)[-1]

        self._valid_words = [
            word
            for word in words
            if isinstance(word.get("hanzi"), str)
            and word["hanzi"].strip()
            and isinstance(word.get("pinyin"), str)
            and word["pinyin"].strip()
        ]
        if len(self._valid_words) < self.PAIR_COUNT:
            raise ValueError(
                f"Matching game requires at least {self.PAIR_COUNT} "
                f"words with Chinese and pinyin for {lesson!r}"
            )

        mode_gap = 14
        mode_width = min(300, (self.screen_width - 48 - mode_gap * 2) // 3)
        mode_start_x = (
            self.screen_width - (mode_width * 3 + mode_gap * 2)
        ) // 2
        self.mode_buttons = {
            mode: Button(
                mode_start_x + index * (mode_width + mode_gap),
                70,
                mode_width,
                50,
                label,
                INACTIVE_MODE_COLOR,
                INACTIVE_MODE_HOVER_COLOR,
                ACTIVE_MODE_COLOR,
                text_color=TEXT_COLOR,
                subtitle=subtitle,
            )
            for index, (mode, label, subtitle) in enumerate(MODE_OPTIONS)
        }
        self.back_button = Button(
            20,
            20,
            190,
            40,
            "← 回主頁 Home",
            HOME_BUTTON_COLOR,
            HOME_BUTTON_COLOR,
        )
        self.replay_button = Button(
            self.screen_width // 2 - 150,
            REPLAY_BUTTON_Y,
            300,
            REPLAY_BUTTON_HEIGHT,
            "再玩一次",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
            subtitle="Play Again",
        )
        self.session_wrong_words: list[VocabularyEntry] = []
        self.review_buttons: list[Button] = []
        self._review_buttons_ready = False
        self.review_scroll_offset = 0
        self.save_all_button = Button(
            self.screen_width - 292,
            214,
            212,
            32,
            "★ 全部收藏 Save All",
            (255, 255, 255),
            (232, 239, 248),
            (255, 255, 255),
            TEXT_COLOR,
        )

        self.mode: str | None = None
        self.cards: list[MatchingCard] = []
        self.score = 0
        self.total_steps = 0
        self.combo = 0
        self.max_combo = 0
        self.matched_pairs = 0
        self.wrong_match_count = 0
        self._research_logged = False
        self.remaining_ms = self.SPEED_DURATION_MS
        self._penalty_ms = 0
        self._time_bonus_ms = 0
        self.preview_active = False
        self.preview_ends_at = 0
        self._memory_ready_until = 0
        self._round_started_at = 0
        self._selected_cards: list[MatchingCard] = []
        self._pending_mismatch: tuple[list[MatchingCard], int] | None = None
        self._feedback = ""
        self._feedback_color = TEXT_COLOR
        self._feedback_until = 0
        self._finished = False
        self._finished_message = "太棒了！"
        self._layout_cards()

    def _layout_cards(self) -> None:
        """Set up card bounds for the two-column and memory layouts."""
        margin = 30
        center_gap = 20
        self.column_card_width = min(
            500, (self.screen_width - margin * 2 - center_gap) // 2
        )
        self.column_row_gap = 6
        self.column_top = 160
        list_bottom = self.screen_height - self.feedback_font.get_height() - 16
        list_height = max(1, list_bottom - self.column_top)
        self.column_card_height = min(
            40,
            max(
                1,
                (
                    list_height
                    - (self.PAIR_COUNT - 1) * self.column_row_gap
                )
                // self.PAIR_COUNT,
            ),
        )
        total_width = self.column_card_width * 2 + center_gap
        self.column_left = (self.screen_width - total_width) // 2

        memory_columns = 4
        memory_gap_x = 12
        memory_margin = 28
        self.memory_card_width = (
            self.screen_width - memory_margin * 2
            - memory_gap_x * (memory_columns - 1)
        ) // memory_columns
        self.memory_card_height = min(
            58,
            max(
                1,
                (
                    self.screen_height
                    - 50
                    - 160
                    - 4 * 8
                )
                // 5,
            ),
        )
        self.memory_gap_y = 8
        self.memory_top = 160

    def start_mode(self, mode: str, now_ms: int | None = None) -> None:
        """Start a fresh round for one of the available modes."""
        if mode not in self.mode_buttons:
            raise ValueError(f"Unknown matching mode: {mode!r}")

        now = pygame.time.get_ticks() if now_ms is None else now_ms
        self.mode = mode
        self.score = 0
        self.total_steps = 0
        self.combo = 0
        self.max_combo = 0
        self.matched_pairs = 0
        self.wrong_match_count = 0
        self._research_logged = False
        self.remaining_ms = self.SPEED_DURATION_MS
        self._penalty_ms = 0
        self._time_bonus_ms = 0
        self.preview_active = mode == MEMORY_MODE
        self.preview_ends_at = now + self.MEMORY_PREVIEW_MS
        self._memory_ready_until = (
            self.preview_ends_at + self.MEMORY_READY_PROMPT_MS
        )
        self._round_started_at = now
        self._selected_cards.clear()
        self._pending_mismatch = None
        self._feedback = ""
        self._finished = False
        self._finished_message = "太棒了！"
        self.session_wrong_words = []
        self.review_buttons = []
        self._review_buttons_ready = False
        self.review_scroll_offset = 0
        self._round_words: list[VocabularyEntry] = []
        self.cards = []

        selected_words = random.sample(self._valid_words, self.PAIR_COUNT)
        self._round_words = selected_words
        if mode == MEMORY_MODE:
            self._build_memory_cards(selected_words)
        else:
            self._build_column_cards(selected_words)
        for key, button in self.mode_buttons.items():
            button.selected = key == mode
            button.background_color = (
                INACTIVE_MODE_COLOR if key != mode else ACTIVE_MODE_COLOR
            )
            button.hover_color = (
                INACTIVE_MODE_HOVER_COLOR if key != mode else ACTIVE_MODE_COLOR
            )
            button.text_color = (255, 255, 255) if key == mode else TEXT_COLOR

    def restart(self, now_ms: int | None = None) -> None:
        """Replay the current mode, or return to mode selection."""
        if self.mode is None:
            self._finished = False
            return
        self.start_mode(self.mode, now_ms)

    def _build_column_cards(self, words: list[VocabularyEntry]) -> None:
        left_order = list(range(self.PAIR_COUNT))
        right_order = list(range(self.PAIR_COUNT))
        random.shuffle(left_order)
        random.shuffle(right_order)
        for position in range(self.PAIR_COUNT):
            y = self.column_top + position * (
                self.column_card_height + self.column_row_gap
            )
            left_rect = pygame.Rect(
                self.column_left, y, self.column_card_width,
                self.column_card_height,
            )
            right_rect = pygame.Rect(
                self.column_left + self.column_card_width + 20,
                y, self.column_card_width, self.column_card_height,
            )
            left_word = words[left_order[position]]
            right_word = words[right_order[position]]
            self.cards.append(
                MatchingCard(
                    left_order[position], left_word["hanzi"], "hanzi", left_rect
                )
            )
            self.cards.append(
                MatchingCard(
                    right_order[position], right_word["pinyin"], "pinyin", right_rect
                )
            )

    def _build_memory_cards(self, words: list[VocabularyEntry]) -> None:
        pairs: list[MatchingCard] = []
        for index, word in enumerate(words):
            pairs.append(
                MatchingCard(index, word["hanzi"], "hanzi", pygame.Rect(0, 0, 1, 1))
            )
            pairs.append(
                MatchingCard(index, word["pinyin"], "pinyin", pygame.Rect(0, 0, 1, 1))
            )
        random.shuffle(pairs)
        for position, card in enumerate(pairs):
            column = position % 4
            row = position // 4
            x = 28 + column * (self.memory_card_width + 12)
            y = self.memory_top + row * (self.memory_card_height + self.memory_gap_y)
            card.rect = pygame.Rect(
                x, y, self.memory_card_width, self.memory_card_height
            )
            card.revealed = True
        self.cards = pairs

    def handle_event(self, event: pygame.event.Event) -> str | None:
        """Route home, mode, replay, and card clicks."""
        if self.back_button.is_clicked(event):
            return "home"
        if self._finished and event.type == pygame.MOUSEWHEEL:
            if self.session_wrong_words:
                self.review_scroll_offset = max(
                    0,
                    min(
                        max(
                            0,
                            len(self.session_wrong_words)
                            - REVIEW_VISIBLE_LIMIT,
                        ),
                        self.review_scroll_offset - event.y,
                    ),
                )
                self._build_review_buttons()
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None

        for mode, button in self.mode_buttons.items():
            if button.is_clicked(event):
                self.start_mode(mode)
                return None

        if self._finished:
            if self.save_all_button.is_clicked(event):
                self._save_all_review_words()
                return None
            for index, button in enumerate(self.review_buttons):
                if button.is_clicked(event):
                    self._toggle_review_word(
                        self.review_scroll_offset + index
                    )
                    return None
            if self.replay_button.is_clicked(event):
                self.restart()
            return None
        if self.mode is None:
            return None
        if self.preview_active or self._pending_mismatch is not None:
            return None

        for card in self.cards:
            if card.matched or not card.rect.collidepoint(event.pos):
                continue
            if self.mode == MEMORY_MODE:
                self._select_memory_card(card)
            else:
                self._select_column_card(card)
            break
        return None

    def _select_column_card(self, card: MatchingCard) -> None:
        if card in self._selected_cards:
            return
        opposite_kind = "pinyin" if card.kind == "hanzi" else "hanzi"
        opposite = next(
            (selected for selected in self._selected_cards
             if selected.kind == opposite_kind),
            None,
        )
        if opposite is None:
            self._selected_cards = [card]
            return
        self._selected_cards = [opposite, card]
        if opposite.pair_index == card.pair_index:
            self._resolve_match([opposite, card])
        else:
            self._record_wrong_match([opposite, card])
            self._resolve_mismatch([opposite, card], pygame.time.get_ticks())

    def _select_memory_card(self, card: MatchingCard) -> None:
        if card.revealed or card.matched:
            return
        card.revealed = True
        self._selected_cards.append(card)
        if len(self._selected_cards) < 2:
            return
        self.total_steps += 1
        first, second = self._selected_cards
        if (
            first.pair_index == second.pair_index
            and first.kind != second.kind
        ):
            self._resolve_match([first, second])
        else:
            self._record_wrong_match([first, second])
            self._resolve_mismatch(
                [first, second], pygame.time.get_ticks(), memory=True
            )

    def _record_wrong_match(self, cards: list[MatchingCard]) -> None:
        """Track each involved vocabulary entry once per round."""
        hanzi_cards = [card for card in cards if card.kind == "hanzi"]
        relevant_cards = hanzi_cards if hanzi_cards else cards
        for pair_index in {card.pair_index for card in relevant_cards}:
            word = self._round_words[pair_index]
            if not any(
                self._review_key(existing) == self._review_key(word)
                for existing in self.session_wrong_words
            ):
                self.session_wrong_words.append(
                    {**word, "lesson": self.lesson}
                )

    def _resolve_match(self, cards: list[MatchingCard]) -> None:
        for card in cards:
            card.matched = True
        self._selected_cards.clear()
        self.matched_pairs += 1
        if self.mode != MEMORY_MODE:
            self.score += 10
        if self.mode == SPEED_MODE:
            self.combo += 1
            self.max_combo = max(self.max_combo, self.combo)
            self._time_bonus_ms += 2_000
            elapsed = max(0, pygame.time.get_ticks() - self._round_started_at)
            self.remaining_ms = max(
                0,
                self.SPEED_DURATION_MS
                - elapsed
                - self._penalty_ms
                + self._time_bonus_ms,
            )
            self._set_feedback(f"配對成功！ +10  Combo x{self.combo}", MATCHED_COLOR)
        elif self.mode == PRACTICE_MODE:
            self._set_feedback("配對成功！ +10", MATCHED_COLOR)
        if self.matched_pairs == self.PAIR_COUNT:
            if self.mode == MEMORY_MODE:
                self._finish(f"太棒了！ Great Job! (用了 {self.total_steps} 步)")
            else:
                self._finish("全部配對完成！")

    def _resolve_mismatch(
        self,
        cards: list[MatchingCard],
        now_ms: int,
        memory: bool = False,
    ) -> None:
        self.wrong_match_count += 1
        self._selected_cards = list(cards)
        if self.mode == SPEED_MODE:
            self._penalty_ms += 3_000
            elapsed = max(0, now_ms - self._round_started_at)
            self.remaining_ms = max(
                0,
                self.SPEED_DURATION_MS
                - elapsed
                - self._penalty_ms
                + self._time_bonus_ms,
            )
            self.combo = 0
            self._set_feedback("配對錯誤！ -3 秒  Combo 歸零", ERROR_COLOR)
        else:
            self._set_feedback("配對不正確，請再試一次", ERROR_COLOR)
        delay = self.MISMATCH_DELAY_MS if memory else self.FEEDBACK_DELAY_MS
        self._pending_mismatch = (list(cards), now_ms + delay)
        if self.mode == SPEED_MODE and self.remaining_ms == 0:
            self._finish("時間到！")

    def _set_feedback(self, message: str, color: tuple[int, int, int]) -> None:
        self._feedback = message
        self._feedback_color = color
        self._feedback_until = pygame.time.get_ticks() + self.FEEDBACK_DELAY_MS

    def _finish(self, message: str) -> None:
        self._finished = True
        self._finished_message = message
        self.preview_active = False
        self._pending_mismatch = None
        self._selected_cards.clear()
        self._log_research_results()

    def _log_research_results(self) -> None:
        """Record this completed matching round once."""
        if self._research_logged:
            return
        self.data_logger.log_game_result(
            self.participant_id,
            self.lesson,
            f"Matching ({self.mode})",
            self.PAIR_COUNT,
            self.PAIR_COUNT + self.wrong_match_count,
            self.wrong_match_count,
            self.session_wrong_words,
            hit_count=self.PAIR_COUNT,
        )
        self._research_logged = True

    def update(self, now_ms: int | None = None) -> None:
        """Update countdown, preview, and delayed card resets without blocking."""
        now = pygame.time.get_ticks() if now_ms is None else now_ms
        if self.mode is None or self._finished:
            return

        if self.mode == SPEED_MODE:
            elapsed = max(0, now - self._round_started_at)
            self.remaining_ms = max(
                0,
                self.SPEED_DURATION_MS
                - elapsed
                - self._penalty_ms
                + self._time_bonus_ms,
            )
            if self.remaining_ms == 0:
                self._finish("時間到！")
                return

        if self.preview_active and now >= self.preview_ends_at:
            self.preview_active = False
            for card in self.cards:
                if not card.matched:
                    card.revealed = False

        if self._pending_mismatch is not None:
            cards, reset_at = self._pending_mismatch
            if now >= reset_at:
                if self.mode == MEMORY_MODE:
                    for card in cards:
                        if not card.matched:
                            card.revealed = False
                self._pending_mismatch = None
                self._selected_cards.clear()

        if self._feedback and now >= self._feedback_until:
            self._feedback = ""
        if self._finished and not self._review_buttons_ready:
            self._build_review_buttons()

    def draw(self, surface: pygame.Surface) -> None:
        """Draw mode selection, active cards, or the completion screen."""
        surface.fill(BACKGROUND_COLOR)
        self.back_button.draw(surface, self.body_font)

        lesson_title = self.title_font.render(
            f"第 {self.lesson_number} 課｜配對遊戲 Matching Game",
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(
            lesson_title,
            lesson_title.get_rect(center=(self.screen_width // 2, 35)),
        )
        for button in self.mode_buttons.values():
            button.draw(surface, self.body_font, self.subtitle_font)

        if self.mode is None:
            self._draw_mode_selection(surface)
        elif self._finished:
            self._draw_result(surface)
        else:
            self._draw_game(surface)

    def _draw_mode_selection(self, surface: pygame.Surface) -> None:
        heading = self.title_font.render(
            "請選擇配對模式  Select a Matching Mode",
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(
            heading,
            heading.get_rect(center=(self.screen_width // 2, 190)),
        )
        descriptions = {
            PRACTICE_MODE: "無時間限制，配對漢字與拼音，輕鬆熟悉詞彙。",
            SPEED_MODE: "挑戰 30 秒倒數，答對累積分數與連擊。",
            MEMORY_MODE: "先記住卡片位置，再翻開兩張找出配對。",
        }
        for mode, button in self.mode_buttons.items():
            description = self.small_font.render(
                descriptions[mode], ANTIALIAS, MUTED_COLOR
            )
            surface.blit(
                description,
                description.get_rect(
                    center=(button.rect.centerx, button.rect.bottom + 25)
                ),
            )

    def _draw_game(self, surface: pygame.Surface) -> None:
        self._draw_status(surface)
        if self.mode == MEMORY_MODE:
            self._draw_memory_cards(surface)
        else:
            self._draw_column_cards(surface)

        if self.mode == MEMORY_MODE:
            return
        message = self._feedback
        color = self._feedback_color
        if message:
            feedback = self.feedback_font.render(message, ANTIALIAS, color)
            surface.blit(
                feedback,
                feedback.get_rect(
                    center=(self.screen_width // 2, self.screen_height - 25)
                ),
            )

    def _draw_status(self, surface: pygame.Surface) -> None:
        if self.mode == MEMORY_MODE and (
            self.preview_active or pygame.time.get_ticks() < self._memory_ready_until
        ):
            now = pygame.time.get_ticks()
            if self.preview_active:
                status = "請記住卡片位置！ (3s)"
                alpha = 255
            else:
                status = "開始配對！"
                fade_duration = 700
                alpha = max(
                    0,
                    min(
                        255,
                        int(
                            255
                            * (self._memory_ready_until - now)
                            / fade_duration
                        ),
                    ),
                )
            rendered = self.feedback_font.render(
                status, ANTIALIAS, ASSESSMENT_BLUE
            )
            rendered.set_alpha(alpha)
        elif self.mode == SPEED_MODE:
            status = (
                f"時間 Time: {self.remaining_ms // 1000} 秒"
                f"     分數 Score: {self.score}"
                f"     連擊 Combo: {self.combo}"
            )
            rendered = self.body_font.render(status, ANTIALIAS, TEXT_COLOR)
        elif self.mode == MEMORY_MODE:
            status = f"翻牌總步數 Total Steps: {self.total_steps}"
            rendered = self.body_font.render(status, ANTIALIAS, TEXT_COLOR)
        else:
            status = (
                f"分數 Score: {self.score}"
                f"     已完成 Matched: {self.matched_pairs}/{self.PAIR_COUNT}"
            )
            rendered = self.body_font.render(status, ANTIALIAS, TEXT_COLOR)
        surface.blit(
            rendered,
            rendered.get_rect(center=(self.screen_width // 2, 136)),
        )

    def _draw_column_cards(self, surface: pygame.Surface) -> None:
        for card in self.cards:
            if card.matched:
                continue
            selected = card in self._selected_cards
            color = SELECTED_COLOR if selected else CARD_COLOR
            border = ERROR_COLOR if (
                self._pending_mismatch is not None and selected
            ) else CARD_BORDER_COLOR
            pygame.draw.rect(surface, color, card.rect, border_radius=10)
            pygame.draw.rect(surface, border, card.rect, width=2, border_radius=10)
            font = self.pinyin_font if card.kind == "pinyin" else self.card_font
            text = font.render(card.text, ANTIALIAS, TEXT_COLOR)
            surface.blit(text, text.get_rect(center=card.rect.center))

    def _draw_memory_cards(self, surface: pygame.Surface) -> None:
        for card in self.cards:
            if card.matched and self.mode != MEMORY_MODE:
                continue
            is_visible = self.preview_active or card.revealed
            if is_visible:
                fill = (218, 240, 230) if card.matched else SELECTED_COLOR
                label = card.text
                font = self.pinyin_font if card.kind == "pinyin" else self.card_font
                color = MATCHED_COLOR if card.matched else TEXT_COLOR
            else:
                fill = BUTTON_COLOR
                label = "?"
                font = self.title_font
                color = (255, 255, 255)
            pygame.draw.rect(surface, fill, card.rect, border_radius=12)
            pygame.draw.rect(
                surface, CARD_BORDER_COLOR, card.rect, width=2, border_radius=12
            )
            text = font.render(label, ANTIALIAS, color)
            surface.blit(text, text.get_rect(center=card.rect.center))

    def _draw_result(self, surface: pygame.Surface) -> None:
        heading = self.title_font.render(
            self._finished_message, ANTIALIAS, MATCHED_COLOR
        )
        if self.mode == MEMORY_MODE:
            surface.blit(
                heading,
                heading.get_rect(center=(self.screen_width // 2, 143)),
            )
            self._draw_wrong_word_summary(surface)
            self.replay_button.draw(
                surface,
                self.body_font,
                self.subtitle_font,
                content_offset_y=REPLAY_BUTTON_TEXT_OFFSET_Y,
            )
            return
        score = self.title_font.render(
            f"總分 Score: {self.score}", ANTIALIAS, TEXT_COLOR
        )
        surface.blit(
            heading,
            heading.get_rect(center=(self.screen_width // 2, 145)),
        )
        surface.blit(
            score,
            score.get_rect(center=(self.screen_width // 2, 185)),
        )
        self._draw_wrong_word_summary(surface)
        if self.mode == SPEED_MODE:
            combo = self.body_font.render(
                f"最高連擊 Combo: {self.max_combo}", ANTIALIAS, MUTED_COLOR
            )
            surface.blit(
                combo,
                combo.get_rect(center=(self.screen_width // 2, 210)),
            )
        self.replay_button.draw(
            surface,
            self.body_font,
            self.subtitle_font,
            content_offset_y=REPLAY_BUTTON_TEXT_OFFSET_Y,
        )

    def _review_key(self, word: VocabularyEntry) -> tuple[str, str, str]:
        return (
            self.lesson,
            str(word.get("hanzi", "")).strip(),
            str(word.get("pinyin", "")).strip(),
        )

    def _is_reviewed(self, word: VocabularyEntry) -> bool:
        key = self._review_key(word)
        return any(
            (
                str(item.get("lesson", self.lesson)),
                str(item.get("hanzi", "")).strip(),
                str(item.get("pinyin", "")).strip(),
            )
            == key
            for item in review_words
        )

    def _build_review_buttons(self) -> None:
        self.review_buttons = []
        visible_words = self.session_wrong_words[
            self.review_scroll_offset:
            self.review_scroll_offset + REVIEW_VISIBLE_LIMIT
        ]
        button_width = min(220, self.screen_width - REVIEW_CARD_MARGIN * 2 - 24)
        button_height = 32
        button_x = self.screen_width - REVIEW_CARD_MARGIN - 12 - button_width
        first_y = REVIEW_LIST_TOP
        for index, word in enumerate(visible_words):
            self.review_buttons.append(
                Button(
                    button_x,
                    first_y
                    + index * REVIEW_ROW_SPACING
                    + (REVIEW_CARD_HEIGHT - button_height) // 2,
                    button_width,
                    button_height,
                    "★ 已收藏" if self._is_reviewed(word) else "☆ 存入錯題本",
                    (255, 255, 255),
                    (232, 239, 248),
                    (255, 255, 255),
                    TEXT_COLOR,
                )
            )
        self._review_buttons_ready = True

    def _toggle_review_word(self, index: int) -> None:
        word = self.session_wrong_words[index]
        key = self._review_key(word)
        existing_index = next(
            (
                item_index
                for item_index, item in enumerate(review_words)
                if (
                    str(item.get("lesson", self.lesson)),
                    str(item.get("hanzi", "")).strip(),
                    str(item.get("pinyin", "")).strip(),
                )
                == key
            ),
            None,
        )
        if existing_index is None:
            review_words.append({**word, "lesson": self.lesson})
        else:
            review_words.pop(existing_index)
        self._build_review_buttons()
        self._update_save_all_button()

    def _save_all_review_words(self) -> None:
        wrong_keys = {
            self._review_key(word) for word in self.session_wrong_words
        }
        if self.session_wrong_words and all(
            self._is_reviewed(word) for word in self.session_wrong_words
        ):
            review_words[:] = [
                word
                for word in review_words
                if self._review_key(word) not in wrong_keys
            ]
        else:
            existing = {self._review_key(word) for word in review_words}
            for word in self.session_wrong_words:
                key = self._review_key(word)
                if key not in existing:
                    review_words.append({**word, "lesson": self.lesson})
                    existing.add(key)
        self._build_review_buttons()
        self._update_save_all_button()

    def _update_save_all_button(self) -> None:
        self.save_all_button.text = (
            "★ 取消全部 Deselect All"
            if self.session_wrong_words
            and all(
                self._is_reviewed(word) for word in self.session_wrong_words
            )
            else "★ 全部收藏 Save All"
        )

    def _review_viewport(self) -> pygame.Rect:
        return pygame.Rect(
            REVIEW_CARD_MARGIN,
            REVIEW_LIST_TOP,
            self.screen_width - REVIEW_CARD_MARGIN * 2,
            REVIEW_LIST_BOTTOM - REVIEW_LIST_TOP,
        )

    def _draw_wrong_word_summary(self, surface: pygame.Surface) -> None:
        if not self.session_wrong_words:
            return
        if not self._review_buttons_ready:
            self._build_review_buttons()

        heading = self.small_font.render(
            "本次需複習的生詞 Words to Review",
            ANTIALIAS,
            MUTED_COLOR,
        )
        surface.blit(
            heading,
            heading.get_rect(center=(self.screen_width // 2, 230)),
        )
        self._update_save_all_button()
        self.save_all_button.draw(surface, self.review_button_font)
        clip = surface.get_clip()
        surface.set_clip(self._review_viewport())
        visible_words = self.session_wrong_words[
            self.review_scroll_offset:
            self.review_scroll_offset + REVIEW_VISIBLE_LIMIT
        ]
        for word, button in zip(visible_words, self.review_buttons):
            center_y = button.rect.centery
            row_rect = pygame.Rect(
                REVIEW_CARD_MARGIN,
                button.rect.y
                - (REVIEW_CARD_HEIGHT - button.rect.height) // 2,
                self.screen_width - REVIEW_CARD_MARGIN * 2,
                REVIEW_CARD_HEIGHT,
            )
            pygame.draw.rect(
                surface,
                CARD_COLOR,
                row_rect,
                border_radius=9,
            )
            pygame.draw.rect(
                surface,
                CARD_BORDER_COLOR,
                row_rect,
                width=1,
                border_radius=9,
            )
            hanzi = self.review_font.render(
                str(word.get("hanzi", "")), ANTIALIAS, TEXT_COLOR
            )
            pinyin = self.review_pinyin_font.render(
                str(word.get("pinyin", "")), ANTIALIAS, TEXT_COLOR
            )
            hanzi_x = row_rect.left + 20
            pinyin_x = max(
                row_rect.left + 190,
                hanzi_x + hanzi.get_width() + 28,
            )
            surface.blit(hanzi, hanzi.get_rect(midleft=(hanzi_x, center_y)))
            surface.blit(pinyin, pinyin.get_rect(midleft=(pinyin_x, center_y)))
            button.draw(surface, self.review_button_font)
            self._draw_review_star(
                surface,
                button.rect.left + 17,
                center_y,
                self._is_reviewed(word),
            )
        surface.set_clip(clip)
        if len(self.session_wrong_words) > REVIEW_VISIBLE_LIMIT:
            hint = self.subtitle_font.render(
                "（可使用滾輪往下滑動查看更多錯題）",
                ANTIALIAS,
                MUTED_COLOR,
            )
            surface.blit(
                hint,
                hint.get_rect(center=(self.screen_width // 2, REVIEW_HINT_Y)),
            )

    def _draw_review_star(
        self,
        surface: pygame.Surface,
        center_x: int,
        center_y: int,
        is_reviewed: bool,
    ) -> None:
        points = (
            (center_x, center_y - 7),
            (center_x + 2, center_y - 2),
            (center_x + 7, center_y - 2),
            (center_x + 3, center_y + 1),
            (center_x + 5, center_y + 6),
            (center_x, center_y + 3),
            (center_x - 5, center_y + 6),
            (center_x - 3, center_y + 1),
            (center_x - 7, center_y - 2),
            (center_x - 2, center_y - 2),
        )
        fill_color = REVIEW_STAR_COLOR if is_reviewed else (255, 255, 255)
        pygame.draw.polygon(surface, fill_color, points)
        pygame.draw.polygon(surface, REVIEW_STAR_BORDER_COLOR, points, 1)
