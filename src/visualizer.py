"""Picture Cards lesson viewer and card-navigation UI."""

import math
import re
import unicodedata
from pathlib import Path
from typing import Any, Sequence

import pygame

from src.config import BLACK, BLUE, SCREEN_HEIGHT, SCREEN_WIDTH
from src.data_loader import DataLoader, VocabularyEntry
from src.ui_components import ANTIALIAS, Button, FontManager


# False 暫停載入外部素材，改用中文與拼音字卡；設為 True 可讀取 GIF/PNG。
ENABLE_IMAGES = False

BACKGROUND_COLOR = (245, 248, 252)
CARD_COLOR = (255, 255, 255)
CARD_BORDER_COLOR = (218, 226, 236)
PLACEHOLDER_COLOR = (237, 242, 248)
WORD_CARD_COLOR = (232, 241, 250)
WORD_CARD_ACCENT = (177, 207, 231)
MUTED_COLOR = (105, 117, 132)
BUTTON_COLOR = (65, 105, 160)
BUTTON_HOVER_COLOR = (90, 140, 195)
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
GIF_EXTENSION = ".gif"
ANIMATION_FRAME_INTERVAL_MS = 150
PROCEDURAL_ANIMATION_DURATION_MS = 1200
DYNAMIC_ACTION_WORDS = {
    "走",
    "往前",
    "右轉",
    "左轉",
    "轉彎",
    "轉",
    "經過",
    "過",
    "下",
    "提",
    "下載",
    "搭",
    "轉機",
    "換",
}
ANIMATION_INK = (82, 137, 184)
ANIMATION_HIGHLIGHT = (147, 201, 219)
ANIMATION_SKIN = (255, 213, 174)
ANIMATION_SHIRT = (104, 165, 205)
ANIMATION_GROUND = (202, 216, 229)


def draw_procedural_animation(
    screen: pygame.Surface,
    rect: pygame.Rect,
    vocab_text: str,
    now_ms: int | None = None,
    animation_kind: str = "auto",
) -> None:
    """Draw a lightweight looping motion illustration inside the image area."""
    if rect.width <= 0 or rect.height <= 0:
        return

    # 只在展示區內繪圖，避免動畫線條覆蓋卡片其他內容。
    previous_clip = screen.get_clip()
    screen.set_clip(rect)
    pygame.draw.rect(screen, PLACEHOLDER_COLOR, rect, border_radius=12)
    pygame.draw.rect(screen, CARD_BORDER_COLOR, rect, width=1, border_radius=12)

    elapsed_ms = pygame.time.get_ticks() if now_ms is None else now_ms
    phase = (elapsed_ms % PROCEDURAL_ANIMATION_DURATION_MS) / (
        PROCEDURAL_ANIMATION_DURATION_MS
    )

    if animation_kind == "auto":
        animation_kind = "walk" if vocab_text == "走" else "arrow"

    if animation_kind == "walk":
        _draw_walking_animation(screen, rect, phase)
    elif animation_kind == "leave":
        _draw_leaving_animation(screen, rect, phase)
    elif animation_kind == "arrow":
        _draw_arrow_animation(screen, rect, elapsed_ms)
    else:
        # 以循環擴散的圓環，作為其他動作詞的通用動畫。
        max_radius = max(12, min(rect.width, rect.height) // 3)
        ring_step = max(1, max_radius // 3)
        for ring_index in range(3):
            ring_phase = (phase + ring_index / 3) % 1.0
            radius = max(4, round(8 + ring_phase * (max_radius - 8)))
            color = (
                ANIMATION_HIGHLIGHT
                if ring_index % 2 == 0
                else ANIMATION_INK
            )
            pygame.draw.circle(
                screen,
                color,
                rect.center,
                radius,
                width=max(1, ring_step // 3),
            )
        pygame.draw.circle(
            screen,
            ANIMATION_HIGHLIGHT,
            rect.center,
            max(5, min(rect.width, rect.height) // 18),
        )

    screen.set_clip(previous_clip)


def _draw_arrow_animation(
    screen: pygame.Surface,
    rect: pygame.Rect,
    elapsed_ms: int,
) -> None:
    """Draw softly glowing arrows that travel continuously to the right."""
    step = max(34, rect.width // 5)
    arrow_width = max(24, rect.width // 7)
    arrow_height = max(18, rect.height // 5)
    travel = (elapsed_ms % 900) / 900 * step
    for index in range(-1, rect.width // step + 2):
        center_x = rect.left + index * step + travel
        center_y = rect.centery
        points = (
            (round(center_x - arrow_width / 2), round(center_y - arrow_height / 2)),
            (round(center_x), round(center_y - arrow_height / 2)),
            (round(center_x + arrow_width / 2), round(center_y)),
            (round(center_x), round(center_y + arrow_height / 2)),
            (round(center_x - arrow_width / 2), round(center_y + arrow_height / 2)),
            (round(center_x - arrow_width / 6), round(center_y)),
        )
        pygame.draw.polygon(
            screen,
            ANIMATION_HIGHLIGHT,
            [(x + 2, y + 2) for x, y in points],
        )
        pygame.draw.polygon(
            screen,
            ANIMATION_INK if index % 2 == 0 else ANIMATION_HIGHLIGHT,
            points,
        )


def _draw_walking_animation(
    screen: pygame.Surface,
    rect: pygame.Rect,
    phase: float,
) -> None:
    """Draw a forward-moving stick figure with scrolling ground marks."""
    track_left = rect.left + rect.width // 6
    track_width = max(1, rect.width * 2 // 3)
    travel_phase = (phase * 1.25) % 1.0
    center_x = track_left + round(travel_phase * track_width)
    center_y = rect.centery + rect.height // 8
    swing = math.sin(phase * math.tau * 2)
    scale = min(rect.width / 440, rect.height / 210)
    _draw_stick_figure(
        screen,
        center_x,
        center_y,
        scale,
        swing,
        facing_back=False,
        waving=False,
    )

    ground_y = rect.bottom - max(22, rect.height // 7)
    pygame.draw.line(
        screen,
        ANIMATION_GROUND,
        (rect.left + rect.width // 12, ground_y),
        (rect.right - rect.width // 12, ground_y),
        max(2, round(2 * scale)),
    )
    dash_spacing = max(38, rect.width // 7)
    dash_width = max(12, rect.width // 24)
    scroll = round((phase * dash_spacing * 3) % dash_spacing)
    for dash_index in range(-1, rect.width // dash_spacing + 2):
        dash_x = rect.left + dash_index * dash_spacing - scroll
        pygame.draw.line(
            screen,
            ANIMATION_HIGHLIGHT,
            (dash_x, ground_y + 8),
            (dash_x + dash_width, ground_y + 8),
            max(2, round(3 * scale)),
        )


def _draw_leaving_animation(
    screen: pygame.Surface,
    rect: pygame.Rect,
    phase: float,
) -> None:
    """Draw a back-facing figure shrinking into the distance and waving goodbye."""
    distance = (phase * 1.4) % 1.0
    scale = min(rect.width / 460, rect.height / 220) * (1.0 - 0.62 * distance)
    center_x = rect.left + round(rect.width * (0.40 + 0.22 * distance))
    center_y = rect.centery + round(rect.height * (0.17 - 0.14 * distance))
    wave_phase = math.sin(phase * math.tau * 3)
    _draw_stick_figure(
        screen,
        center_x,
        center_y,
        scale,
        wave_phase,
        facing_back=True,
        waving=True,
    )

    wave_x = center_x + round(38 * scale)
    wave_y = center_y - round(38 * scale)
    wave_strength = 0.5 + 0.5 * wave_phase
    wave_color = tuple(
        round(
            PLACEHOLDER_COLOR[channel]
            + (ANIMATION_HIGHLIGHT[channel] - PLACEHOLDER_COLOR[channel])
            * wave_strength
        )
        for channel in range(3)
    )
    for arc_radius in (9, 16, 23):
        pygame.draw.arc(
            screen,
            wave_color,
            (
                wave_x - arc_radius,
                wave_y - arc_radius,
                arc_radius * 2,
                arc_radius * 2,
            ),
            math.radians(275),
            math.radians(350),
            max(2, round(3 * scale)),
        )

    bye_font = pygame.font.Font(None, max(20, round(28 * scale)))
    bye_surface = bye_font.render("Bye!", True, ANIMATION_INK)
    bye_surface.set_alpha(round(150 + 105 * wave_strength))
    bye_rect = bye_surface.get_rect(
        center=(rect.left + round(rect.width * 0.76), rect.centery - rect.height // 5)
    )
    screen.blit(bye_surface, bye_rect)


def _draw_stick_figure(
    screen: pygame.Surface,
    center_x: int,
    center_y: int,
    scale: float,
    swing: float,
    *,
    facing_back: bool,
    waving: bool,
) -> None:
    """Draw a compact stick person with a walking or waving pose."""
    if scale <= 0:
        return
    head_radius = max(3, round(15 * scale))
    body_length = max(8, round(38 * scale))
    stride = max(5, round(24 * scale))
    stroke = max(2, round(5 * scale))
    head_center = (center_x, center_y - body_length - head_radius)
    body_top = (center_x, center_y - body_length)
    hip = (center_x, center_y)
    leg_swing = round(swing * stride)
    arm_swing = round(-swing * stride)

    pygame.draw.circle(screen, ANIMATION_SKIN, head_center, head_radius)
    pygame.draw.circle(
        screen,
        ANIMATION_INK,
        head_center,
        head_radius,
        width=max(1, round(2 * scale)),
    )
    pygame.draw.line(screen, ANIMATION_SHIRT, body_top, hip, stroke)
    pygame.draw.line(
        screen,
        ANIMATION_INK,
        hip,
        (center_x - stride - leg_swing, center_y + body_length),
        stroke,
    )
    pygame.draw.line(
        screen,
        ANIMATION_INK,
        hip,
        (center_x + stride + leg_swing, center_y + body_length),
        stroke,
    )

    near_shoulder = (center_x, center_y - body_length + round(5 * scale))
    if waving:
        elbow = (center_x + round(18 * scale), center_y - body_length - round(5 * scale))
        hand = (
            elbow[0] + round(10 * scale * (1 + 0.2 * swing)),
            elbow[1] - round(15 * scale),
        )
        pygame.draw.line(screen, ANIMATION_INK, near_shoulder, elbow, stroke)
        pygame.draw.line(screen, ANIMATION_INK, elbow, hand, stroke)
        pygame.draw.line(
            screen,
            ANIMATION_INK,
            hand,
            (hand[0] + round(5 * scale), hand[1] - round(8 * scale)),
            max(1, stroke - 1),
        )
    else:
        for direction in (-1, 1):
            hand = (
                center_x + direction * (stride + arm_swing),
                center_y - body_length + round(18 * scale),
            )
            pygame.draw.line(screen, ANIMATION_INK, near_shoulder, hand, stroke)

    if facing_back:
        pygame.draw.arc(
            screen,
            ANIMATION_SHIRT,
            (
                center_x - head_radius,
                center_y - body_length - head_radius,
                head_radius * 2,
                head_radius * 2,
            ),
            math.pi,
            math.tau,
            max(1, round(2 * scale)),
        )


class Visualizer:
    """Display all lesson vocabulary and chunks as navigable picture cards."""

    def __init__(
        self,
        lesson: str,
        font_manager: FontManager,
        data_path: str | Path | None = None,
        screen_size: tuple[int, int] = (SCREEN_WIDTH, SCREEN_HEIGHT),
        image_path: str | Path | None = None,
        animation_frame_paths: Sequence[str | Path] = (),
    ) -> None:
        """Load the selected lesson and prepare its card UI."""
        loader = DataLoader(data_path) if data_path is not None else DataLoader()
        self.lesson = lesson
        self.words: list[VocabularyEntry] = loader.get_lesson_words(lesson)
        self.current_index = 0
        self.screen_width, self.screen_height = screen_size

        self.hanzi_font = font_manager.get_font(56)
        self.word_card_hanzi_font = font_manager.get_font(72)
        self.pinyin_font = font_manager.get_latin_font(30)
        self.button_font = font_manager.get_font(18)
        self.back_button_font = font_manager.get_font(16)
        self.lesson_header_font = font_manager.get_font(19, bold=True)
        self.progress_font = font_manager.get_font(17)
        self.placeholder_font = font_manager.get_font(19)
        self.label_font = font_manager.get_font(18)

        self.back_button = Button(
            20,
            20,
            140,
            36,
            "← 回主頁 Home",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
        )
        self.previous_button = Button(
            self.screen_width // 2 - 190,
            self.screen_height - 78,
            160,
            46,
            "< 上一個 Prev",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
        )
        self.next_button = Button(
            self.screen_width // 2 + 30,
            self.screen_height - 78,
            160,
            46,
            "下一個 Next >",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
        )

        card_width = min(620, self.screen_width - 80)
        card_height = min(360, self.screen_height - 190)
        self.card_rect = pygame.Rect(
            (self.screen_width - card_width) // 2,
            (self.screen_height - card_height) // 2 - 6,
            card_width,
            card_height,
        )
        self.placeholder_rect = pygame.Rect(
            self.card_rect.x + 28,
            self.card_rect.y + 25,
            self.card_rect.width - 56,
            max(90, round(self.card_rect.height * 0.4)),
        )
        # 保留呼叫端提供的素材作為覆寫，同時依目前詞條動態載入資源。
        self._image_override = image_path
        self._animation_frame_overrides = tuple(animation_frame_paths)
        self._image_cache: dict[int, pygame.Surface | None] = {}
        self._animation_cache: dict[int, list[pygame.Surface]] = {}
        self.image: pygame.Surface | None = None
        self.animation_frames: list[pygame.Surface] = []
        self.animation_frame_index = 0
        self._last_animation_update = pygame.time.get_ticks()
        self._animation_time_ms = self._last_animation_update
        self._load_current_media()

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Handle card navigation; return True when Home was clicked."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_LEFT:
                self.show_previous()
            elif event.key == pygame.K_RIGHT:
                self.show_next()
            return False

        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return False

        if self.back_button.is_clicked(event):
            return True
        if self.previous_button.is_clicked(event):
            self.show_previous()
        elif self.next_button.is_clicked(event):
            self.show_next()
        return False

    def show_previous(self) -> None:
        """Move to the previous card, wrapping around at the beginning."""
        if self.words:
            self.current_index = (self.current_index - 1) % len(self.words)
            self._load_current_media()

    def show_next(self) -> None:
        """Move to the next card, wrapping around at the end."""
        if self.words:
            self.current_index = (self.current_index + 1) % len(self.words)
            self._load_current_media()

    def update(self, now_ms: int | None = None) -> None:
        """Advance animation frames using elapsed game ticks."""
        current_time = pygame.time.get_ticks() if now_ms is None else now_ms
        self._animation_time_ms = current_time
        if len(self.animation_frames) < 2:
            return

        elapsed = current_time - self._last_animation_update
        if elapsed >= ANIMATION_FRAME_INTERVAL_MS:
            steps = elapsed // ANIMATION_FRAME_INTERVAL_MS
            self.animation_frame_index = (
                self.animation_frame_index + steps
            ) % len(self.animation_frames)
            self._last_animation_update += steps * ANIMATION_FRAME_INTERVAL_MS

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the current vocabulary card and its navigation controls."""
        surface.fill(BACKGROUND_COLOR)
        self.back_button.draw(surface, self.back_button_font)

        lesson_number = self._get_lesson_number()
        if lesson_number is not None:
            lesson_text = self.lesson_header_font.render(
                f"第 {lesson_number} 課｜Lesson {lesson_number}",
                ANTIALIAS,
                (30, 58, 138),
            )
            surface.blit(
                lesson_text,
                lesson_text.get_rect(midtop=(self.screen_width // 2, 20)),
            )

        pygame.draw.rect(
            surface,
            CARD_COLOR,
            self.card_rect,
            border_radius=18,
        )
        pygame.draw.rect(
            surface,
            CARD_BORDER_COLOR,
            self.card_rect,
            width=2,
            border_radius=18,
        )

        word = self.words[self.current_index] if self.words else {}
        if not ENABLE_IMAGES:
            if self.words:
                self._draw_word_card(surface, word)
            else:
                empty_text = self.label_font.render(
                    "本課目前沒有詞彙資料", ANTIALIAS, MUTED_COLOR
                )
                surface.blit(
                    empty_text,
                    empty_text.get_rect(center=self.card_rect.center),
                )
        else:
            display_image = self._get_current_image()
            current_word = str(word.get("hanzi", ""))
            animation_kind = self._get_procedural_animation_kind(word)
            has_animation_frames = bool(self.animation_frames)
            use_procedural_animation = (
                not has_animation_frames
                and display_image is None
                and animation_kind is not None
            )
            if use_procedural_animation:
                draw_procedural_animation(
                    surface,
                    self.placeholder_rect,
                    current_word,
                    self._animation_time_ms,
                    animation_kind,
                )
            elif display_image is not None:
                surface.blit(
                    display_image,
                    display_image.get_rect(center=self.placeholder_rect.center),
                )
            else:
                self._draw_placeholder(surface)

            if self.words:
                self._draw_current_word(surface)
            else:
                empty_text = self.label_font.render(
                    "本課目前沒有詞彙資料", ANTIALIAS, MUTED_COLOR
                )
                surface.blit(
                    empty_text,
                    empty_text.get_rect(
                        center=(
                            self.card_rect.centerx,
                            self.placeholder_rect.bottom + 65,
                        )
                    ),
                )

        self.previous_button.draw(surface, self.button_font)
        self.next_button.draw(surface, self.button_font)
        progress_text = self.progress_font.render(
            f"卡片 {self.current_index + 1 if self.words else 0} / {len(self.words)}",
            ANTIALIAS,
            BLACK,
        )
        surface.blit(
            progress_text,
            progress_text.get_rect(
                center=(self.screen_width // 2, self.screen_height - 20)
            ),
        )

    def _get_procedural_animation_kind(
        self,
        word: VocabularyEntry,
    ) -> str | None:
        """Select a procedural illustration according to word sense and lesson."""
        hanzi = str(word.get("hanzi", ""))
        if hanzi == "走":
            filename = str(word.get("filename", "")).lower()
            if "zou_leave" in filename:
                return "leave"
            if "zou_walk" in filename:
                return "walk"
            lesson_number = self._get_lesson_number(word)
            if lesson_number == 1:
                return "walk"
            if lesson_number == 2:
                return "leave"
            return "walk"

        if hanzi in DYNAMIC_ACTION_WORDS:
            return "arrow"
        return None

    def _load_current_media(self) -> None:
        """Load and scale the current card's image and animation frames once."""
        self.animation_frame_index = 0
        self._last_animation_update = pygame.time.get_ticks()
        if not ENABLE_IMAGES:
            self.image = None
            self.animation_frames = []
            return

        if not self.words:
            self.image = None
            self.animation_frames = []
            return

        if self.current_index not in self._image_cache:
            word = self.words[self.current_index]
            image_source = self._image_override or word.get("image")
            frame_sources = self._get_frame_sources(word)
            lesson_image, lesson_frames = self._load_lesson_media(word)
            if lesson_image is not None or lesson_frames:
                self._image_cache[self.current_index] = lesson_image
                self._animation_cache[self.current_index] = lesson_frames
                self.image = lesson_image
                self.animation_frames = lesson_frames
                return

            if isinstance(image_source, (list, tuple)):
                self._image_cache[self.current_index] = self._load_first_image(
                    word,
                    None,
                )
                if self._image_cache[self.current_index] is None:
                    frame_sources = image_source
            else:
                self._image_cache[self.current_index] = self._load_first_image(
                    word,
                    image_source,
                )
                # 找不到靜態圖片/GIF 時，才讀取資料指定的動畫影格。
                if self._image_cache[self.current_index] is not None:
                    frame_sources = ()

            if self._animation_frame_overrides:
                frame_sources = self._animation_frame_overrides
            self._animation_cache[self.current_index] = self._load_images(
                frame_sources,
                word.get("id"),
            )

        self.image = self._image_cache[self.current_index]
        self.animation_frames = self._animation_cache[self.current_index]

    def _draw_word_card(
        self,
        surface: pygame.Surface,
        word: VocabularyEntry,
    ) -> None:
        """Draw a clean, image-free card with the selected Hanzi and pinyin."""
        word_rect = self.card_rect.inflate(-16, -16)
        pygame.draw.rect(
            surface,
            WORD_CARD_COLOR,
            word_rect,
            border_radius=14,
        )
        pygame.draw.line(
            surface,
            WORD_CARD_ACCENT,
            (word_rect.left + 44, word_rect.top + 34),
            (word_rect.right - 44, word_rect.top + 34),
            3,
        )
        pygame.draw.circle(
            surface,
            WORD_CARD_ACCENT,
            (word_rect.left + 30, word_rect.bottom - 30),
            5,
        )
        pygame.draw.circle(
            surface,
            WORD_CARD_ACCENT,
            (word_rect.right - 30, word_rect.bottom - 30),
            5,
        )

        hanzi = self.word_card_hanzi_font.render(
            str(word.get("hanzi", "—")),
            ANTIALIAS,
            BLACK,
        )
        pinyin = self.pinyin_font.render(
            str(word.get("pinyin", "—")),
            ANTIALIAS,
            BLUE,
        )
        surface.blit(
            hanzi,
            hanzi.get_rect(
                center=(self.card_rect.centerx, self.card_rect.centery - 24)
            ),
        )
        surface.blit(
            pinyin,
            pinyin.get_rect(
                center=(self.card_rect.centerx, self.card_rect.centery + 54)
            ),
        )

    def _load_lesson_media(
        self,
        word: VocabularyEntry,
    ) -> tuple[pygame.Surface | None, list[pygame.Surface]]:
        """Load assets/lesson_N/<filename>.gif before the PNG alternative."""
        for image_path in self._get_lesson_image_candidates(word):
            if not image_path.is_file():
                continue
            try:
                if image_path.suffix.lower() == GIF_EXTENSION:
                    frames = self._load_gif_frames(image_path)
                    if frames:
                        return None, frames
                else:
                    image = pygame.image.load(str(image_path)).convert_alpha()
                    return self._scale_to_placeholder(image), []
            except (
                ImportError,
                OSError,
                pygame.error,
                ValueError,
                EOFError,
                OverflowError,
            ) as error:
                print(
                    f"課次素材載入失敗 {ascii(str(image_path))}：{error}"
                )
        return None, []

    def _get_lesson_image_candidates(
        self,
        word: VocabularyEntry,
    ) -> list[Path]:
        """Build current-lesson paths, prioritizing GIF then PNG per filename."""
        project_root = Path(__file__).resolve().parent.parent
        lesson_number = self._get_lesson_number(word)
        if lesson_number is None:
            return []

        filename_values = (word.get("filename"), word.get("pinyin"))
        filenames: list[str] = []
        for value in filename_values:
            filename = self._normalize_asset_filename(value)
            if filename and filename not in filenames:
                filenames.append(filename)

        lesson_directory = project_root / "assets" / f"lesson_{lesson_number}"
        return [
            lesson_directory / f"{filename}{extension}"
            for filename in filenames
            for extension in (GIF_EXTENSION, ".png")
        ]

    def _get_lesson_number(
        self,
        word: VocabularyEntry | None = None,
    ) -> int | None:
        """Read the lesson number from an entry or selected lesson name."""
        if word is not None:
            entry_lesson = word.get("lesson")
            if isinstance(entry_lesson, int) and 1 <= entry_lesson <= 6:
                return entry_lesson
        match = re.search(r"(?:^|[-_])L([1-6])(?:$|[-_])", self.lesson, re.IGNORECASE)
        if match:
            return int(match.group(1))
        if self.lesson.isdigit() and 1 <= int(self.lesson) <= 6:
            return int(self.lesson)
        return None

    @staticmethod
    def _normalize_asset_filename(value: Any) -> str:
        """Make pinyin a tone-free, filesystem-safe asset basename."""
        if value is None:
            return ""
        filename = str(value).strip().replace("ü", "v").replace("Ü", "V")
        filename = "".join(
            character
            for character in unicodedata.normalize("NFD", filename)
            if unicodedata.category(character) != "Mn"
        )
        return "".join(
            character.lower()
            for character in filename
            if character.isascii() and (character.isalnum() or character == "_")
        )

    def _load_gif_frames(self, image_path: Path) -> list[pygame.Surface]:
        """Decode GIF frames with Pillow and smooth-scale them once at load time."""
        from PIL import Image, ImageSequence

        frames: list[pygame.Surface] = []
        try:
            with Image.open(image_path) as gif_image:
                frame_count = min(getattr(gif_image, "n_frames", 1), 60)
                for frame_index, frame in enumerate(ImageSequence.Iterator(gif_image)):
                    if frame_index >= frame_count:
                        break
                    rgba_frame = frame.convert("RGBA")
                    pygame_frame = pygame.image.frombuffer(
                        rgba_frame.tobytes(),
                        rgba_frame.size,
                        "RGBA",
                    ).copy()
                    frames.append(self._scale_to_placeholder(pygame_frame))
        except Image.DecompressionBombError as error:
            raise OSError(f"GIF 尺寸超出安全限制：{error}") from error
        return frames

    def _get_frame_sources(self, word: VocabularyEntry) -> Sequence[str | Path]:
        """Read supported animation-frame metadata from a vocabulary entry."""
        frame_sources = word.get("animation_frames", word.get("frames", ()))
        if isinstance(frame_sources, (str, Path)):
            return (frame_sources,)
        if isinstance(frame_sources, Sequence):
            return tuple(
                frame for frame in frame_sources
                if isinstance(frame, (str, Path))
            )
        return ()

    def _load_first_image(
        self,
        word: VocabularyEntry,
        image_source: Any,
    ) -> pygame.Surface | None:
        """Search by pinyin and ID first, then try an explicit image path."""
        for image_path in self._get_card_image_candidates(word, image_source):
            if not image_path.exists():
                continue
            try:
                image = self._load_image_file(image_path).convert_alpha()
                return self._scale_to_placeholder(image)
            except (
                OSError,
                pygame.error,
                ValueError,
                EOFError,
                OverflowError,
            ) as error:
                # 路徑可能含有終端機編碼無法輸出的拼音聲調符號。
                print(
                    f"圖片或 GIF 載入失敗 {ascii(str(image_path))}：{error}"
                )

        word_id = word.get("id")
        print(
            f"找不到詞條 {word_id!r} 的圖片或 GIF，"
            "將使用動態動畫或預設佔位圖。"
        )
        return None

    def _load_image_file(self, image_path: Path) -> pygame.Surface:
        """Load regular images with Pygame and GIFs with an optional Pillow fallback."""
        try:
            return pygame.image.load(str(image_path))
        except (OSError, pygame.error):
            if image_path.suffix.lower() != GIF_EXTENSION:
                raise

        try:
            from PIL import Image

            with Image.open(image_path) as gif_image:
                gif_image.seek(0)
                rgba_image = gif_image.convert("RGBA")
                return pygame.image.frombuffer(
                    rgba_image.tobytes(),
                    rgba_image.size,
                    "RGBA",
                ).copy()
        except ImportError as error:
            raise OSError(
                "此 Pygame 版本無法解碼 GIF，請安裝 Pillow"
            ) from error
        except (
            OSError,
            ValueError,
            EOFError,
            OverflowError,
            Image.DecompressionBombError,
        ) as error:
            raise OSError(f"GIF 解碼失敗：{error}") from error

    def _get_card_image_candidates(
        self,
        word: VocabularyEntry,
        image_source: Any,
    ) -> list[Path]:
        """Find conventional pinyin/ID assets before explicit metadata paths."""
        project_root = Path(__file__).resolve().parent.parent
        asset_keys = (word.get("pinyin"), word.get("id"))
        candidates: list[Path] = []

        # 拼音與 ID 命名的 PNG/GIF 優先，其他圖片格式作為相容備援。
        for asset_key in asset_keys:
            if asset_key is None or not str(asset_key).strip():
                continue
            filename = Path(str(asset_key)).name
            candidates.append(
                project_root / "assets" / "images" / f"{filename}.png"
            )
            candidates.append(
                project_root / "assets" / "gifs" / f"{filename}{GIF_EXTENSION}"
            )
            candidates.extend(
                project_root / "assets" / "images" / f"{filename}{extension}"
                for extension in IMAGE_EXTENSIONS
                if extension not in (".png", ".gif")
            )

        if isinstance(image_source, (str, Path)) and str(image_source).strip():
            candidates.extend(self._get_image_candidates(image_source))

        # 動畫影格可能直接以 image 陣列提供，保留原有資料格式支援。
        if isinstance(image_source, (list, tuple)):
            for frame_source in image_source:
                if isinstance(frame_source, (str, Path)):
                    candidates.extend(self._get_image_candidates(frame_source))

        unique_candidates: list[Path] = []
        seen_paths: set[Path] = set()
        for candidate in candidates:
            if candidate not in seen_paths:
                unique_candidates.append(candidate)
                seen_paths.add(candidate)
        return unique_candidates

    def _load_images(
        self,
        frame_sources: Sequence[str | Path],
        word_id: Any,
    ) -> list[pygame.Surface]:
        """Load and scale all frames during card activation, not during draw."""
        frames: list[pygame.Surface] = []
        for frame_source in frame_sources:
            frame = self._try_load_image(frame_source)
            if frame is not None:
                frames.append(frame)
        if frame_sources and not frames:
            print(
                f"詞條 {word_id!r} 的動畫影格無法載入，"
                "將顯示預設圖片或佔位圖。"
            )
        return frames

    def _try_load_image(self, image_source: str | Path) -> pygame.Surface | None:
        """Load an image safely and keep its original aspect ratio."""
        for image_path in self._get_image_candidates(image_source):
            if not image_path.exists():
                continue
            try:
                image = pygame.image.load(str(image_path)).convert_alpha()
                return self._scale_to_placeholder(image)
            except (OSError, pygame.error) as error:
                print(f"圖片載入失敗 {image_path}：{error}")
        return None

    def _get_image_candidates(self, image_source: str | Path) -> list[Path]:
        """Resolve explicit paths and ID-based names under assets/images."""
        source_path = Path(image_source)
        project_root = Path(__file__).resolve().parent.parent
        image_directory = project_root / "assets" / "images"
        if source_path.is_absolute():
            base_paths = [source_path]
        elif source_path.parts[:2] == ("assets", "images"):
            base_paths = [project_root / source_path]
        else:
            base_paths = [
                image_directory / source_path,
                project_root / "assets" / "gifs" / source_path,
                project_root / source_path,
            ]

        candidates: list[Path] = []
        seen_paths: set[Path] = set()
        for base_path in base_paths:
            if base_path.suffix:
                possible_paths = (base_path,)
            else:
                possible_paths = (
                    base_path.with_suffix(extension)
                    for extension in IMAGE_EXTENSIONS
                )
            for candidate in possible_paths:
                if candidate not in seen_paths:
                    candidates.append(candidate)
                    seen_paths.add(candidate)
        return candidates

    def _scale_to_placeholder(self, image: pygame.Surface) -> pygame.Surface:
        """Smooth-scale an image to fit the placeholder without distortion."""
        target_width, target_height = self.placeholder_rect.size
        image_width, image_height = image.get_size()
        scale = min(target_width / image_width, target_height / image_height)
        scaled_size = (
            max(1, round(image_width * scale)),
            max(1, round(image_height * scale)),
        )
        # 計算時使用同一縮放比例，讓圖片維持原始長寬比。
        return pygame.transform.smoothscale(image, scaled_size)

    def _get_current_image(self) -> pygame.Surface | None:
        """Return the active animation frame, or the card's still image."""
        if self.animation_frames:
            return self.animation_frames[self.animation_frame_index]
        return self.image

    def _draw_placeholder(self, surface: pygame.Surface) -> None:
        """Draw a friendly fallback when an image is missing or invalid."""
        pygame.draw.rect(
            surface,
            PLACEHOLDER_COLOR,
            self.placeholder_rect,
            border_radius=12,
        )
        pygame.draw.rect(
            surface,
            CARD_BORDER_COLOR,
            self.placeholder_rect,
            width=1,
            border_radius=12,
        )
        icon_size = min(58, self.placeholder_rect.height // 3)
        icon_rect = pygame.Rect(0, 0, icon_size, icon_size)
        icon_rect.center = (
            self.placeholder_rect.centerx,
            self.placeholder_rect.centery - 10,
        )
        pygame.draw.rect(
            surface,
            (226, 239, 250),
            icon_rect,
            border_radius=10,
        )
        pygame.draw.circle(
            surface,
            (255, 205, 112),
            (icon_rect.right - icon_size // 4, icon_rect.top + icon_size // 4),
            max(4, icon_size // 9),
        )
        pygame.draw.polygon(
            surface,
            (137, 190, 177),
            (
                (icon_rect.left + 5, icon_rect.bottom - 7),
                (icon_rect.left + icon_size // 2, icon_rect.top + icon_size // 2),
                (icon_rect.right - 5, icon_rect.bottom - 7),
            ),
        )
        pygame.draw.polygon(
            surface,
            (104, 165, 205),
            (
                (icon_rect.left + 2, icon_rect.bottom - 7),
                (icon_rect.left + icon_size // 3, icon_rect.centery),
                (icon_rect.centerx, icon_rect.bottom - 7),
            ),
        )
        placeholder_text = self.placeholder_font.render(
            "圖片準備中", ANTIALIAS, MUTED_COLOR
        )
        surface.blit(
            placeholder_text,
            placeholder_text.get_rect(
                center=(
                    self.placeholder_rect.centerx,
                    icon_rect.bottom + 20,
                )
            ),
        )

    def _draw_current_word(self, surface: pygame.Surface) -> None:
        """Render only the Hanzi and pinyin for the selected entry."""
        word: VocabularyEntry = self.words[self.current_index]
        hanzi: Any = word.get("hanzi", "—")
        pinyin: Any = word.get("pinyin", "—")

        hanzi_text = self.hanzi_font.render(str(hanzi), ANTIALIAS, BLACK)
        pinyin_text = self.pinyin_font.render(str(pinyin), ANTIALIAS, BLUE)

        # 將漢字和拼音作為一組置中，兩者間只留少量行距。
        text_gap = 4
        text_group_height = (
            hanzi_text.get_height() + text_gap + pinyin_text.get_height()
        )
        text_area_height = self.card_rect.bottom - self.placeholder_rect.bottom
        text_top = self.placeholder_rect.bottom + (
            text_area_height - text_group_height
        ) // 2

        surface.blit(
            hanzi_text,
            hanzi_text.get_rect(
                center=(
                    self.card_rect.centerx,
                    text_top + hanzi_text.get_height() // 2,
                )
            ),
        )
        pinyin_top = text_top + hanzi_text.get_height() + text_gap
        surface.blit(
            pinyin_text,
            pinyin_text.get_rect(
                center=(
                    self.card_rect.centerx,
                    pinyin_top + pinyin_text.get_height() // 2,
                )
            ),
        )
