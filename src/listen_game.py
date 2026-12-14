"""Audio-first Chinese vocabulary quiz."""

import logging
import os
import random
from typing import TypedDict

import pygame

from src.data_loader import VocabularyEntry
from src.data_logger import DataLogger
from src.guessing_game import (
    ASSESSMENT_BLUE,
    ASSESSMENT_ORANGE,
    CORRECT_BACKGROUND,
    CORRECT_COLOR,
    GuessingGame,
    WRONG_BACKGROUND,
    WRONG_COLOR,
)
from src.ui_components import (
    ANTIALIAS,
    REPLAY_BUTTON_TEXT_OFFSET_Y,
    Button,
    FontManager,
)

BACKGROUND_COLOR = (245, 248, 252)
TEXT_COLOR = (30, 58, 90)
MUTED_COLOR = (105, 119, 137)
BUTTON_COLOR = (65, 105, 160)
BUTTON_HOVER_COLOR = (90, 140, 195)
SPEAKER_COLOR = (255, 255, 255)
REVIEW_STAR_COLOR = (244, 184, 48)
REVIEW_STAR_BORDER_COLOR = (179, 125, 25)
CORRECT_OPTION_BORDER = (35, 145, 105)
FEEDBACK_PANEL_COLOR = (255, 255, 255)
REVIEW_CARD_MARGIN = 80
REVIEW_CARD_HEIGHT = 44
REVIEW_ROW_SPACING = 52
REVIEW_VISIBLE_LIMIT = 5
REVIEW_LIST_TOP = 220
REVIEW_LIST_BOTTOM = 476
REVIEW_HINT_Y = 480

OPTION_PADDING_WORDS = ("測試A", "測試B", "測試C")

# Session-wide review list shared by ListenGame instances.
review_words: list[VocabularyEntry] = []


class ListenQuestion(TypedDict):
    """Keep the spoken target, its audio file, and choices together."""

    target: str
    audio_path: str
    options: list[str]


class ListenGame(GuessingGame):
    """Quiz learners on spoken vocabulary with four Chinese choices."""

    GAME_TYPE = "Listen & Find"
    QUESTION_TYPES = ("pinyin_to_hanzi",)

    def __init__(
        self,
        lesson: str,
        words: list[VocabularyEntry],
        font_manager: FontManager,
        screen_size: tuple[int, int],
        participant_id: str = "S001",
        data_logger: DataLogger | None = None,
    ) -> None:
        lesson_number = int(lesson.rsplit("L", 1)[-1])
        self.base_dir = os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))
        )
        lesson_words = [
            word
            for word in words
            if word.get("type", "vocabulary") == "vocabulary"
            and isinstance(word.get("hanzi"), str)
            and word["hanzi"].strip()
            and isinstance(word.get("pinyin"), str)
            and word["pinyin"].strip()
        ]
        unique_words: dict[str, VocabularyEntry] = {}
        for word in lesson_words:
            unique_words.setdefault(word["hanzi"].strip(), word)
        self.lesson_words = list(unique_words.values())
        self.audio_directory = os.path.join(
            self.base_dir,
            "sound",
            f"L{lesson_number}",
        )
        if not pygame.mixer.get_init():
            pygame.mixer.init()

        # 所有課別（包含 L1~L6）均自動載入該課全量生詞
        self.candidate_words = [
            str(word["hanzi"]).strip() for word in self.lesson_words
        ]

        self.missing_audio_words = [
            target
            for target in self.candidate_words
            if not os.path.exists(self._audio_path_for(target))
        ]
        if self.missing_audio_words:
            logging.getLogger(__name__).warning(
                "Skipping Listen & Find targets without audio: %s",
                ", ".join(self.missing_audio_words),
            )
        self._audio_words = [
            target
            for target in self.candidate_words
            if os.path.exists(self._audio_path_for(target))
        ]
        if not self._audio_words:
            raise ValueError(
                f"Listen & Find requires at least one vocabulary word with "
                f"an individual audio file in "
                f"{self.audio_directory}; found {len(self._audio_words)}"
            )

        self.current_q: ListenQuestion | None = None
        self._audio_channel: pygame.mixer.Channel | None = None
        self._words_by_hanzi = {
            str(word["hanzi"]).strip(): word for word in self.lesson_words
        }
        self.audio_button = Button(
            screen_size[0] // 2 - 200,
            164,
            400,
            78,
            "再聽一次",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
            subtitle="Listen Again",
        )
        self.audio_button_font = font_manager.get_font(21, bold=True)
        self.audio_subtitle_font = font_manager.get_font(15)
        self.feedback_pinyin = ""
        self.feedback_hanzi = ""
        self.last_answer_correct = False
        self.wrong_words: list[VocabularyEntry] = []
        self.review_buttons: list[Button] = []
        self._review_buttons_ready = False
        self.review_font = font_manager.get_font(18, bold=True)
        self.review_pinyin_font = font_manager.get_pinyin_font(18, bold=True)
        self.review_button_font = font_manager.get_font(15, bold=True)
        self.review_scroll_offset = 0
        self.save_all_button = Button(
            screen_size[0] - 292,
            174,
            212,
            32,
            "⭐ 全部收藏 Save All",
            (255, 255, 255),
            (232, 239, 248),
            (255, 255, 255),
            TEXT_COLOR,
        )

        super().__init__(
            lesson,
            self.lesson_words,
            font_manager,
            screen_size,
            participant_id,
            data_logger,
        )
    def restart(self) -> None:
        """Build ten lesson-local questions and reset the score."""
        self.stop_audio()
        self.questions = self._build_questions()
        self.question_index = 0
        self.score = 0
        self.answer_locked = False
        self.feedback_started_at = 0
        self.feedback_text = ""
        self.feedback_pinyin = ""
        self.feedback_hanzi = ""
        self.feedback_color = CORRECT_COLOR
        self.last_answer_correct = False
        self._research_logged = False
        self.wrong_words = []
        self.review_buttons = []
        self.review_scroll_offset = 0
        self._review_buttons_ready = False
        self.selected_option: int | None = None
        self._prepare_question()

    def _build_questions(self) -> list[ListenQuestion]:
        """Build each question from an audio-backed target and local choices."""
        # 使用 random.sample（不放回抽樣），確保單局 10 題內目標單字絕對不重複
        num_questions = min(self.QUESTION_COUNT, len(self._audio_words))
        target_words = random.sample(self._audio_words, num_questions)

        questions: list[ListenQuestion] = []
        for target in target_words:
            audio_path = self._audio_path_for(target)
            if not os.path.exists(audio_path):
                raise FileNotFoundError(
                    f"Audio file for target {target!r} was not found: "
                    f"{audio_path}"
                )
            distractors = [
                word for word in self.candidate_words if word != target
            ]
            options = [target, *random.sample(distractors, min(3, len(distractors)))]
            padding_words = [
                word
                for word in OPTION_PADDING_WORDS
                if word not in options
            ]
            options.extend(
                random.sample(padding_words, 4 - len(options))
            )
            random.shuffle(options)
            questions.append(
                {
                    "target": target,
                    "audio_path": audio_path,
                    "options": options,
                }
            )
        return questions

    def _audio_path_for(self, target: str) -> str:
        """Return the individual audio path for a vocabulary target."""
        return os.path.join(self.audio_directory, f"{target}.mp3")

    def _prepare_question(self) -> None:
        """Load the active question object and play its target audio."""
        if self.question_index >= len(self.questions):
            self.current_q = None
            self.current_word = None
            self.current_prompt = ""
            self.prompt_kind = ""
            self.options = []
            self.option_texts = []
            self.option_buttons = []
            self.correct_option = None
            self.stop_audio()
            if hasattr(self, "wrong_words"):
                self._build_review_buttons()
                self._log_research_results()
            return

        self.current_q = self.questions[self.question_index]
        self.stop_audio()
        self.feedback_pinyin = ""
        self.current_word = self._words_by_hanzi.get(
            self.current_q["target"],
            {"hanzi": self.current_q["target"], "pinyin": ""},
        )
        self.options = self.current_q["options"]
        self.option_texts = list(self.current_q["options"])
        self.correct_option = self.option_texts.index(self.current_q["target"])
        self.option_buttons = [
            self._make_option_button(rect, text)
            for rect, text in zip(self.option_rects, self.option_texts)
        ]
        self.question_type = "pinyin_to_hanzi"
        self.prompt_kind = "聽一聽，選出正確的漢字"
        self.current_prompt = ""
        self.play_current_audio()

    def play_current_audio(self) -> None:
        """Play the current target's dedicated audio file."""
        if self.current_q is None:
            return

        target = self.current_q["target"]
        sound_file = self._audio_path_for(target)
        if not os.path.exists(sound_file):
            raise FileNotFoundError(
                f"Audio file for target {target!r} was not found: "
                f"{sound_file}"
            )
        self.stop_audio()
        self._audio_channel = pygame.mixer.Sound(sound_file).play()
        if self._audio_channel is None:
            raise RuntimeError(
                f"Could not play audio for target {target!r}: "
                f"{sound_file}"
            )

    def stop_audio(self) -> None:
        """Stop the currently playing individual word recording."""
        if self._audio_channel is not None:
            self._audio_channel.stop()
            self._audio_channel = None

    def _submit_answer(self, option_index: int, now_ms: int) -> None:
        """Score by comparing the chosen Chinese text with the target word."""
        if self.answer_locked or self.current_q is None:
            return

        self.answer_locked = True
        self.selected_option = option_index
        self.feedback_pinyin = str(
            self.current_word.get("pinyin", "")
        ).strip()
        self.feedback_hanzi = str(
            self.current_word.get("hanzi", "")
        ).strip()
        selected_text = self.option_texts[option_index]
        self.last_answer_correct = selected_text == self.current_q["target"]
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
            correct_button.text_color = CORRECT_OPTION_BORDER
        self.feedback_started_at = now_ms

    def _record_wrong_word(self) -> None:
        """Save the target entry and its audio metadata once per game."""
        if self.current_word is None or self.current_q is None:
            return

        hanzi = str(self.current_q["target"]).strip()
        if any(
            str(word.get("hanzi", word.get("word", ""))).strip() == hanzi
            and str(word.get("lesson", self.lesson)) == self.lesson
            for word in self.wrong_words
        ):
            return

        entry = dict(self.current_word)
        audio_path = self.current_q["audio_path"]
        entry.update(
            {
                "word": hanzi,
                "hanzi": hanzi,
                "pinyin": str(entry.get("pinyin", "")).strip(),
                "lesson": self.lesson,
                "audio": audio_path,
                "audio_path": audio_path,
            }
        )
        self.wrong_words.append(entry)
        self._review_buttons_ready = False

    def handle_event(self, event: pygame.event.Event) -> str | None:
        """Replay audio on demand and delegate answer/home clicks."""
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

        if (
            self.is_complete
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
        ):
            if self.save_all_button.is_clicked(event):
                self._save_all_review_words()
                return None
            for index, button in enumerate(self.review_buttons):
                if button.is_clicked(event):
                    self._toggle_review_word(
                        self.review_scroll_offset + index
                    )
                    return None

        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.audio_button.is_clicked(event)
            and not self.is_complete
        ):
            self.play_current_audio()
            return None

        result = super().handle_event(event)
        if result == "home":
            self.stop_audio()
        return result

    def update(self, now_ms: int | None = None) -> None:
        """Keep wrong-answer feedback visible for 1.5 seconds."""
        if self.answer_locked and not self.last_answer_correct:
            current_time = pygame.time.get_ticks() if now_ms is None else now_ms
            if current_time - self.feedback_started_at < 1_500:
                return
        super().update(now_ms)
        if self.is_complete and not self._review_buttons_ready:
            self._build_review_buttons()

    def _build_review_buttons(self) -> None:
        """Create one collection toggle for each recorded wrong answer."""
        button_width = min(220, self.screen_width - REVIEW_CARD_MARGIN * 2 - 24)
        button_height = 32
        button_x = self.screen_width - REVIEW_CARD_MARGIN - 12 - button_width
        self.review_buttons = []
        visible_words = self.wrong_words[
            self.review_scroll_offset:
            self.review_scroll_offset + REVIEW_VISIBLE_LIMIT
        ]
        for index, word in enumerate(visible_words):
            self.review_buttons.append(
                Button(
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
            )
        self._review_buttons_ready = True

    def _ensure_review_buttons(self) -> None:
        """Keep the game-over action list aligned with all wrong-word entries."""
        if (
            not self._review_buttons_ready
            or len(self.review_buttons)
            != min(len(self.wrong_words), REVIEW_VISIBLE_LIMIT)
        ):
            self._build_review_buttons()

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

    def _review_key(self, word: VocabularyEntry) -> tuple[str, str, str]:
        return (
            self.lesson,
            str(word.get("hanzi", "")).strip(),
            str(word.get("pinyin", "")).strip(),
        )

    def _is_reviewed(self, word: VocabularyEntry) -> bool:
        key = self._review_key(word)
        return any(self._review_key(item) == key for item in review_words)

    def _toggle_review_word(self, index: int) -> None:
        word = self.wrong_words[index]
        key = self._review_key(word)
        existing_index = next(
            (
                item_index
                for item_index, item in enumerate(review_words)
                if self._review_key(item) == key
            ),
            None,
        )
        if existing_index is None:
            review_words.append({**word, "lesson": self.lesson})
        else:
            review_words.pop(existing_index)
        self._build_review_buttons()
        self._update_save_all_button()

    def _draw_completion(self, surface: pygame.Surface) -> None:
        """Show the final score and let learners save missed words for review."""
        self._ensure_review_buttons()
        assessment_text, assessment_color = self._get_assessment()
        heading = self.title_font.render(
            assessment_text, ANTIALIAS, assessment_color
        )
        score = self.prompt_font.render(
            f"總分 Score: {self.score}", ANTIALIAS, TEXT_COLOR
        )
        surface.blit(
            heading,
            heading.get_rect(center=(self.screen_width // 2, 72)),
        )
        surface.blit(
            score,
            score.get_rect(center=(self.screen_width // 2, 118)),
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
                "本次沒有答錯的生詞！", ANTIALIAS, CORRECT_OPTION_BORDER
            )
            surface.blit(
                empty_message,
                empty_message.get_rect(center=(self.screen_width // 2, 230)),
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
                row_center_y = button.rect.centery
                row_rect = pygame.Rect(
                    REVIEW_CARD_MARGIN,
                    button.rect.y
                    - (REVIEW_CARD_HEIGHT - button.rect.height) // 2,
                    self.screen_width - REVIEW_CARD_MARGIN * 2,
                    REVIEW_CARD_HEIGHT,
                )
                pygame.draw.rect(
                    surface,
                    FEEDBACK_PANEL_COLOR,
                    row_rect,
                    border_radius=9,
                )
                pygame.draw.rect(
                    surface,
                    (218, 226, 236),
                    row_rect,
                    width=1,
                    border_radius=9,
                )
                label = self.review_font.render(
                    str(word.get("hanzi", "")),
                    ANTIALIAS,
                    TEXT_COLOR,
                )
                label_x = row_rect.left + 20
                surface.blit(
                    label,
                    label.get_rect(midleft=(label_x, row_center_y)),
                )
                pinyin = self.review_pinyin_font.render(
                    str(word.get("pinyin", "")),
                    ANTIALIAS,
                    TEXT_COLOR,
                )
                surface.blit(
                    pinyin,
                    pinyin.get_rect(
                        midleft=(
                            max(
                                row_rect.left + 190,
                                label_x + label.get_width() + 28,
                            ),
                            row_center_y,
                        )
                    ),
                )
                button.draw(surface, self.review_button_font)
                self._draw_star_icon(
                    surface,
                    button.rect.left + 17,
                    row_center_y,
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

    def _draw_feedback_outline(self, surface: pygame.Surface) -> None:
        """Highlight both the incorrect selection and the correct answer."""
        super()._draw_feedback_outline(surface)
        if (
            not self.last_answer_correct
            and self.correct_option is not None
            and self.selected_option is not None
            and pygame.time.get_ticks() - self.feedback_started_at
            < 1_500
        ):
            incorrect_rect = self.option_buttons[self.selected_option].rect
            pygame.draw.rect(
                surface,
                WRONG_COLOR,
                incorrect_rect.inflate(6, 6),
                width=3,
                border_radius=12,
            )
            correct_rect = self.option_buttons[self.correct_option].rect
            pygame.draw.rect(
                surface,
                CORRECT_OPTION_BORDER,
                correct_rect.inflate(6, 6),
                width=3,
                border_radius=12,
            )

    def _draw_star_icon(
        self,
        surface: pygame.Surface,
        center_x: int,
        center_y: int,
        is_reviewed: bool,
    ) -> None:
        """Draw a font-independent star inside each review-list button."""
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

    def draw(self, surface: pygame.Surface) -> None:
        """Render audio controls, Chinese choices, or the final score screen."""
        surface.fill(BACKGROUND_COLOR)
        self.back_button.draw(surface, self.back_font)
        title = self.title_font.render(
            self._title_text(),
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(
            title,
            title.get_rect(midtop=(self.screen_width // 2, 22)),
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
        instruction = self.subtitle_font.render(
            self.prompt_kind,
            ANTIALIAS,
            MUTED_COLOR,
        )
        surface.blit(
            instruction,
            instruction.get_rect(center=(self.screen_width // 2, 128)),
        )

        self.audio_button.draw(
            surface,
            self.audio_button_font,
            self.audio_subtitle_font,
        )
        self._draw_speaker_icon(surface)
        for button in self.option_buttons:
            button.draw(surface, self.option_font)

        if self.feedback_text:
            self._draw_feedback_outline(surface)
            if not self.last_answer_correct:
                self._draw_answer_reveal(surface)
            feedback = self.feedback_font.render(
                self.feedback_text,
                ANTIALIAS,
                self.feedback_color,
            )
            surface.blit(
                feedback,
                feedback.get_rect(
                    center=(self.screen_width // 2, self.screen_height - 66)
                ),
            )
            if self.feedback_pinyin and self.last_answer_correct:
                pinyin = self.pinyin_font.render(
                    self.feedback_pinyin,
                    ANTIALIAS,
                    TEXT_COLOR,
                )
                surface.blit(
                    pinyin,
                    pinyin.get_rect(
                        center=(self.screen_width // 2, self.screen_height - 30)
                    ),
                )

    def _draw_answer_reveal(self, surface: pygame.Surface) -> None:
        """Replace the replay control with the correct character and pinyin."""
        panel = pygame.Rect(
            self.screen_width // 2 - 230,
            158,
            460,
            86,
        )
        pygame.draw.rect(surface, FEEDBACK_PANEL_COLOR, panel, border_radius=12)
        pygame.draw.rect(
            surface, CORRECT_OPTION_BORDER, panel, width=2, border_radius=12
        )
        hanzi = self.prompt_font.render(
            self.feedback_hanzi, ANTIALIAS, TEXT_COLOR
        )
        pinyin = self.pinyin_font.render(
            self.feedback_pinyin, ANTIALIAS, CORRECT_OPTION_BORDER
        )
        surface.blit(
            hanzi,
            hanzi.get_rect(center=(self.screen_width // 2, panel.top + 28)),
        )
        surface.blit(
            pinyin,
            pinyin.get_rect(center=(self.screen_width // 2, panel.top + 63)),
        )

    def _draw_speaker_icon(self, surface: pygame.Surface) -> None:
        """Draw a simple speaker and sound waves without emoji-font dependence."""
        center_x = self.audio_button.rect.left + 62
        center_y = self.audio_button.rect.centery
        pygame.draw.polygon(
            surface,
            SPEAKER_COLOR,
            (
                (center_x - 12, center_y - 6),
                (center_x - 5, center_y - 6),
                (center_x + 3, center_y - 13),
                (center_x + 3, center_y + 13),
                (center_x - 5, center_y + 6),
                (center_x - 12, center_y + 6),
            ),
        )
        pygame.draw.arc(
            surface,
            SPEAKER_COLOR,
            pygame.Rect(center_x, center_y - 11, 18, 22),
            -0.9,
            0.9,
            2,
        )
        pygame.draw.arc(
            surface,
            SPEAKER_COLOR,
            pygame.Rect(center_x + 3, center_y - 16, 27, 32),
            -0.9,
            0.9,
            2,
        )

    def _get_assessment(self) -> tuple[str, tuple[int, int, int]]:
        """Use the listening game's score thresholds."""
        if self.score >= 85:
            return "太棒了！ Great Job!", CORRECT_COLOR
        if self.score >= 60:
            return "做得好！ Good Job!", ASSESSMENT_BLUE
        return "再加油！ Keep Going!", ASSESSMENT_ORANGE

    def _title_text(self) -> str:
        """Return the bilingual title for the selected lesson."""
        lesson_number = self.lesson.rsplit("L", 1)[-1]
        return (
            f"第 {lesson_number} 課｜聽音選字 "
            f"(Lesson {lesson_number} | Listen & Find)"
        )