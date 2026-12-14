"""Research results dashboard for reviewing the experiment CSV."""

import os

import pygame

from src.data_logger import DataLogger
from src.ui_components import ANTIALIAS, Button, FontManager

BACKGROUND_COLOR = (245, 248, 252)
TEXT_COLOR = (30, 58, 90)
MUTED_COLOR = (105, 119, 137)
CARD_COLOR = (255, 255, 255)
CARD_BORDER_COLOR = (218, 226, 236)
BUTTON_COLOR = (65, 105, 160)
BUTTON_HOVER_COLOR = (90, 140, 195)
CLEAR_BUTTON_COLOR = (190, 82, 88)
CLEAR_BUTTON_HOVER_COLOR = (215, 105, 110)
ERROR_COLOR = (170, 55, 60)


class AdminPage:
    """Show logged sessions and provide CSV/folder access."""

    def __init__(
        self,
        logger: DataLogger,
        font_manager: FontManager,
        screen_size: tuple[int, int],
    ) -> None:
        self.logger = logger
        self.screen_width, self.screen_height = screen_size
        self.title_font = font_manager.get_font(24, bold=True)
        self.header_font = font_manager.get_font(15, bold=True)
        self.row_font = font_manager.get_font(14)
        self.message_font = font_manager.get_font(18, bold=True)
        self.button_font = font_manager.get_font(16, bold=True)
        self.scroll_offset = 0
        self.records = self.logger.read_records()
        self._last_refresh_ms = pygame.time.get_ticks()
        self._refresh_interval_ms = 1_000
        self.row_height = 44
        self.first_row_y = 158
        self.visible_rows = max(
            1,
            (self.screen_height - self.first_row_y - 94) // self.row_height,
        )
        self.back_button = Button(
            28,
            self.screen_height - 62,
            210,
            44,
            "← 回主頁 Home",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
        )
        self.open_button = Button(
            self.screen_width - 300,
            self.screen_height - 62,
            272,
            44,
            "開啟資料夾 / CSV",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
        )
        self.clear_button = Button(
            self.screen_width // 2 - 160,
            self.screen_height - 62,
            320,
            44,
            "🗑️ 清空所有數據 Clear Data",
            CLEAR_BUTTON_COLOR,
            CLEAR_BUTTON_HOVER_COLOR,
        )
        self.confirm_clear_button = Button(
            self.screen_width // 2 - 190,
            self.screen_height // 2 + 28,
            180,
            44,
            "確認清空",
            CLEAR_BUTTON_COLOR,
            CLEAR_BUTTON_HOVER_COLOR,
        )
        self.cancel_clear_button = Button(
            self.screen_width // 2 + 10,
            self.screen_height // 2 + 28,
            180,
            44,
            "取消",
            BUTTON_COLOR,
            BUTTON_HOVER_COLOR,
        )
        self.clear_confirmation_open = False
        self.clear_status = ""
        self.clear_status_color = ERROR_COLOR

    def update(self) -> None:
        """Reload records so newly written results appear immediately."""
        now = pygame.time.get_ticks()
        if now - self._last_refresh_ms < self._refresh_interval_ms:
            return
        self.logger.flush_pending()
        self.records = self.logger.read_records()
        self._last_refresh_ms = now
        self.scroll_offset = min(
            self.scroll_offset,
            max(0, len(self.records) - self.visible_rows),
        )

    def handle_event(self, event: pygame.event.Event) -> str | None:
        """Handle scrolling and navigation to the CSV file or its directory."""
        if self.clear_confirmation_open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.clear_confirmation_open = False
                return None
            if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
                return None
            if self.cancel_clear_button.is_clicked(event):
                self.clear_confirmation_open = False
                return None
            if self.confirm_clear_button.is_clicked(event):
                try:
                    if self.logger.clear_all_data():
                        self.records = []
                        self.scroll_offset = 0
                        self.clear_status = "測試數據已清空。"
                        self.clear_status_color = (45, 125, 85)
                    else:
                        self.clear_status = (
                            "CSV 檔案目前無法清空，請關閉 Excel 後再試。"
                        )
                        self.clear_status_color = ERROR_COLOR
                except OSError as error:
                    self.clear_status = f"清空失敗：{error}"
                    self.clear_status_color = ERROR_COLOR
                self.clear_confirmation_open = False
                self._last_refresh_ms = pygame.time.get_ticks()
                return None
            return None

        if event.type == pygame.MOUSEWHEEL:
            self.scroll_offset = max(
                0,
                min(
                    max(0, len(self.records) - self.visible_rows),
                    self.scroll_offset - event.y,
                ),
            )
            return None
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None
        if self.back_button.is_clicked(event):
            return "home"
        if self.clear_button.is_clicked(event):
            self.clear_confirmation_open = True
            self.clear_status = ""
            return None
        if self.open_button.is_clicked(event):
            self._open_csv_or_directory()
        return None

    def _open_csv_or_directory(self) -> None:
        """Open the result file when present, otherwise its containing folder."""
        target = self.logger.csv_path
        if not target.exists():
            target = target.parent
        os.startfile(str(target))

    def draw(self, surface: pygame.Surface) -> None:
        """Render a scrollable table of logged participant results."""
        surface.fill(BACKGROUND_COLOR)
        title = self.title_font.render(
            "論文實驗數據紀錄研討 (Research Data Logs)",
            ANTIALIAS,
            TEXT_COLOR,
        )
        surface.blit(title, title.get_rect(center=(self.screen_width // 2, 54)))

        margin = 28
        table = pygame.Rect(
            margin,
            100,
            self.screen_width - margin * 2,
            self.screen_height - 178,
        )
        pygame.draw.rect(surface, CARD_COLOR, table, border_radius=12)
        pygame.draw.rect(
            surface,
            CARD_BORDER_COLOR,
            table,
            width=1,
            border_radius=12,
        )

        columns = (
            ("受試者 ID", 50),
            ("課別 / 模式", 180),
            ("生詞總數", 350),
            ("總嘗試次數", 440),
            ("試錯次數", 535),
            ("作答命中率(%)", 635),
            ("錯題清單", 780),
        )
        for label, x in columns:
            header = self.header_font.render(label, ANTIALIAS, MUTED_COLOR)
            surface.blit(header, header.get_rect(midleft=(x, 125)))

        visible_records = self.records[
            self.scroll_offset:self.scroll_offset + self.visible_rows
        ]
        clip = surface.get_clip()
        surface.set_clip(pygame.Rect(table.left + 1, 145, table.width - 2, table.height - 46))
        for index, record in enumerate(visible_records):
            row_y = self.first_row_y + index * self.row_height
            row_rect = pygame.Rect(
                table.left + 12,
                row_y,
                table.width - 24,
                self.row_height - 4,
            )
            pygame.draw.rect(surface, BACKGROUND_COLOR, row_rect, border_radius=8)
            values = (
                record.get("受試者編號", ""),
                self._format_lesson_mode(
                    record.get("課別", ""),
                    record.get("遊戲模式", ""),
                ),
                record.get("生詞總數", "0"),
                record.get("總嘗試次數", "0"),
                record.get("試錯次數", "0"),
                f"{record.get('作答命中率(%)', '0')}%",
                record.get("錯題清單", "") or "—",
            )
            for value, (_, x) in zip(values, columns):
                text = self.row_font.render(value, ANTIALIAS, TEXT_COLOR)
                surface.blit(text, text.get_rect(midleft=(x, row_rect.centery)))
        surface.set_clip(clip)

        if not self.records:
            empty = self.row_font.render(
                "尚無研究紀錄。完成任一遊戲後，結果會自動顯示於此。",
                ANTIALIAS,
                MUTED_COLOR,
            )
            surface.blit(
                empty,
                empty.get_rect(center=(self.screen_width // 2, 210)),
            )
        elif len(self.records) > self.visible_rows:
            hint = self.row_font.render(
                "使用滑鼠滾輪瀏覽其他紀錄",
                ANTIALIAS,
                MUTED_COLOR,
            )
            surface.blit(
                hint,
                hint.get_rect(center=(self.screen_width // 2, table.bottom - 12)),
            )

        self.back_button.draw(surface, self.button_font)
        self.open_button.draw(surface, self.button_font)
        self.clear_button.draw(surface, self.button_font)
        if self.clear_status:
            status = self.message_font.render(
                self.clear_status,
                ANTIALIAS,
                self.clear_status_color,
            )
            surface.blit(
                status,
                status.get_rect(
                    center=(self.screen_width // 2, self.screen_height - 88)
                ),
            )
        folder_color = (255, 255, 255)
        folder_x = self.open_button.rect.left + 14
        folder_y = self.open_button.rect.centery
        pygame.draw.rect(
            surface,
            folder_color,
            pygame.Rect(folder_x, folder_y - 5, 22, 14),
            border_radius=2,
        )
        pygame.draw.rect(
            surface,
            folder_color,
            pygame.Rect(folder_x + 2, folder_y - 9, 9, 5),
            border_radius=2,
        )
        if self.clear_confirmation_open:
            overlay = pygame.Surface(
                (self.screen_width, self.screen_height),
                pygame.SRCALPHA,
            )
            overlay.fill((20, 34, 52, 150))
            surface.blit(overlay, (0, 0))
            dialog = pygame.Rect(
                self.screen_width // 2 - 260,
                self.screen_height // 2 - 92,
                520,
                190,
            )
            pygame.draw.rect(surface, CARD_COLOR, dialog, border_radius=14)
            pygame.draw.rect(
                surface,
                CARD_BORDER_COLOR,
                dialog,
                width=1,
                border_radius=14,
            )
            prompt = self.message_font.render(
                "確定要清空所有研究測試數據與錯題本嗎？",
                ANTIALIAS,
                TEXT_COLOR,
            )
            surface.blit(
                prompt,
                prompt.get_rect(center=(dialog.centerx, dialog.top + 58)),
            )
            self.confirm_clear_button.draw(surface, self.button_font)
            self.cancel_clear_button.draw(surface, self.button_font)

    @staticmethod
    def _format_lesson_mode(lesson: str, game_type: str) -> str:
        """Shorten stored lesson and game labels for the dashboard table."""
        lesson = str(lesson).strip()
        lesson_suffix = lesson.rsplit("L", 1)[-1]
        short_lesson = f"L{lesson_suffix}" if lesson_suffix.isdigit() else lesson

        mode = str(game_type).strip()
        if mode.startswith("Matching"):
            mode = "Matching"
        elif "Word Guessing" in mode:
            mode = "Word Guessing"
        elif "Listen" in mode:
            mode = "Listen & Find"

        return f"{short_lesson} / {mode}"
