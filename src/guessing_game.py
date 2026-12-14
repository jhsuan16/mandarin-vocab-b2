"""Four-option Chinese vocabulary quiz."""

import random

import pygame

from src.data_loader import VocabularyEntry
from src.data_logger import DataLogger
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
BUTTON_COLOR = (65, 105, 160)
BUTTON_HOVER_COLOR = (90, 140, 195)
CORRECT_COLOR = (35, 145, 105)
ASSESSMENT_BLUE = (50, 103, 178)
ASSESSMENT_ORANGE = (210, 132, 35)
CORRECT_BACKGROUND = (222, 244, 232)
WRONG_COLOR = (190, 77, 77)
WRONG_BACKGROUND = (255, 229, 229)
WRONG_FEEDBACK_DURATION_MS = 1_500
REVIEW_STAR_COLOR = (244, 184, 48)
REVIEW_STAR_BORDER_COLOR = (179, 125, 25)
REVIEW_CARD_COLOR = (255, 255, 255)
REVIEW_CARD_BORDER_COLOR = (218, 226, 236)
REVIEW_CARD_MARGIN = 80
REVIEW_CARD_HEIGHT = 44
REVIEW_ROW_SPACING = 52
REVIEW_VISIBLE_LIMIT = 5
REVIEW_LIST_TOP = 220
REVIEW_LIST_BOTTOM = 476
REVIEW_HINT_Y = 480


class GuessingGame:
    """Run a ten-question lesson quiz with non-blocking answer feedback."""

    GAME_TYPE = "Word Guessing"
    QUESTION_COUNT = 10
    FEEDBACK_DURATION_MS = 600
    QUESTION_TYPES = (
        "hanzi_to_pinyin",
        "pinyin_to_hanzi",
    )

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
        self.title_font = font_manager.get_font(23, bold=True)
        self.prompt_font = font_manager.get_font(28, bold=True)
        self.option_font = font_manager.get_font(25)
        self.pinyin_font = font_manager.get_pinyin_font(25, bold=True)
        self.back_font = font_manager.get_font(15)
        self.feedback_font = font_manager.get_font(22, bold=True)
        self.button_font = font_manager.get_font(20)
        self.subtitle_font = font_manager.get_font(16)
        self.back_button = Button(
            20,
            20,
            190,
            40,
            "← 回主頁 Home",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
        )
        self.words = self._normalize_words(words)
        if len(self.words) < self.QUESTION_COUNT:
            raise ValueError(
                f"Guessing game requires at least {self.QUESTION_COUNT} "
                f"distinct vocabulary "
                f"items for {lesson!r}"
            )

        self.option_rects = self._create_option_rects()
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
        self.wrong_words: list[VocabularyEntry] = []
        self.review_buttons: list[Button] = []
        self.feedback_pinyin_font = font_manager.get_pinyin_font(24, bold=True)
        self.review_font = font_manager.get_font(18, bold=True)
        self.review_pinyin_font = font_manager.get_pinyin_font(18, bold=True)
        self.review_button_font = font_manager.get_font(15, bold=True)
        self.review_scroll_offset = 0
        self.save_all_button = Button(
            self.screen_width - 292,
            174,
            212,
            32,
            "⭐ 全部收藏 Save All",
            (255, 255, 255),
            (232, 239, 248),
            (255, 255, 255),
            TEXT_COLOR,
        )
        self.restart()

    def _normalize_words(
        self,
        words: list[VocabularyEntry],
    ) -> list[VocabularyEntry]:
        """Keep distinct vocabulary entries with usable Chinese and pinyin."""
        unique: dict[tuple[str, str], VocabularyEntry] = {}
        for word in words:
            hanzi = word.get("hanzi")
            pinyin = word.get("pinyin")
            if (
                isinstance(hanzi, str)
                and hanzi.strip()
                and isinstance(pinyin, str)
                and pinyin.strip()
            ):
                unique[(hanzi.strip(), pinyin.strip())] = word
        return list(unique.values())

    def _create_option_rects(self) -> list[pygame.Rect]:
        """Place four large answer buttons in a centered two-by-two grid."""
        gap_x = 24
        gap_y = 18
        button_width = min(420, (self.screen_width - 80 - gap_x) // 2)
        button_height = 72
        start_x = (self.screen_width - (button_width * 2 + gap_x)) // 2
        start_y = 270
        return [
            pygame.Rect(
                start_x + (index % 2) * (button_width + gap_x),
                start_y + (index // 2) * (button_height + gap_y),
                button_width,
                button_height,
            )
            for index in range(4)
        ]

    def restart(self) -> None:
        """Prepare ten distinct questions and reset the score."""
        self._research_logged = False
        self.questions = random.sample(self.words, self.QUESTION_COUNT)
        question_types = list(self.QUESTION_TYPES)
        question_types.extend(
            random.choices(self.QUESTION_TYPES, k=self.QUESTION_COUNT - len(question_types))
        )
        random.shuffle(question_types)
        self.question_types = question_types
        self.question_index = 0
        self.score = 0
        self.answer_locked = False
        self.feedback_started_at = 0
        self.feedback_text = ""
        self.feedback_color = CORRECT_COLOR
        self.selected_option: int | None = None
        self.last_answer_correct = False
        self.wrong_words = []
        self.review_buttons = []
        self.review_scroll_offset = 0
        self._prepare_question()

    def _prepare_question(self) -> None:
        """Choose a hint and four choices for the active question."""
        if self.question_index >= len(self.questions):
            self.current_word = None
            self.current_prompt = ""
            self.prompt_kind = ""
            self.options: list[VocabularyEntry] = []
            self.correct_option: int | None = None
            self._build_review_buttons()
            self._log_research_results()
            return

        self.current_word = self.questions[self.question_index]
        self.question_type = self.question_types[self.question_index]
        if self.question_type == "hanzi_to_pinyin":
            self.prompt_kind = "請選擇正確的拼音 (Select Pinyin)"
            self.current_prompt = str(self.current_word["hanzi"]).strip()
            answer_key = "pinyin"
        else:
            self.prompt_kind = "請選擇正確的漢字 (Select Character)"
            self.current_prompt = str(self.current_word["pinyin"]).strip()
            answer_key = "hanzi"

        answer_text = str(self.current_word[answer_key]).strip()
        distractors = [
            word
            for word in self.words
            if word is not self.current_word
            and isinstance(word.get(answer_key), str)
            and str(word[answer_key]).strip() != answer_text
        ]
        if len(distractors) < 3:
            raise ValueError(
                f"Guessing game needs three distinct distractors for "
                f"{self.lesson!r}"
            )

        option_words = [
            self.current_word,
            *random.sample(distractors, 3),
        ]
        random.shuffle(option_words)
        self.option_texts = [
            str(word[answer_key]).strip() for word in option_words
        ]
        self.correct_option = next(
            index
            for index, option in enumerate(option_words)
            if option is self.current_word
        )
        self.option_buttons = [
            self._make_option_button(rect, text)
            for rect, text in zip(self.option_rects, self.option_texts)
        ]

    def _make_option_button(
        self,
        rect: pygame.Rect,
        text: str,
    ) -> Button:
        return Button(
            rect.x,
            rect.y,
            rect.width,
            rect.height,
            text,
            (255, 255, 255),
            BUTTON_HOVER_COLOR,
            CORRECT_BACKGROUND,
            TEXT_COLOR,
        )

    def handle_event(self, event: pygame.event.Event) -> str | None:
        """Handle answer selection, replay, and the persistent home control."""
        if self.is_complete and event.type == pygame.MOUSEWHEEL:
            if self.wrong_words:
                self.review_scroll_offset = max(
                    0,
                    min(
                        max(0, len(self.wrong_words) - REVIEW_VISIBLE_LIMIT),
                        self.review_scroll_offset - event.y,
                    ),
                )
                self._build_review_buttons()
            return None

        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None

        if self.back_button.is_clicked(event):
            return "home"

        if self.is_complete:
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

        if self.answer_locked:
            return None

        for index, button in enumerate(self.option_buttons):
            if button.is_clicked(event):
                self._submit_answer(index, pygame.time.get_ticks())
                return None
        return None

    def _submit_answer(self, option_index: int, now_ms: int) -> None:
        """Score the answer and lock the choices during brief feedback."""
        if self.answer_locked or self.correct_option is None:
            return

        self.answer_locked = True
        self.selected_option = option_index
        self.last_answer_correct = option_index == self.correct_option
        if self.last_answer_correct:
            self.score += 10
            self.feedback_text = "答對了！ +10"
            self.feedback_color = CORRECT_COLOR
            selected_color = CORRECT_BACKGROUND
        else:
            self.score -= 5
            self.feedback_text = "答錯了！ -5"
            self.feedback_color = WRONG_COLOR
            selected_color = WRONG_BACKGROUND
            self._record_wrong_word()

        self.option_buttons[option_index].selected = True
        self.option_buttons[option_index].selected_color = selected_color
        self.option_buttons[option_index].text_color = self.feedback_color
        if not self.last_answer_correct and self.correct_option is not None:
            correct_button = self.option_buttons[self.correct_option]
            correct_button.selected = True
            correct_button.selected_color = CORRECT_BACKGROUND
            correct_button.text_color = CORRECT_COLOR
        self.feedback_started_at = now_ms

    def _record_wrong_word(self) -> None:
        """Record each missed vocabulary entry once for this game session."""
        if self.current_word is None:
            return

        hanzi = str(self.current_word.get("hanzi", "")).strip()
        pinyin = str(self.current_word.get("pinyin", "")).strip()
        if any(
            str(entry.get("hanzi", entry.get("word", ""))).strip() == hanzi
            and str(entry.get("pinyin", "")).strip() == pinyin
            and str(entry.get("lesson", self.lesson)) == self.lesson
            for entry in self.wrong_words
        ):
            return

        entry = dict(self.current_word)
        entry.update(
            {
                "word": hanzi,
                "hanzi": hanzi,
                "pinyin": pinyin,
                "lesson": self.lesson,
            }
        )
        self.wrong_words.append(entry)

    def update(self, now_ms: int | None = None) -> None:
        """Advance to the next question after non-blocking feedback."""
        if not self.answer_locked:
            return
        current_time = pygame.time.get_ticks() if now_ms is None else now_ms
        feedback_duration = (
            self.FEEDBACK_DURATION_MS
            if self.last_answer_correct
            else WRONG_FEEDBACK_DURATION_MS
        )
        if current_time - self.feedback_started_at < feedback_duration:
            return

        self.question_index += 1
        self.answer_locked = False
        self.selected_option = None
        self.feedback_text = ""
        self.last_answer_correct = False
        self._prepare_question()

    def _log_research_results(self) -> None:
        """Write this completed quiz exactly once."""
        if self._research_logged:
            return
        wrong_count = len(self.wrong_words)
        vocabulary_total = self.QUESTION_COUNT
        self.data_logger.log_game_result(
            self.participant_id,
            self.lesson,
            self.GAME_TYPE,
            vocabulary_total,
            vocabulary_total,
            wrong_count,
            self.wrong_words,
            hit_count=vocabulary_total - wrong_count,
        )
        self._research_logged = True

    @property
    def is_complete(self) -> bool:
        return self.question_index >= len(self.questions)

    def draw(self, surface: pygame.Surface) -> None:
        """Render the quiz, its feedback, or the final score screen."""
        surface.fill(BACKGROUND_COLOR)
        self.back_button.draw(surface, self.back_font)
        title = self.title_font.render(
            self._title_text(),
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(
            title,
            title.get_rect(
                midtop=(
                    self.screen_width // 2,
                    35 if self.is_complete else 22,
                )
            ),
        )

        if self.is_complete:
            self._draw_completion(surface)
            return

        status = self.subtitle_font.render(
            f"第 {self.question_index + 1} / {self.QUESTION_COUNT} 題"
            f"    分數 Score: {self.score}",
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(
            status,
            status.get_rect(center=(self.screen_width // 2, 88)),
        )

        prompt_label = self.subtitle_font.render(
            self.prompt_kind,
            ANTIALIAS,
            MUTED_COLOR,
        )
        surface.blit(
            prompt_label,
            prompt_label.get_rect(center=(self.screen_width // 2, 145)),
        )
        prompt_font = (
            self.pinyin_font
            if self.question_type == "pinyin_to_hanzi"
            else self.prompt_font
        )
        prompt = prompt_font.render(
            self.current_prompt,
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(
            prompt,
            prompt.get_rect(center=(self.screen_width // 2, 198)),
        )

        option_font = (
            self.pinyin_font
            if self.question_type == "hanzi_to_pinyin"
            else self.option_font
        )
        for button in self.option_buttons:
            button.draw(surface, option_font)

        if self.feedback_text:
            self._draw_feedback_outline(surface)
            feedback = self.feedback_font.render(
                self.feedback_text,
                ANTIALIAS,
                self.feedback_color,
            )
            surface.blit(
                feedback,
                feedback.get_rect(
                    center=(self.screen_width // 2, self.screen_height - 38)
                ),
            )
    def _draw_feedback_outline(self, surface: pygame.Surface) -> None:
        """Highlight both the incorrect selection and correct option."""
        if self.selected_option is None:
            return

        elapsed = pygame.time.get_ticks() - self.feedback_started_at
        if elapsed >= WRONG_FEEDBACK_DURATION_MS:
            return
        border_width = 2 + (elapsed // 100) % 3
        pygame.draw.rect(
            surface,
            WRONG_COLOR if not self.last_answer_correct else CORRECT_COLOR,
            self.option_buttons[self.selected_option].rect.inflate(6, 6),
            width=border_width,
            border_radius=12,
        )
        if not self.last_answer_correct and self.correct_option is not None:
            pygame.draw.rect(
                surface,
                CORRECT_COLOR,
                self.option_buttons[self.correct_option].rect.inflate(6, 6),
                width=3,
                border_radius=12,
            )

    def _draw_completion(self, surface: pygame.Surface) -> None:
        self._ensure_review_buttons()
        heading_text, heading_color = self._get_assessment()
        heading = self.title_font.render(
            heading_text,
            ANTIALIAS,
            heading_color,
        )
        score = self.prompt_font.render(
            f"總分 Score: {self.score}",
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(
            heading,
            heading.get_rect(center=(self.screen_width // 2, 95)),
        )
        surface.blit(
            score,
            score.get_rect(center=(self.screen_width // 2, 145)),
        )
        section_title = self.subtitle_font.render(
            "本次需複習的生詞 Words to Review",
            ANTIALIAS,
            MUTED_COLOR,
        )
        surface.blit(
            section_title,
            section_title.get_rect(center=(self.screen_width // 2, 190)),
        )
        if not self.wrong_words:
            empty_message = self.subtitle_font.render(
                "本次沒有答錯的生詞！",
                ANTIALIAS,
                CORRECT_COLOR,
            )
            surface.blit(
                empty_message,
                empty_message.get_rect(
                    center=(self.screen_width // 2, 230)
                ),
            )
        else:
            self._update_save_all_button()
            self.save_all_button.draw(surface, self.review_button_font)
            clip = surface.get_clip()
            surface.set_clip(self._review_viewport())
            visible_words = self.wrong_words[
                self.review_scroll_offset:
                self.review_scroll_offset + REVIEW_VISIBLE_LIMIT
            ]
            for word, button in zip(visible_words, self.review_buttons):
                center_y = button.rect.centery
                row_rect = pygame.Rect(
                    REVIEW_CARD_MARGIN,
                    button.rect.y - (REVIEW_CARD_HEIGHT - button.rect.height) // 2,
                    self.screen_width - REVIEW_CARD_MARGIN * 2,
                    REVIEW_CARD_HEIGHT,
                )
                pygame.draw.rect(
                    surface,
                    REVIEW_CARD_COLOR,
                    row_rect,
                    border_radius=9,
                )
                pygame.draw.rect(
                    surface,
                    REVIEW_CARD_BORDER_COLOR,
                    row_rect,
                    width=1,
                    border_radius=9,
                )
                hanzi = self.review_font.render(
                    str(word.get("hanzi", "")),
                    ANTIALIAS,
                    TEXT_COLOR,
                )
                pinyin = self.review_pinyin_font.render(
                    str(word.get("pinyin", "")),
                    ANTIALIAS,
                    TEXT_COLOR,
                )
                hanzi_x = row_rect.left + 20
                pinyin_x = max(row_rect.left + 190, hanzi_x + hanzi.get_width() + 28)
                surface.blit(hanzi, hanzi.get_rect(midleft=(hanzi_x, center_y)))
                surface.blit(pinyin, pinyin.get_rect(midleft=(pinyin_x, center_y)))
                button.draw(surface, self.review_button_font)
                self._draw_star_icon(
                    surface,
                    button.rect.left + 17,
                    center_y,
                    self._is_reviewed(word),
                )
            surface.set_clip(clip)
            self._draw_scroll_hint(surface)
        self.replay_button.draw(
            surface,
            self.button_font,
            self.subtitle_font,
            content_offset_y=REPLAY_BUTTON_TEXT_OFFSET_Y,
        )

    def _build_review_buttons(self) -> None:
        """Place one save-to-review control beside each distinct missed word."""
        button_width = min(220, self.screen_width - REVIEW_CARD_MARGIN * 2 - 24)
        button_height = 32
        button_x = self.screen_width - REVIEW_CARD_MARGIN - 12 - button_width
        self.review_buttons = []
        visible_words = self.wrong_words[
            self.review_scroll_offset:
            self.review_scroll_offset + REVIEW_VISIBLE_LIMIT
        ]
        for index, word in enumerate(visible_words):
            button = Button(
                button_x,
                REVIEW_LIST_TOP + index * REVIEW_ROW_SPACING
                + (REVIEW_CARD_HEIGHT - button_height) // 2,
                button_width,
                button_height,
                "★ 已收藏" if self._is_reviewed(word) else "☆ 存入錯題本",
                (255, 255, 255),
                (232, 239, 248),
                (255, 255, 255),
                TEXT_COLOR,
            )
            self.review_buttons.append(button)

    def _review_viewport(self) -> pygame.Rect:
        return pygame.Rect(
            REVIEW_CARD_MARGIN,
            REVIEW_LIST_TOP,
            self.screen_width - REVIEW_CARD_MARGIN * 2,
            REVIEW_LIST_BOTTOM - REVIEW_LIST_TOP,
        )

    def _draw_scroll_hint(self, surface: pygame.Surface) -> None:
        if len(self.wrong_words) <= REVIEW_VISIBLE_LIMIT:
            return
        hint = self.subtitle_font.render(
            "（可使用滾輪往下滑動查看更多錯題）",
            ANTIALIAS,
            MUTED_COLOR,
        )
        surface.blit(
            hint,
            hint.get_rect(center=(self.screen_width // 2, REVIEW_HINT_Y)),
        )

    def _save_all_review_words(self) -> None:
        from src.listen_game import review_words

        wrong_keys = {self._review_key(word) for word in self.wrong_words}
        if self.wrong_words and all(
            self._is_reviewed(word) for word in self.wrong_words
        ):
            review_words[:] = [
                word
                for word in review_words
                if self._review_key(word) not in wrong_keys
            ]
        else:
            existing = {self._review_key(word) for word in review_words}
            for word in self.wrong_words:
                key = self._review_key(word)
                if key not in existing:
                    review_words.append(dict(word))
                    existing.add(key)
        self._build_review_buttons()
        self._update_save_all_button()

    def _update_save_all_button(self) -> None:
        self.save_all_button.text = (
            "★ 取消全部 Deselect All"
            if self.wrong_words
            and all(self._is_reviewed(word) for word in self.wrong_words)
            else "⭐ 全部收藏 Save All"
        )

    def _ensure_review_buttons(self) -> None:
        if len(self.review_buttons) != min(
            len(self.wrong_words), REVIEW_VISIBLE_LIMIT
        ):
            self._build_review_buttons()

    @staticmethod
    def _review_key(word: VocabularyEntry) -> tuple[str, str, str]:
        return (
            str(word.get("lesson", "")),
            str(word.get("hanzi", word.get("word", ""))).strip(),
            str(word.get("pinyin", "")).strip(),
        )

    def _is_reviewed(self, word: VocabularyEntry) -> bool:
        from src.listen_game import review_words

        key = self._review_key(word)
        return any(self._review_key(item) == key for item in review_words)

    def _toggle_review_word(self, index: int) -> None:
        from src.listen_game import review_words

        word = self.wrong_words[index]
        key = self._review_key(word)
        existing_index = next(
            (
                item_index
                for item_index, entry in enumerate(review_words)
                if self._review_key(entry) == key
            ),
            None,
        )
        if existing_index is None:
            review_words.append(dict(word))
        else:
            review_words.pop(existing_index)
        self._build_review_buttons()
        self._update_save_all_button()

    def _draw_star_icon(
        self,
        surface: pygame.Surface,
        center_x: int,
        center_y: int,
        is_reviewed: bool,
    ) -> None:
        """Draw a star without relying on emoji glyph support."""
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
        color = REVIEW_STAR_COLOR if is_reviewed else (255, 255, 255)
        pygame.draw.polygon(surface, color, points)
        pygame.draw.polygon(surface, REVIEW_STAR_BORDER_COLOR, points, 1)

    def _get_assessment(self) -> tuple[str, tuple[int, int, int]]:
        """Choose a learner-friendly completion message by final score."""
        if self.score >= 70:
            return "太棒了！ Great Job!", CORRECT_COLOR
        if self.score >= 40:
            return "做得好！ Good Job!", ASSESSMENT_BLUE
        return "再加油！ Keep Going!", ASSESSMENT_ORANGE

    def _title_text(self) -> str:
        lesson_number = self.lesson.rsplit("L", 1)[-1]
        return (
            f"第 {lesson_number} 課｜猜生詞 "
            f"(Lesson {lesson_number} | Word Guessing)"
        )
