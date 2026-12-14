"""Load and query vocabulary data for the CCVRS application."""

import json
from pathlib import Path
from typing import Any, Literal


WordType = Literal["vocabulary", "chunk"]
VocabularyEntry = dict[str, Any]


class DataLoader:
    """Read vocabulary entries and provide lesson- and type-based queries."""

    DEFAULT_DATA_PATH = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "mandarin_words_by_level.json"
    )

    def __init__(self, data_path: str | Path = DEFAULT_DATA_PATH) -> None:
        """Load and validate the vocabulary database from a JSON file."""
        self.data_path = Path(data_path)
        with self.data_path.open(encoding="utf-8") as data_file:
            data: Any = json.load(data_file)

        if not isinstance(data, dict):
            raise ValueError(
                f"Vocabulary database must be a JSON object: {self.data_path}"
            )

        for lesson, entries in data.items():
            if not isinstance(lesson, str) or not isinstance(entries, list):
                raise ValueError(
                    "Each lesson must map to a list of vocabulary entries: "
                    f"{self.data_path}"
                )
            if not all(isinstance(entry, dict) for entry in entries):
                raise ValueError(
                    f"Every entry in lesson {lesson!r} must be a JSON object: "
                    f"{self.data_path}"
                )

        self._data: dict[str, list[VocabularyEntry]] = data

    def get_lesson_words(self, lesson: str) -> list[VocabularyEntry]:
        """Return all vocabulary entries for a lesson.

        Raises:
            KeyError: If the requested lesson is not in the database.
        """
        try:
            return self._data[lesson]
        except KeyError as error:
            raise KeyError(f"Lesson {lesson!r} was not found in the database") from error

    def get_words_by_type(
        self, lesson: str, word_type: WordType
    ) -> list[VocabularyEntry]:
        """Return entries in a lesson matching ``vocabulary`` or ``chunk``."""
        if word_type not in ("vocabulary", "chunk"):
            raise ValueError(
                "word_type must be either 'vocabulary' or 'chunk'"
            )

        return [
            entry
            for entry in self.get_lesson_words(lesson)
            if entry.get("type") == word_type
        ]
