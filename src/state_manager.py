"""Application state and lesson selection management."""

MENU = "MENU"
VISUALIZER = "VISUALIZER"
GAME_COLLOCATION = "GAME_COLLOCATION"
GAME_DECODER = "GAME_DECODER"
GAME_SPEED = "GAME_SPEED"
MATCHING_GAME = "MATCHING_GAME"
GUESSING_GAME = "GUESSING_GAME"
LISTEN_GAME = "LISTEN_GAME"
REVIEW_MODE = "REVIEW_MODE"
ADMIN_DASHBOARD = "ADMIN_DASHBOARD"

VALID_STATES = {
    MENU,
    VISUALIZER,
    GAME_COLLOCATION,
    GAME_DECODER,
    GAME_SPEED,
    MATCHING_GAME,
    GUESSING_GAME,
    LISTEN_GAME,
    REVIEW_MODE,
    ADMIN_DASHBOARD,
}
VALID_LESSONS = tuple(f"當代中文B2-L{number}" for number in range(1, 7))


class StateManager:
    """Track the active screen state and currently selected lesson."""

    def __init__(self) -> None:
        self.current_state = MENU
        self.current_lesson = VALID_LESSONS[0]

    def change_state(self, state: str) -> None:
        """Switch to a known application state."""
        if state not in VALID_STATES:
            raise ValueError(f"Unknown application state: {state!r}")
        self.current_state = state

    def select_lesson(self, lesson: str) -> None:
        """Select one of the six supported textbook lessons."""
        if lesson not in VALID_LESSONS:
            raise ValueError(f"Unknown lesson: {lesson!r}")
        self.current_lesson = lesson
