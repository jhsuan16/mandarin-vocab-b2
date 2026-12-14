"""Persist research-game metrics as Excel-friendly CSV rows."""

import csv
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Sequence

from src.data_loader import VocabularyEntry


class DataLogger:
    """Append game results and retain rows in memory while the CSV is locked."""

    FIELDNAMES = (
        "測驗時間",
        "受試者編號",
        "課別",
        "遊戲模式",
        "生詞總數",
        "總嘗試次數",
        "試錯次數",
        "作答命中率(%)",
        "錯題清單",
    )
    LEGACY_ENGLISH_FIELDNAMES = (
        "Timestamp",
        "Participant_ID",
        "Lesson",
        "Game_Type",
        "Total_Questions",
        "Correct_Count",
        "Wrong_Count",
        "Accuracy_Rate",
        "Error_Rate",
        "Wrong_Words",
    )
    LEGACY_CHINESE_FIELDNAMES = (
        "測驗時間",
        "受試者編號",
        "課別",
        "遊戲模式",
        "總題數",
        "答對數",
        "答錯數",
        "答對率(%)",
        "答錯率(%)",
        "錯題清單",
    )

    def __init__(self, csv_path: str | Path | None = None) -> None:
        self.csv_path = (
            Path(csv_path)
            if csv_path is not None
            else Path(__file__).resolve().parent.parent
            / "data_logs"
            / "experiment_results.csv"
        )
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        self._pending_rows: list[dict[str, object]] = []
        self._header_ready = False
        self._warned_locked = False
        try:
            self._ensure_header()
        except PermissionError:
            self._warn_file_locked()

    def log_game_result(
        self,
        participant_id: str,
        lesson: str,
        game_type: str,
        vocabulary_total: int,
        total_attempts: int,
        error_count: int,
        wrong_words: Sequence[VocabularyEntry],
        hit_count: int,
    ) -> None:
        """Append one validated summary, buffering it if Excel locks the CSV."""
        if not participant_id.strip():
            raise ValueError("Participant ID must not be empty")
        if min(vocabulary_total, total_attempts, error_count, hit_count) < 0:
            raise ValueError("Question and answer counts cannot be negative")
        if (
            error_count > total_attempts
            or hit_count > vocabulary_total
            or hit_count > total_attempts
        ):
            raise ValueError("Game metrics exceed their corresponding totals")
        hit_rate = (
            hit_count / total_attempts * 100 if total_attempts else 0.0
        )
        word_list = ";".join(
            dict.fromkeys(
                str(word.get("hanzi", word.get("word", ""))).strip()
                for word in wrong_words
                if str(word.get("hanzi", word.get("word", ""))).strip()
            )
        )
        row: dict[str, object] = {
            "測驗時間": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "受試者編號": participant_id.strip(),
            "課別": lesson,
            "遊戲模式": game_type,
            "生詞總數": vocabulary_total,
            "總嘗試次數": total_attempts,
            "試錯次數": error_count,
            "作答命中率(%)": f"{hit_rate:.2f}",
            "錯題清單": word_list,
        }
        self._pending_rows.append(row)
        self.flush_pending()

    def flush_pending(self) -> bool:
        """Retry writing queued rows; return false while the CSV remains locked."""
        if not self._pending_rows:
            return True
        try:
            self._ensure_header()
            with self.csv_path.open(
                "a",
                newline="",
                # The file already has its single UTF-8 BOM from its header.
                # Plain UTF-8 avoids inserting another BOM before each row.
                encoding="utf-8",
            ) as csv_file:
                writer = csv.DictWriter(csv_file, fieldnames=self.FIELDNAMES)
                writer.writerows(self._pending_rows)
                csv_file.flush()
        except PermissionError:
            self._warn_file_locked()
            return False
        self._pending_rows.clear()
        self._warned_locked = False
        return True

    def clear_all_data(self) -> bool:
        """Atomically reset the CSV and clear buffered results and review words."""
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                newline="",
                encoding="utf-8-sig",
                dir=self.csv_path.parent,
                prefix=f"{self.csv_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as csv_file:
                temporary_path = Path(csv_file.name)
                csv.DictWriter(
                    csv_file,
                    fieldnames=self.FIELDNAMES,
                ).writeheader()
                csv_file.flush()
                os.fsync(csv_file.fileno())

            os.replace(temporary_path, self.csv_path)
        except PermissionError:
            self._warn_file_locked()
            return False
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

        self._pending_rows.clear()
        self._header_ready = True
        self._warned_locked = False
        from src.listen_game import review_words

        review_words.clear()
        return True

    def _ensure_header(self) -> None:
        """Create the Chinese header or migrate the previous English schema."""
        if self._header_ready:
            return
        if not self.csv_path.exists() or self.csv_path.stat().st_size == 0:
            with self.csv_path.open(
                "w",
                newline="",
                encoding="utf-8-sig",
            ) as csv_file:
                csv.DictWriter(
                    csv_file,
                    fieldnames=self.FIELDNAMES,
                ).writeheader()
            self._header_ready = True
            return

        with self.csv_path.open(
            "r",
            newline="",
            encoding="utf-8-sig",
        ) as csv_file:
            reader = csv.DictReader(csv_file)
            headers = reader.fieldnames or []
            rows = list(reader)

        if tuple(headers) == self.FIELDNAMES:
            self._header_ready = True
            return
        if tuple(headers) not in (
            self.LEGACY_CHINESE_FIELDNAMES,
            self.LEGACY_ENGLISH_FIELDNAMES,
        ):
            raise ValueError(
                f"Unsupported CSV header in {self.csv_path}: {headers!r}"
            )

        migrated_rows = [self._migrate_legacy_row(row) for row in rows]
        temporary_path = self.csv_path.with_suffix(
            f"{self.csv_path.suffix}.tmp"
        )
        with temporary_path.open(
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=self.FIELDNAMES)
            writer.writeheader()
            writer.writerows(migrated_rows)
        temporary_path.replace(self.csv_path)
        self._header_ready = True

    @staticmethod
    def _migrate_legacy_row(row: dict[str, str]) -> dict[str, str]:
        """Translate a previous CSV row into the current research metrics."""
        if "Timestamp" in row:
            timestamp = str(row.get("Timestamp") or "")
            participant_id = str(row.get("Participant_ID") or "")
            lesson = str(row.get("Lesson") or "")
            game_type = str(row.get("Game_Type") or "")
            old_total = row.get("Total_Questions", "0")
            old_correct = row.get("Correct_Count", "0")
            old_errors = row.get("Wrong_Count", "0")
            wrong_words = row.get("Wrong_Words", "")
        else:
            timestamp = str(row.get("測驗時間") or "")
            participant_id = str(row.get("受試者編號") or "")
            lesson = str(row.get("課別") or "")
            game_type = str(row.get("遊戲模式") or "")
            old_total = row.get("總題數", "0")
            old_correct = row.get("答對數", "0")
            old_errors = row.get("答錯數", "0")
            wrong_words = row.get("錯題清單", "")

        try:
            parsed_timestamp = datetime.fromisoformat(
                timestamp.replace("Z", "+00:00")
            )
            timestamp = parsed_timestamp.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass

        total = int(old_total or 0)
        correct = int(old_correct or 0)
        errors = int(old_errors or 0)
        is_matching = game_type.startswith("Matching")
        vocabulary_total = 10 if is_matching else total
        total_attempts = vocabulary_total + errors if is_matching else total
        hit_count = vocabulary_total if is_matching else correct
        hit_rate = (
            hit_count / total_attempts * 100 if total_attempts else 0.0
        )
        return {
            "測驗時間": timestamp,
            "受試者編號": participant_id,
            "課別": lesson,
            "遊戲模式": game_type,
            "生詞總數": str(vocabulary_total),
            "總嘗試次數": str(total_attempts),
            "試錯次數": str(errors),
            "作答命中率(%)": f"{hit_rate:.2f}",
            "錯題清單": wrong_words,
        }

    def _warn_file_locked(self) -> None:
        if not self._warned_locked:
            print("CSV 檔案被開啟中，數據暫存於記憶體")
            self._warned_locked = True

    def read_records(self) -> list[dict[str, str]]:
        """Return persisted rows plus any rows currently buffered in memory."""
        records: list[dict[str, str]] = []
        if self.csv_path.exists() and self.csv_path.stat().st_size:
            with self.csv_path.open(
                "r",
                newline="",
                encoding="utf-8-sig",
            ) as csv_file:
                reader = csv.DictReader(csv_file)
                for record in reader:
                    headers = tuple(reader.fieldnames or ())
                    if headers in (
                        self.LEGACY_CHINESE_FIELDNAMES,
                        self.LEGACY_ENGLISH_FIELDNAMES,
                    ):
                        record = self._migrate_legacy_row(record)
                    records.append(record)
        records.extend(
            {
                field: str(row.get(field, ""))
                for field in self.FIELDNAMES
            }
            for row in self._pending_rows
        )
        return records
