import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
import time
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.data_loader import DataLoader
from src.data_logger import DataLogger

st.set_page_config(
    page_title="當代中文 L1-L6 數位生詞練習 | Mandarin Vocabulary Practice",
    layout="centered",
    initial_sidebar_state="expanded",
)

# 頂部留白 ＋ 隱藏 Streamlit 標題旁自動產生的錨點連結圖示
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 3.5rem !important;
        padding-bottom: 1.5rem !important;
    }
    [data-testid="stHeaderActionElements"],
    .stMarkdown h1 a,
    .stMarkdown h2 a,
    .stMarkdown h3 a,
    .stMarkdown h4 a {
        display: none !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# 中英雙語主副標題
st.markdown(
    "<div style='font-size: 1.25rem; font-weight: 700; line-height: 1.4; margin-bottom: 0.2rem;'>"
    "🎮 華語生詞練習 ｜ Mandarin Vocabulary Practice"
    "</div>"
    "<div style='font-size: 0.88rem; color: rgba(250, 250, 250, 0.7); margin-bottom: 0.85rem;'>"
    "《當代中文課程》第二冊 A Course in Contemporary Chinese 2 (L1–L6)"
    "</div>",
    unsafe_allow_html=True,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "mandarin_words_by_level.json"
SOUND_DIR = BASE_DIR / "sound"
TW_TZ = timezone(timedelta(hours=8))


@st.cache_resource
def get_data_loader(file_mtime: float) -> DataLoader:
    return DataLoader(DATA_PATH)


@st.cache_resource
def get_local_logger() -> DataLogger:
    return DataLogger()


try:
    data_loader = get_data_loader(DATA_PATH.stat().st_mtime)
except Exception as e:
    st.error(f"⚠️ 載入資料庫失敗 Failed to load database：{e}")
    st.stop()

local_logger = get_local_logger()

if "wrong_words" not in st.session_state:
    st.session_state.wrong_words = []
if "review_filter_tab" not in st.session_state:
    st.session_state.review_filter_tab = "全部 All"

LESSON_MAP = {
    "L1 請問，到師大怎麼走？": "當代中文B2-L1",
    "L2 還是坐捷運吧！": "當代中文B2-L2",
    "L3 你的中文進步了！": "當代中文B2-L3",
    "L4 我打工，我教法文": "當代中文B2-L4",
    "L5 吃喜酒": "當代中文B2-L5",
    "L6 我打算搬到學校附近": "當代中文B2-L6",
}

LESSON_EN_MAP = {
    "當代中文B2-L1": "Excuse Me. How Do You Get to Shida?",
    "當代中文B2-L2": "Take the MRT Instead!",
    "當代中文B2-L3": "Your Chinese Has Improved!",
    "當代中文B2-L4": "I Work Part-time. I Teach French.",
    "當代中文B2-L5": "Attending a Wedding Reception",
    "當代中文B2-L6": "I Plan to Move Closer to School",
}


def append_row_to_gsheet(row_values: list) -> tuple[bool, str]:
    """若已設定 Streamlit Secrets，將一筆測驗紀錄寫入 Google 試算表。"""
    try:
        has_secrets = (
            "gcp_service_account" in st.secrets and "gsheet_url" in st.secrets
        )
    except Exception:
        has_secrets = False

    if not has_secrets:
        msg = "未偵測到完整 Secrets 設定（gcp_service_account 或 gsheet_url 缺失）"
        st.warning(msg)
        print(msg)
        return (
            False,
            "本機測試模式：紀錄已存於本機 CSV（部署至雲端並設定金鑰後將自動同步 Google 試算表）",
        )

    try:
        import gspread
        from google.oauth2.service_account import Credentials

        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]
        creds = Credentials.from_service_account_info(
            dict(st.secrets["gcp_service_account"]), scopes=scopes
        )
        client = gspread.authorize(creds)
        sheet = client.open_by_url(st.secrets["gsheet_url"]).sheet1

        if not sheet.row_values(1):
            sheet.append_row(
                list(DataLogger.FIELDNAMES), value_input_option="USER_ENTERED"
            )

        sheet.append_row(row_values, value_input_option="USER_ENTERED")
        st.success("已自動同步至 Google 試算表 (Synced to Google Sheets)")
        return True, "已自動同步至 Google 試算表 (Synced to Google Sheets)"
    except Exception as exc:
        err_msg = f"Google 試算表寫入失敗：{exc}"
        st.error(err_msg)
        print(err_msg)
        return False, err_msg


def save_round_metrics(
    participant_id: str,
    lesson_key: str,
    game_type: str,
    vocabulary_total: int,
    total_attempts: int,
    error_count: int,
    round_wrong_words: list[dict],
    hit_count: int,
) -> tuple[bool, str]:
    """同時寫入本機 CSV 與雲端 Google 試算表，欄位與 DataLogger 完全一致。"""
    clean_id = participant_id.strip() or "UNKNOWN"
    hit_rate = hit_count / total_attempts * 100 if total_attempts else 0.0
    word_list_str = ";".join(
        dict.fromkeys(
            str(w.get("hanzi", "")).strip()
            for w in round_wrong_words
            if str(w.get("hanzi", "")).strip()
        )
    )
    timestamp_tw = datetime.now(TW_TZ).strftime("%Y-%m-%d %H:%M:%S")

    try:
        local_logger.log_game_result(
            participant_id=clean_id,
            lesson=lesson_key,
            game_type=game_type,
            vocabulary_total=vocabulary_total,
            total_attempts=total_attempts,
            error_count=error_count,
            wrong_words=round_wrong_words,
            hit_count=hit_count,
        )
    except Exception:
        pass

    row_values = [
        timestamp_tw,
        clean_id,
        lesson_key,
        game_type,
        vocabulary_total,
        total_attempts,
        error_count,
        f"{hit_rate:.2f}",
        word_list_str,
    ]
    return append_row_to_gsheet(row_values)


def get_lesson_num(lesson_key: str) -> int:
    """從課別代碼（如當代中文B2-L1）取得課別數字。"""
    tail = lesson_key.rsplit("L", 1)[-1]
    return int(tail) if tail.isdigit() else 99


def go_to_review(lesson_code: str = "全部 All") -> None:
    """從結算畫面直接切換至錯題複習模組，並跳至對應課別分頁。"""
    st.session_state.nav_module = "錯題複習 Review Mistakes"
    st.session_state.review_filter_tab = lesson_code


def record_wrong_word(
    lesson_key: str,
    lesson_label: str,
    hanzi: str,
    pinyin: str,
    meaning: str,
    source: str,
) -> None:
    """將答錯的生詞寫入錯題複習本（同課同詞不重複加入）。"""
    lesson_code = f"L{get_lesson_num(lesson_key)}"
    already_recorded = any(
        w["hanzi"] == hanzi and w.get("lesson_key") == lesson_key
        for w in st.session_state.wrong_words
    )
    if not already_recorded:
        st.session_state.wrong_words.append(
            {
                "lesson_key": lesson_key,
                "lesson_code": lesson_code,
                "lesson": lesson_label,
                "hanzi": hanzi,
                "pinyin": pinyin,
                "meaning": meaning,
                "source": source,
            }
        )


def resolve_audio_path(lesson_key: str, hanzi: str) -> Path | None:
    """讀取 sound/L{課別}/{漢字}.mp3 單詞音檔。"""
    lesson_num = get_lesson_num(lesson_key)
    lesson_dir = SOUND_DIR / f"L{lesson_num}"
    target_name = hanzi.strip()

    for ext in (".mp3", ".wav"):
        candidate = lesson_dir / f"{target_name}{ext}"
        if candidate.exists():
            return candidate
    return None


def play_hidden_audio(audio_path: Path, play_key: str) -> None:
    """透過背景音訊元件播放單詞發音（用於生詞卡與錯題複習頁）。"""
    audio_bytes = audio_path.read_bytes()
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")
    mime_type = "audio/wav" if audio_path.suffix.lower() == ".wav" else "audio/mpeg"
    components.html(
        f"""
        <audio autoplay>
            <source src="data:{mime_type};base64,{b64_audio}" type="{mime_type}">
        </audio>
        <!-- {play_key} -->
        """,
        height=0,
    )


def render_instant_audio_button(audio_path: Path, question_uid: str) -> None:
    """進題自動播放，並提供純前端零延遲的「🔊 再聽一次 Replay」按鈕。"""
    audio_bytes = audio_path.read_bytes()
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")
    mime_type = "audio/wav" if audio_path.suffix.lower() == ".wav" else "audio/mpeg"
    components.html(
        f"""
        <style>html,body{{margin:0;padding:0;overflow:hidden;}}*{{box-sizing:border-box;}}</style><div style="margin: 0; padding: 0;">
            <audio id="q-audio" autoplay playsinline>
                <source src="data:{mime_type};base64,{b64_audio}" type="{mime_type}">
            </audio>
            <button id="replay-btn" type="button"
                onclick="const a = document.getElementById('q-audio'); if (a) {{ a.currentTime = 0; a.play(); }}"
                style="width: 100%; height: 2.5rem; border-radius: 0.5rem;
                       border: 1px solid rgba(250, 250, 250, 0.2);
                       background-color: #131720; color: #fafafa;
                       font-family: 'Source Sans Pro', sans-serif;
                       font-size: 0.95rem; font-weight: 400; cursor: pointer;">
                🔊 再聽一次 Replay
            </button>
        </div>
        <!-- {question_uid} -->
        """,
        height=44,
    )


def render_option_result_box(text: str, state: str) -> None:
    """作答後以綠框、紅框或淡化框呈現結果，高度與按鈕一致。"""
    if state == "correct":
        border = "1px solid #2ecc71"
        bg = "rgba(46, 204, 113, 0.16)"
        color = "#fafafa"
        icon = "<span style='font-size: 0.82rem; margin-right: 0.35rem;'>✅</span>"
    elif state == "wrong":
        border = "1px solid #ff4b4b"
        bg = "rgba(255, 75, 75, 0.16)"
        color = "#fafafa"
        icon = "<span style='font-size: 0.82rem; margin-right: 0.35rem;'>❌</span>"
    else:
        border = "1px solid rgba(250, 250, 250, 0.2)"
        bg = "transparent"
        color = "rgba(250, 250, 250, 0.45)"
        icon = ""

    st.markdown(
        f"<div style='box-sizing: border-box; border: {border}; background-color: {bg}; color: {color}; "
        f"border-radius: 0.5rem; height: 2.5rem; padding: 0 0.75rem; margin: 0 0 1rem 0; "
        f"display: flex; align-items: center; justify-content: center; "
        f"font-family: \"Source Sans Pro\", sans-serif; font-size: 1rem; font-weight: 400; line-height: 1.6;'>"
        f"{icon}<span>{text}</span></div>",
        unsafe_allow_html=True,
    )


def render_footer_hint(
    is_answered: bool, hanzi: str, pinyin: str, meaning: str
) -> None:
    """預留固定高度的單詞提示列，避免作答後外框往下撐開。"""
    footer_html = (
        f"📖 <b>{hanzi}</b>（{pinyin}）— {meaning}" if is_answered else "&nbsp;"
    )
    st.markdown(
        f"<div style='font-size: 0.875rem; color: rgba(250, 250, 250, 0.65); "
        f"min-height: 1.35rem; line-height: 1.35rem; margin-top: 0.15rem;'>"
        f"{footer_html}</div>",
        unsafe_allow_html=True,
    )


def render_live_countdown(remaining_sec: float) -> None:
    """在限時挑戰模式中顯示平滑倒數計時器。"""
    safe_sec = max(0.0, remaining_sec)
    components.html(
        f"""
        <div id="timer-box" style="font-family: sans-serif; font-size: 0.95rem; font-weight: 600;
             color: #60a5fa; text-align: right; padding: 0.2rem 0.4rem;">
            ⏱️ <span id="sec-val">{int(safe_sec)}</span>s
        </div>
        <script>
            let left = {safe_sec:.2f};
            const el = document.getElementById("sec-val");
            const box = document.getElementById("timer-box");
            const timer = setInterval(() => {{
                left = Math.max(0, left - 0.25);
                el.textContent = Math.ceil(left);
                if (left <= 10) {{
                    box.style.color = "#f87171";
                }}
                if (left <= 0) {{
                    clearInterval(timer);
                }}
            }}, 250);
        </script>
        """,
        height=32,
    )


def render_id_required_notice(user_id: str) -> bool:
    """檢查是否已填寫測試者編號；若未填寫則顯示雙語提示並回傳 False。"""
    if user_id.strip():
        return True
    st.warning(
        "👈 請先在左側輸入 **測試者編號 / 姓名**（手機請點左上角 `>`），才能開始練習。\n\n"
        "Please enter your **Participant ID / Name** in the left menu (tap `>` at top-left on mobile) to begin."
    )
    return False


# ----------------- 側邊欄選單（精簡下拉選單 ＋ 中英雙語活動） -----------------
st.sidebar.markdown(
    "<div style='font-size: 1.35rem; font-weight: 700; margin-bottom: 0.75rem;'>"
    "⚙️ 學習選單 Menu"
    "</div>",
    unsafe_allow_html=True,
)

user_id = st.sidebar.text_input(
    "👤 測試者編號 / 姓名 ID / Name",
    value="",
    placeholder="例如 e.g., T01 / 王老師 / S001",
)
selected_lesson_label = st.sidebar.selectbox(
    "📚 選一課 Select Lesson", list(LESSON_MAP.keys())
)
selected_lesson_key = LESSON_MAP[selected_lesson_label]
selected_lesson_inline = (
    f"{selected_lesson_label} ({LESSON_EN_MAP[selected_lesson_key]})"
)
lesson_num = get_lesson_num(selected_lesson_key)
lesson_code = f"L{lesson_num}"
lesson_short_name = f"第 {lesson_num} 課 L{lesson_num}"

module_options = [
    "生詞卡 Flashcards",
    "猜生詞 Word Quiz",
    "聽音選字 Listen & Find",
    "配對遊戲 Matching Game",
    "錯題複習 Review Mistakes",
]
selected_module = st.sidebar.radio(
    "🎯 選一個活動 Select Activity", module_options, key="nav_module"
)

# ----------------- 讀取該課生詞並建立單詞音檔對照 -----------------
raw_words_list = data_loader.get_words_by_type(selected_lesson_key, "vocabulary")
unique_words_map: dict[str, dict] = {}
for item in raw_words_list:
    hanzi = str(item.get("hanzi", "")).strip()
    if hanzi and hanzi not in unique_words_map:
        enriched = dict(item)
        enriched["hanzi"] = hanzi
        enriched["_audio_path"] = resolve_audio_path(selected_lesson_key, hanzi)
        unique_words_map[hanzi] = enriched

words_list = list(unique_words_map.values())


def start_guessing_round(
    lesson_key: str, vocab_list: list, round_limit: int, quiz_mode: str
) -> None:
    """初始化並開始一輪新的猜生詞練習。"""
    shuffled_words = list(vocab_list)
    random.shuffle(shuffled_words)
    st.session_state.guess_lesson = lesson_key
    st.session_state.guess_round_limit = round_limit
    st.session_state.guess_mode = quiz_mode
    st.session_state.guess_word_order = shuffled_words[:round_limit]
    st.session_state.guess_index = 0
    st.session_state.guess_score = 0
    st.session_state.guess_answered = False
    st.session_state.guess_selected = None
    st.session_state.guess_options = []
    st.session_state.guess_round_wrong = []
    st.session_state.guess_logged = False
    st.session_state.guess_sync_msg = ""
    st.session_state.guess_finished = False
    st.session_state.guess_started = True


def start_listening_round(
    lesson_key: str, audio_vocab_list: list, round_limit: int
) -> None:
    """初始化並開始一輪新的聽音選字練習。"""
    shuffled_words = list(audio_vocab_list)
    random.shuffle(shuffled_words)
    st.session_state.listen_lesson = lesson_key
    st.session_state.listen_round_limit = round_limit
    st.session_state.listen_word_order = shuffled_words[:round_limit]
    st.session_state.listen_index = 0
    st.session_state.listen_score = 0
    st.session_state.listen_answered = False
    st.session_state.listen_selected = None
    st.session_state.listen_options = []
    st.session_state.listen_round_wrong = []
    st.session_state.listen_logged = False
    st.session_state.listen_sync_msg = ""
    st.session_state.listen_finished = False
    st.session_state.listen_started = True


def start_matching_round(
    lesson_key: str, vocab_list: list, mode: str, pair_count: int
) -> None:
    """初始化並開始一輪新的配對遊戲。"""
    chosen_words = random.sample(vocab_list, pair_count)
    st.session_state.match_lesson = lesson_key
    st.session_state.match_mode = mode
    st.session_state.match_pair_count = pair_count
    st.session_state.match_round_words = chosen_words
    st.session_state.match_score = 0
    st.session_state.match_combo = 0
    st.session_state.match_max_combo = 0
    st.session_state.match_steps = 0
    st.session_state.match_matched_pairs = 0
    st.session_state.match_wrong_count = 0
    st.session_state.match_round_wrong = []
    st.session_state.match_logged = False
    st.session_state.match_sync_msg = ""
    st.session_state.match_finished = False
    st.session_state.match_finish_msg = "全部配對完成！All Matched!"
    st.session_state.match_started = True
    st.session_state.match_end_time = time.time() + 60.0

    if mode == "翻卡記憶 Memory Flip":
        deck = []
        for idx, w in enumerate(chosen_words):
            deck.append(
                {
                    "pair_idx": idx,
                    "kind": "hanzi",
                    "text": w["hanzi"],
                    "matched": False,
                    "revealed": False,
                }
            )
            deck.append(
                {
                    "pair_idx": idx,
                    "kind": "pinyin",
                    "text": w["pinyin"],
                    "matched": False,
                    "revealed": False,
                }
            )
        random.shuffle(deck)
        st.session_state.match_mem_deck = deck
        st.session_state.match_mem_selected = []
        st.session_state.match_mem_mismatch = []
        st.session_state.match_mem_preview = True
    else:
        left_order = list(range(pair_count))
        right_order = list(range(pair_count))
        random.shuffle(left_order)
        random.shuffle(right_order)
        st.session_state.match_left_order = left_order
        st.session_state.match_right_order = right_order
        st.session_state.match_matched_set = set()
        st.session_state.match_sel_left = None
        st.session_state.match_sel_right = None
        st.session_state.match_col_mismatch = None


# ================= 模組 1：生詞卡 Flashcards =================
if selected_module.startswith("生詞卡"):
    st.caption(
        f"📍 {selected_lesson_inline} ｜ 共 {len(words_list)} 個生詞 ({len(words_list)} words)"
    )

    if not words_list:
        st.warning("⚠️ 這一課目前沒有生詞資料。No vocabulary data for this lesson.")
    else:
        view_mode = st.radio(
            "顯示方式 View Mode", ["卡片 Cards", "表格 Table"], horizontal=True
        )

        if view_mode.startswith("表格"):
            table_rows = [
                {
                    "漢字 Hanzi": w.get("hanzi", ""),
                    "拼音 Pinyin": w.get("pinyin", ""),
                    "英文 Meaning": w.get("meaning", ""),
                }
                for w in words_list
            ]
            st.dataframe(pd.DataFrame(table_rows), width="stretch", hide_index=True)
        else:
            flashcard_play_request: tuple[Path, str] | None = None
            cols = st.columns(2)

            for idx, item in enumerate(words_list):
                word = item.get("hanzi", "")
                pinyin = item.get("pinyin", "")
                meaning = item.get("meaning", "")
                audio_file: Path | None = item.get("_audio_path")

                with cols[idx % 2]:
                    with st.container(border=True):
                        c_word, c_audio = st.columns(
                            [3.1, 1.0], vertical_alignment="center"
                        )
                        with c_word:
                            st.markdown(
                                f"<div style='font-size: 1.32rem; font-weight: 700; line-height: 1.35;'>"
                                f"{word} <code style='font-size: 1.02rem; font-weight: 400;'>{pinyin}</code>"
                                f"</div>",
                                unsafe_allow_html=True,
                            )
                        with c_audio:
                            if audio_file is not None:
                                if st.button(
                                    "🔊",
                                    key=f"fc_play_{selected_lesson_key}_{idx}",
                                    help="聽發音 Listen",
                                    width="stretch",
                                ):
                                    nonce = st.session_state.get("fc_play_nonce", 0) + 1
                                    st.session_state.fc_play_nonce = nonce
                                    flashcard_play_request = (
                                        audio_file,
                                        f"fc-{selected_lesson_key}-{word}-{nonce}",
                                    )
                            else:
                                st.button(
                                    "🔇",
                                    key=f"fc_noaudio_{selected_lesson_key}_{idx}",
                                    help="無音檔 No audio",
                                    width="stretch",
                                    disabled=True,
                                )

                        meaning_html = meaning if meaning else "&nbsp;"
                        st.markdown(
                            f"<div style='font-size: 0.95rem; color: rgba(250, 250, 250, 0.85); margin-top: 0.25rem;'>"
                            f"{meaning_html}</div>",
                            unsafe_allow_html=True,
                        )

            if flashcard_play_request is not None:
                play_hidden_audio(
                    flashcard_play_request[0], flashcard_play_request[1]
                )


# ================= 模組 2：猜生詞 Word Quiz =================
elif selected_module.startswith("猜生詞"):
    if not words_list or len(words_list) < 4:
        st.warning("⚠️ 這一課生詞不到 4 個，無法練習。Fewer than 4 words in this lesson.")
    else:
        if st.session_state.get("guess_lesson") != selected_lesson_key:
            st.session_state.guess_lesson = selected_lesson_key
            st.session_state.guess_started = False
            st.session_state.guess_finished = False

        # ---------- 階段 A：開始前設定卡 ----------
        if not st.session_state.get("guess_started", False):
            st.caption(
                f"📍 {selected_lesson_inline} ｜ 共 {len(words_list)} 個生詞 ({len(words_list)} words)"
            )
            has_id = render_id_required_notice(user_id)
            with st.container(border=True):
                st.markdown(
                    "<div style='font-size: 1.15rem; font-weight: 700; margin-bottom: 0.45rem;'>"
                    "🎯 選一種練習 Choose Quiz Mode"
                    "</div>",
                    unsafe_allow_html=True,
                )
                chosen_mode = st.radio(
                    "練習方式 Quiz Mode",
                    ["看拼音選字 Pinyin → Hanzi", "看英文選字 English → Hanzi"],
                    horizontal=True,
                    label_visibility="collapsed",
                )
                chosen_count_label = st.radio(
                    "練習題數 Questions",
                    ["10 題 (10 Qs)", f"全部 All ({len(words_list)} Qs)"],
                    horizontal=True,
                )
                st.write("")
                if st.button(
                    "🚀 開始練習 Start",
                    type="primary",
                    width="stretch",
                    disabled=not has_id,
                ):
                    limit = (
                        10
                        if chosen_count_label.startswith("10")
                        else len(words_list)
                    )
                    start_guessing_round(
                        selected_lesson_key,
                        words_list,
                        min(limit, len(words_list)),
                        chosen_mode,
                    )
                    st.rerun()

        # ---------- 階段 B：進行中或結算畫面 ----------
        else:
            quiz_mode = st.session_state.guess_mode
            mode_short = quiz_mode.split(" ")[0]
            round_limit = st.session_state.guess_round_limit
            word_order = st.session_state.guess_word_order
            total_q = len(word_order)

            top_info_col, top_reset_col = st.columns(
                [3.9, 1.4], vertical_alignment="center"
            )
            with top_info_col:
                display_q_num = min(st.session_state.guess_index + 1, total_q)
                st.info(
                    f"📍 **{lesson_short_name}** ｜ **{mode_short}** ｜ "
                    f"🏆 **{st.session_state.guess_score} pts** ｜ "
                    f"📝 **{display_q_num} / {total_q}**"
                )
            with top_reset_col:
                if st.button("🔄 重新開始 Reset", width="stretch"):
                    st.session_state.guess_started = False
                    st.session_state.guess_finished = False
                    st.rerun()

            if st.session_state.get("guess_finished", False):
                correct_count = st.session_state.guess_score // 10
                error_count = total_q - correct_count

                if not st.session_state.get("guess_logged", False):
                    _, sync_msg = save_round_metrics(
                        participant_id=user_id,
                        lesson_key=selected_lesson_key,
                        game_type=f"Guessing ({mode_short})",
                        vocabulary_total=total_q,
                        total_attempts=total_q,
                        error_count=error_count,
                        round_wrong_words=st.session_state.get("guess_round_wrong", []),
                        hit_count=correct_count,
                    )
                    st.session_state.guess_logged = True
                    st.session_state.guess_sync_msg = sync_msg

                lesson_wrong_count = sum(
                    1
                    for w in st.session_state.wrong_words
                    if w.get("lesson_key") == selected_lesson_key
                )
                with st.container(border=True):
                    st.markdown(
                        "<div style='font-size: 1.25rem; font-weight: 700; margin-bottom: 0.5rem;'>"
                        "🏁 練習完成！Practice Complete!"
                        "</div>",
                        unsafe_allow_html=True,
                    )
                    st.write(
                        f"你完成了 **{lesson_short_name}** 的 {total_q} 題練習，答對 **{correct_count} 題**，拿到 **{st.session_state.guess_score} 分**！\n\n"
                        f"Completed {total_q} questions in **{lesson_short_name}** — **{correct_count}/{total_q} correct** (**{st.session_state.guess_score} pts**)!"
                    )

                    btn_c1, btn_c2, btn_c3 = st.columns(3)
                    with btn_c1:
                        if st.button("🔄 再玩一次 Again", type="primary", width="stretch"):
                            start_guessing_round(
                                selected_lesson_key,
                                words_list,
                                round_limit,
                                quiz_mode,
                            )
                            st.rerun()
                    with btn_c2:
                        if st.button("🔀 換模式 Mode", width="stretch"):
                            st.session_state.guess_started = False
                            st.session_state.guess_finished = False
                            st.rerun()
                    with btn_c3:
                        if lesson_wrong_count > 0:
                            st.button(
                                f"📝 錯題 Review ({lesson_wrong_count})",
                                width="stretch",
                                on_click=go_to_review,
                                args=(lesson_code,),
                            )
            else:
                curr_idx = st.session_state.guess_index
                target_word = word_order[curr_idx]
                target_hanzi = target_word.get("hanzi", "")
                target_pinyin = target_word.get("pinyin", "")
                target_meaning = target_word.get("meaning", "")

                if not st.session_state.guess_options:
                    other_words = [
                        w.get("hanzi")
                        for w in words_list
                        if w.get("hanzi") != target_hanzi
                    ]
                    distractors = random.sample(
                        other_words, min(3, len(other_words))
                    )
                    options = distractors + [target_hanzi]
                    random.shuffle(options)
                    st.session_state.guess_options = options

                is_answered = st.session_state.guess_answered
                selected_opt = st.session_state.guess_selected
                is_correct = is_answered and (selected_opt == target_hanzi)

                with st.container(border=True):
                    if quiz_mode.startswith("看拼音選字"):
                        st.markdown("💡 **請看拼音選字 Choose the matching Hanzi:**")
                        st.markdown(
                            f"<div style='font-size: 1.85rem; font-weight: 700; margin: 0.35rem 0 0.75rem 0;'>"
                            f"<code>{target_pinyin}</code>"
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown("💡 **請看英文選字 Choose the matching Hanzi:**")
                        st.markdown(
                            f"<div style='font-size: 1.35rem; font-weight: 700; margin: 0.35rem 0 0.75rem 0;'>"
                            f"{target_meaning}"
                            f"</div>",
                            unsafe_allow_html=True,
                        )

                    btn_cols = st.columns(2)
                    for i, option in enumerate(st.session_state.guess_options):
                        with btn_cols[i % 2]:
                            if not is_answered:
                                if st.button(
                                    option,
                                    key=f"guess_opt_{selected_lesson_key}_{mode_short}_{curr_idx}_{i}",
                                    width="stretch",
                                ):
                                    st.session_state.guess_answered = True
                                    st.session_state.guess_selected = option
                                    if option == target_hanzi:
                                        st.session_state.guess_score += 10
                                    else:
                                        st.session_state.guess_round_wrong.append(
                                            {
                                                "hanzi": target_hanzi,
                                                "pinyin": target_pinyin,
                                                "meaning": target_meaning,
                                            }
                                        )
                                        record_wrong_word(
                                            selected_lesson_key,
                                            selected_lesson_inline,
                                            target_hanzi,
                                            target_pinyin,
                                            target_meaning,
                                            mode_short,
                                        )
                                    st.rerun()
                            else:
                                if option == target_hanzi:
                                    render_option_result_box(option, "correct")
                                elif option == selected_opt:
                                    render_option_result_box(option, "wrong")
                                else:
                                    render_option_result_box(option, "neutral")

                    render_footer_hint(
                        is_answered, target_hanzi, target_pinyin, target_meaning
                    )

                if is_answered:
                    time.sleep(0.8 if is_correct else 1.5)
                    if curr_idx + 1 >= total_q:
                        st.session_state.guess_finished = True
                    else:
                        st.session_state.guess_index += 1
                        st.session_state.guess_answered = False
                        st.session_state.guess_selected = None
                        st.session_state.guess_options = []
                    st.rerun()


# ================= 模組 3：聽音選字 Listen & Find =================
elif selected_module.startswith("聽音選字"):
    audio_words = [w for w in words_list if w.get("_audio_path") is not None]

    if len(words_list) < 4:
        st.warning("⚠️ 這一課生詞不到 4 個，無法練習。Fewer than 4 words in this lesson.")
    elif not audio_words:
        st.warning(
            f"⚠️ 找不到 `sound/L{lesson_num}/` 單詞音檔。Audio files not found in `sound/L{lesson_num}/`."
        )
    else:
        if st.session_state.get("listen_lesson") != selected_lesson_key:
            st.session_state.listen_lesson = selected_lesson_key
            st.session_state.listen_started = False
            st.session_state.listen_finished = False

        # ---------- 階段 A：開始前設定卡 ----------
        if not st.session_state.get("listen_started", False):
            st.caption(
                f"📍 {selected_lesson_inline} ｜ 共 {len(audio_words)} 個有聲生詞 ({len(audio_words)} audio words)"
            )
            has_id = render_id_required_notice(user_id)
            with st.container(border=True):
                st.markdown(
                    "<div style='font-size: 1.15rem; font-weight: 700; margin-bottom: 0.45rem;'>"
                    "🎧 聽音選字 Listen & Find"
                    "</div>",
                    unsafe_allow_html=True,
                )
                default_q = min(10, len(audio_words))
                count_options = (
                    [f"{default_q} 題 ({default_q} Qs)", f"全部 All ({len(audio_words)} Qs)"]
                    if len(audio_words) > 10
                    else [f"全部 All ({len(audio_words)} Qs)"]
                )
                chosen_count_label = st.radio(
                    "練習題數 Questions",
                    count_options,
                    horizontal=True,
                )
                st.write("")
                if st.button(
                    "🚀 開始練習 Start",
                    type="primary",
                    width="stretch",
                    disabled=not has_id,
                ):
                    limit = (
                        10
                        if chosen_count_label.startswith("10")
                        else len(audio_words)
                    )
                    start_listening_round(
                        selected_lesson_key,
                        audio_words,
                        min(limit, len(audio_words)),
                    )
                    st.rerun()

        # ---------- 階段 B：進行中或結算畫面 ----------
        else:
            round_limit = st.session_state.listen_round_limit
            word_order = st.session_state.listen_word_order
            total_q = len(word_order)

            top_info_col, top_reset_col = st.columns(
                [3.9, 1.4], vertical_alignment="center"
            )
            with top_info_col:
                display_q_num = min(st.session_state.listen_index + 1, total_q)
                st.info(
                    f"📍 **{lesson_short_name}** ｜ **聽音選字 Listen** ｜ "
                    f"🏆 **{st.session_state.listen_score} pts** ｜ "
                    f"📝 **{display_q_num} / {total_q}**"
                )
            with top_reset_col:
                if st.button("🔄 重新開始 Reset", width="stretch"):
                    st.session_state.listen_started = False
                    st.session_state.listen_finished = False
                    st.rerun()

            if st.session_state.get("listen_finished", False):
                correct_count = st.session_state.listen_score // 10
                error_count = total_q - correct_count

                if not st.session_state.get("listen_logged", False):
                    _, sync_msg = save_round_metrics(
                        participant_id=user_id,
                        lesson_key=selected_lesson_key,
                        game_type="Listen & Find",
                        vocabulary_total=total_q,
                        total_attempts=total_q,
                        error_count=error_count,
                        round_wrong_words=st.session_state.get("listen_round_wrong", []),
                        hit_count=correct_count,
                    )
                    st.session_state.listen_logged = True
                    st.session_state.listen_sync_msg = sync_msg

                lesson_wrong_count = sum(
                    1
                    for w in st.session_state.wrong_words
                    if w.get("lesson_key") == selected_lesson_key
                )
                with st.container(border=True):
                    st.markdown(
                        "<div style='font-size: 1.25rem; font-weight: 700; margin-bottom: 0.5rem;'>"
                        "🏁 練習完成！Practice Complete!"
                        "</div>",
                        unsafe_allow_html=True,
                    )
                    st.write(
                        f"你完成了 **{lesson_short_name}** 的 {total_q} 題聽力練習，答對 **{correct_count} 題**，拿到 **{st.session_state.listen_score} 分**！\n\n"
                        f"Completed {total_q} listening questions in **{lesson_short_name}** — **{correct_count}/{total_q} correct** (**{st.session_state.listen_score} pts**)!"
                    )

                    btn_c1, btn_c2 = st.columns(2)
                    with btn_c1:
                        if st.button("🔄 再玩一次 Again", type="primary", width="stretch"):
                            start_listening_round(
                                selected_lesson_key, audio_words, round_limit
                            )
                            st.rerun()
                    with btn_c2:
                        if lesson_wrong_count > 0:
                            st.button(
                                f"📝 錯題 Review ({lesson_wrong_count})",
                                width="stretch",
                                on_click=go_to_review,
                                args=(lesson_code,),
                            )
            else:
                curr_idx = st.session_state.listen_index
                target_word = word_order[curr_idx]
                target_hanzi = target_word.get("hanzi", "")
                target_pinyin = target_word.get("pinyin", "")
                target_meaning = target_word.get("meaning", "")
                audio_path: Path = target_word["_audio_path"]

                if not st.session_state.listen_options:
                    other_words = [
                        w.get("hanzi")
                        for w in words_list
                        if w.get("hanzi") != target_hanzi
                    ]
                    distractors = random.sample(
                        other_words, min(3, len(other_words))
                    )
                    options = distractors + [target_hanzi]
                    random.shuffle(options)
                    st.session_state.listen_options = options

                is_answered = st.session_state.listen_answered
                selected_opt = st.session_state.listen_selected
                is_correct = is_answered and (selected_opt == target_hanzi)

                with st.container(border=True):
                    
                    prompt_col, replay_col = st.columns(
                        [2.4, 1.4], vertical_alignment="center"
                    )
                    with prompt_col:
                        st.markdown("🎧 **聽一聽，選出正確的漢字 Listen & choose:**")
                    with replay_col:
                        if not is_answered:
                            render_instant_audio_button(
                                audio_path,
                                f"{selected_lesson_key}-{curr_idx}-{target_hanzi}",
                            )
                        else:
                            st.button(
                                "🔊 再聽一次 Replay",
                                key=f"replay_disabled_{selected_lesson_key}_{curr_idx}",
                                width="stretch",
                                disabled=True,
                            )

                    btn_cols = st.columns(2)
                    for i, option in enumerate(st.session_state.listen_options):
                        with btn_cols[i % 2]:
                            if not is_answered:
                                if st.button(
                                    option,
                                    key=f"listen_opt_{selected_lesson_key}_{curr_idx}_{i}",
                                    width="stretch",
                                ):
                                    st.session_state.listen_answered = True
                                    st.session_state.listen_selected = option
                                    if option == target_hanzi:
                                        st.session_state.listen_score += 10
                                    else:
                                        st.session_state.listen_round_wrong.append(
                                            {
                                                "hanzi": target_hanzi,
                                                "pinyin": target_pinyin,
                                                "meaning": target_meaning,
                                            }
                                        )
                                        record_wrong_word(
                                            selected_lesson_key,
                                            selected_lesson_inline,
                                            target_hanzi,
                                            target_pinyin,
                                            target_meaning,
                                            "聽音選字",
                                        )
                                    st.rerun()
                            else:
                                if option == target_hanzi:
                                    render_option_result_box(option, "correct")
                                elif option == selected_opt:
                                    render_option_result_box(option, "wrong")
                                else:
                                    render_option_result_box(option, "neutral")

                    render_footer_hint(
                        is_answered, target_hanzi, target_pinyin, target_meaning
                    )

                if is_answered:
                    time.sleep(0.8 if is_correct else 1.5)
                    if curr_idx + 1 >= total_q:
                        st.session_state.listen_finished = True
                    else:
                        st.session_state.listen_index += 1
                        st.session_state.listen_answered = False
                        st.session_state.listen_selected = None
                        st.session_state.listen_options = []
                    st.rerun()


# ================= 模組 4：配對遊戲 Matching Game =================
elif selected_module.startswith("配對遊戲"):
    if not words_list or len(words_list) < 6:
        st.warning("⚠️ 這一課生詞不到 6 個，無法進行配對。Fewer than 6 words for matching.")
    else:
        if st.session_state.get("match_lesson") != selected_lesson_key:
            st.session_state.match_lesson = selected_lesson_key
            st.session_state.match_started = False
            st.session_state.match_finished = False

        # ---------- 階段 A：開始前設定卡 ----------
        if not st.session_state.get("match_started", False):
            st.caption(
                f"📍 {selected_lesson_inline} ｜ 共 {len(words_list)} 個生詞 ({len(words_list)} words)"
            )
            has_id = render_id_required_notice(user_id)
            with st.container(border=True):
                st.markdown(
                    "<div style='font-size: 1.15rem; font-weight: 700; margin-bottom: 0.45rem;'>"
                    "🧩 選一種配對 Choose Matching Mode"
                    "</div>",
                    unsafe_allow_html=True,
                )
                chosen_match_mode = st.radio(
                    "配對模式 Matching Mode",
                    [
                        "輕鬆練習 Relaxed",
                        "限時挑戰 Timed (60s)",
                        "翻卡記憶 Memory Flip",
                    ],
                    horizontal=True,
                    label_visibility="collapsed",
                )
                mode_hints = {
                    "輕鬆練習 Relaxed": "不限時間，配對成功 +10 分、配錯 -2 分（最低 0 分）。No time limit — +10 pts per match, -2 pts per mismatch (min 0).",
                    "限時挑戰 Timed (60s)": "60 秒計時，配對 +10 分與 +2 秒、連對額外加分（配錯 -3 分與 -3 秒）。60s timer — +10 pts & +2s per match, combo bonus (-3 pts & -3s per mismatch).",
                    "翻卡記憶 Memory Flip": "先看 3 秒記住位置，再翻開兩張配對。Preview for 3s, then flip two matching cards.",
                }
                st.caption(f"💡 {mode_hints[chosen_match_mode]}")

                avail_counts = [
                    c for c in (6, 8, 10) if c <= len(words_list)
                ]
                chosen_pairs_label = st.radio(
                    "配對組數 Pairs",
                    [f"{c} 組 ({c} pairs)" for c in avail_counts],
                    horizontal=True,
                )
                st.write("")
                if st.button(
                    "🚀 開始練習 Start",
                    type="primary",
                    width="stretch",
                    disabled=not has_id,
                ):
                    pair_num = int(chosen_pairs_label.split(" ")[0])
                    start_matching_round(
                        selected_lesson_key,
                        words_list,
                        chosen_match_mode,
                        pair_num,
                    )
                    st.rerun()

        # ---------- 階段 B：進行中或結算畫面 ----------
        else:
            match_mode = st.session_state.match_mode
            mode_short = match_mode.split(" ")[0]
            pair_count = st.session_state.match_pair_count
            round_words = st.session_state.match_round_words

            if (
                match_mode.startswith("限時挑戰")
                and not st.session_state.match_finished
                and time.time() >= st.session_state.match_end_time
            ):
                st.session_state.match_finished = True
                st.session_state.match_finish_msg = "⏰ 時間到！Time's Up!"

            top_info_col, top_reset_col = st.columns(
                [3.9, 1.4], vertical_alignment="center"
            )
            with top_info_col:
                if match_mode.startswith("翻卡記憶"):
                    status_str = (
                        f"📍 **{lesson_short_name}** ｜ **翻卡記憶 Memory** ｜ "
                        f"👣 **{st.session_state.match_steps} 步 flips** ｜ "
                        f"✅ **{st.session_state.match_matched_pairs} / {pair_count}**"
                    )
                elif match_mode.startswith("限時挑戰"):
                    status_str = (
                        f"📍 **{lesson_short_name}** ｜ **限時挑戰 Timed** ｜ "
                        f"🏆 **{st.session_state.match_score} pts** ｜ "
                        f"🔥 **連對 Combo {st.session_state.match_combo}**"
                    )
                else:
                    status_str = (
                        f"📍 **{lesson_short_name}** ｜ **輕鬆練習 Relaxed** ｜ "
                        f"🏆 **{st.session_state.match_score} pts** ｜ "
                        f"✅ **{st.session_state.match_matched_pairs} / {pair_count}**"
                    )
                st.info(status_str)
            with top_reset_col:
                if st.button("🔄 重新開始 Reset", width="stretch"):
                    st.session_state.match_started = False
                    st.session_state.match_finished = False
                    st.rerun()

            # ---------- 結算畫面 ----------
            if st.session_state.match_finished:
                matched_hits = st.session_state.match_matched_pairs
                wrong_tries = st.session_state.get("match_wrong_count", 0)
                total_tries = matched_hits + wrong_tries

                if not st.session_state.get("match_logged", False):
                    _, sync_msg = save_round_metrics(
                        participant_id=user_id,
                        lesson_key=selected_lesson_key,
                        game_type=f"Matching ({mode_short})",
                        vocabulary_total=pair_count,
                        total_attempts=total_tries,
                        error_count=wrong_tries,
                        round_wrong_words=st.session_state.get("match_round_wrong", []),
                        hit_count=matched_hits,
                    )
                    st.session_state.match_logged = True
                    st.session_state.match_sync_msg = sync_msg

                lesson_wrong_count = sum(
                    1
                    for w in st.session_state.wrong_words
                    if w.get("lesson_key") == selected_lesson_key
                )
                with st.container(border=True):
                    st.markdown(
                        f"<div style='font-size: 1.25rem; font-weight: 700; margin-bottom: 0.5rem;'>"
                        f"🏁 {st.session_state.match_finish_msg}"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                    if match_mode.startswith("翻卡記憶"):
                        st.write(
                            f"你完成了 **{lesson_short_name}** 的 {pair_count} 組配對，總共翻牌 **{st.session_state.match_steps} 步**！\n\n"
                            f"Matched {pair_count} pairs in **{lesson_short_name}** — **{st.session_state.match_steps} flips**!"
                        )
                    elif match_mode.startswith("限時挑戰"):
                        st.write(
                            f"完成 **{matched_hits} / {pair_count} 組**，拿到 **{st.session_state.match_score} 分**（最高連對 **{st.session_state.match_max_combo}**）！\n\n"
                            f"Matched **{matched_hits}/{pair_count}** — **{st.session_state.match_score} pts** (Max Combo: **{st.session_state.match_max_combo}**)!"
                        )
                    else:
                        st.write(
                            f"你完成了 **{lesson_short_name}** 的 {pair_count} 組配對，拿到 **{st.session_state.match_score} 分**！\n\n"
                            f"Matched {pair_count} pairs in **{lesson_short_name}** — **{st.session_state.match_score} pts**!"
                        )

                    btn_c1, btn_c2, btn_c3 = st.columns(3)
                    with btn_c1:
                        if st.button("🔄 再玩一次 Again", type="primary", width="stretch"):
                            start_matching_round(
                                selected_lesson_key,
                                words_list,
                                match_mode,
                                pair_count,
                            )
                            st.rerun()
                    with btn_c2:
                        if st.button("🔀 換模式 Mode", width="stretch"):
                            st.session_state.match_started = False
                            st.session_state.match_finished = False
                            st.rerun()
                    with btn_c3:
                        if lesson_wrong_count > 0:
                            st.button(
                                f"📝 錯題 Review ({lesson_wrong_count})",
                                width="stretch",
                                on_click=go_to_review,
                                args=(lesson_code,),
                            )

            # ---------- 玩法 A：翻卡記憶（4 欄網格） ----------
            elif match_mode.startswith("翻卡記憶"):
                deck = st.session_state.match_mem_deck
                is_preview = st.session_state.get("match_mem_preview", False)
                mismatch_pair = st.session_state.get("match_mem_mismatch", [])

                with st.container(border=True):
                    if is_preview:
                        st.markdown(
                            "👀 **先記住卡片位置！（3 秒後蓋牌）Memorize the cards! (3s preview)**"
                        )
                    else:
                        st.markdown(
                            "🃏 **翻開兩張卡片配對 Flip two matching cards:**"
                        )

                    grid_cols = st.columns(4)
                    for idx, card in enumerate(deck):
                        with grid_cols[idx % 4]:
                            if card["matched"]:
                                render_option_result_box(card["text"], "correct")
                            elif idx in mismatch_pair:
                                render_option_result_box(card["text"], "wrong")
                            elif is_preview or card["revealed"]:
                                render_option_result_box(card["text"], "neutral")
                            else:
                                if st.button(
                                    "❓",
                                    key=f"mem_card_{selected_lesson_key}_{idx}",
                                    width="stretch",
                                    disabled=bool(mismatch_pair),
                                ):
                                    card["revealed"] = True
                                    sel = st.session_state.match_mem_selected
                                    sel.append(idx)
                                    if len(sel) == 2:
                                        st.session_state.match_steps += 1
                                        c1, c2 = deck[sel[0]], deck[sel[1]]
                                        if (
                                            c1["pair_idx"] == c2["pair_idx"]
                                            and c1["kind"] != c2["kind"]
                                        ):
                                            c1["matched"] = True
                                            c2["matched"] = True
                                            st.session_state.match_matched_pairs += 1
                                            st.session_state.match_mem_selected = []
                                            if (
                                                st.session_state.match_matched_pairs
                                                >= pair_count
                                            ):
                                                st.session_state.match_finished = True
                                                st.session_state.match_finish_msg = (
                                                    f"太棒了！Great Job! ({st.session_state.match_steps} flips)"
                                                )
                                        else:
                                            st.session_state.match_wrong_count += 1
                                            wrong_w = round_words[c1["pair_idx"]]
                                            st.session_state.match_round_wrong.append(wrong_w)
                                            record_wrong_word(
                                                selected_lesson_key,
                                                selected_lesson_inline,
                                                wrong_w["hanzi"],
                                                wrong_w["pinyin"],
                                                wrong_w.get("meaning", ""),
                                                mode_short,
                                            )
                                            st.session_state.match_mem_mismatch = list(sel)
                                            st.session_state.match_mem_selected = []
                                    st.rerun()

                if is_preview:
                    time.sleep(3.0)
                    st.session_state.match_mem_preview = False
                    st.rerun()

                if mismatch_pair:
                    time.sleep(0.8)
                    for m_idx in mismatch_pair:
                        if not deck[m_idx]["matched"]:
                            deck[m_idx]["revealed"] = False
                    st.session_state.match_mem_mismatch = []
                    st.rerun()

            # ---------- 玩法 B：輕鬆練習 & 限時挑戰（左右雙欄配對） ----------
            else:
                left_order = st.session_state.match_left_order
                right_order = st.session_state.match_right_order
                matched_set = st.session_state.match_matched_set
                sel_left = st.session_state.match_sel_left
                sel_right = st.session_state.match_sel_right
                col_mismatch = st.session_state.match_col_mismatch

                with st.container(border=True):
                    if match_mode.startswith("限時挑戰"):
                        hdr_l, hdr_r = st.columns([2.8, 1.2], vertical_alignment="center")
                        with hdr_l:
                            st.markdown(
                                "⚡ **點選左邊漢字與右邊拼音配對 Match Hanzi & Pinyin:**"
                            )
                        with hdr_r:
                            render_live_countdown(
                                st.session_state.match_end_time - time.time()
                            )
                    else:
                        st.markdown(
                            "🧩 **點選左邊漢字與右邊拼音配對 Match Hanzi & Pinyin:**"
                        )

                    for row in range(pair_count):
                        l_pair = left_order[row]
                        r_pair = right_order[row]
                        l_text = round_words[l_pair]["hanzi"]
                        r_text = round_words[r_pair]["pinyin"]

                        col_l, col_r = st.columns(2)
                        with col_l:
                            if l_pair in matched_set:
                                render_option_result_box(l_text, "correct")
                            elif col_mismatch and col_mismatch[0] == l_pair:
                                render_option_result_box(l_text, "wrong")
                            else:
                                is_l_sel = sel_left == l_pair
                                if st.button(
                                    f"👉 {l_text}" if is_l_sel else l_text,
                                    key=f"match_l_{selected_lesson_key}_{row}",
                                    type="primary" if is_l_sel else "secondary",
                                    width="stretch",
                                    disabled=bool(col_mismatch),
                                ):
                                    st.session_state.match_sel_left = (
                                        None if is_l_sel else l_pair
                                    )
                                    if (
                                        st.session_state.match_sel_left is not None
                                        and st.session_state.match_sel_right is not None
                                    ):
                                        lp = st.session_state.match_sel_left
                                        rp = st.session_state.match_sel_right
                                        if lp == rp:
                                            matched_set.add(lp)
                                            st.session_state.match_matched_pairs += 1
                                            if match_mode.startswith("限時挑戰"):
                                                st.session_state.match_combo += 1
                                                st.session_state.match_max_combo = max(
                                                    st.session_state.match_max_combo,
                                                    st.session_state.match_combo,
                                                )
                                                combo_bonus = (
                                                    st.session_state.match_combo - 1
                                                ) * 2
                                                st.session_state.match_score += (
                                                    10 + combo_bonus
                                                )
                                                st.session_state.match_end_time += 2.0
                                            else:
                                                st.session_state.match_score += 10
                                            st.session_state.match_sel_left = None
                                            st.session_state.match_sel_right = None
                                            if len(matched_set) >= pair_count:
                                                st.session_state.match_finished = True
                                                st.session_state.match_finish_msg = (
                                                    "全部配對完成！All Matched!"
                                                )
                                        else:
                                            st.session_state.match_wrong_count += 1
                                            wrong_w = round_words[lp]
                                            st.session_state.match_round_wrong.append(wrong_w)
                                            record_wrong_word(
                                                selected_lesson_key,
                                                selected_lesson_inline,
                                                wrong_w["hanzi"],
                                                wrong_w["pinyin"],
                                                wrong_w.get("meaning", ""),
                                                mode_short,
                                            )
                                            if match_mode.startswith("限時挑戰"):
                                                st.session_state.match_combo = 0
                                                st.session_state.match_score = max(
                                                    0, st.session_state.match_score - 3
                                                )
                                                st.session_state.match_end_time -= 3.0
                                                if (
                                                    time.time()
                                                    >= st.session_state.match_end_time
                                                ):
                                                    st.session_state.match_finished = True
                                                    st.session_state.match_finish_msg = (
                                                        "⏰ 時間到！Time's Up!"
                                                    )
                                            else:
                                                st.session_state.match_score = max(
                                                    0, st.session_state.match_score - 2
                                                )
                                            st.session_state.match_col_mismatch = (lp, rp)
                                            st.session_state.match_sel_left = None
                                            st.session_state.match_sel_right = None
                                    st.rerun()

                        with col_r:
                            if r_pair in matched_set:
                                render_option_result_box(r_text, "correct")
                            elif col_mismatch and col_mismatch[1] == r_pair:
                                render_option_result_box(r_text, "wrong")
                            else:
                                is_r_sel = sel_right == r_pair
                                if st.button(
                                    f"👉 {r_text}" if is_r_sel else r_text,
                                    key=f"match_r_{selected_lesson_key}_{row}",
                                    type="primary" if is_r_sel else "secondary",
                                    width="stretch",
                                    disabled=bool(col_mismatch),
                                ):
                                    st.session_state.match_sel_right = (
                                        None if is_r_sel else r_pair
                                    )
                                    if (
                                        st.session_state.match_sel_left is not None
                                        and st.session_state.match_sel_right is not None
                                    ):
                                        lp = st.session_state.match_sel_left
                                        rp = st.session_state.match_sel_right
                                        if lp == rp:
                                            matched_set.add(lp)
                                            st.session_state.match_matched_pairs += 1
                                            if match_mode.startswith("限時挑戰"):
                                                st.session_state.match_combo += 1
                                                st.session_state.match_max_combo = max(
                                                    st.session_state.match_max_combo,
                                                    st.session_state.match_combo,
                                                )
                                                combo_bonus = (
                                                    st.session_state.match_combo - 1
                                                ) * 2
                                                st.session_state.match_score += (
                                                    10 + combo_bonus
                                                )
                                                st.session_state.match_end_time += 2.0
                                            else:
                                                st.session_state.match_score += 10
                                            st.session_state.match_sel_left = None
                                            st.session_state.match_sel_right = None
                                            if len(matched_set) >= pair_count:
                                                st.session_state.match_finished = True
                                                st.session_state.match_finish_msg = (
                                                    "全部配對完成！All Matched!"
                                                )
                                        else:
                                            st.session_state.match_wrong_count += 1
                                            wrong_w = round_words[lp]
                                            st.session_state.match_round_wrong.append(wrong_w)
                                            record_wrong_word(
                                                selected_lesson_key,
                                                selected_lesson_inline,
                                                wrong_w["hanzi"],
                                                wrong_w["pinyin"],
                                                wrong_w.get("meaning", ""),
                                                mode_short,
                                            )
                                            if match_mode.startswith("限時挑戰"):
                                                st.session_state.match_combo = 0
                                                st.session_state.match_score = max(
                                                    0, st.session_state.match_score - 3
                                                )
                                                st.session_state.match_end_time -= 3.0
                                                if (
                                                    time.time()
                                                    >= st.session_state.match_end_time
                                                ):
                                                    st.session_state.match_finished = True
                                                    st.session_state.match_finish_msg = (
                                                        "⏰ 時間到！Time's Up!"
                                                    )
                                            else:
                                                st.session_state.match_score = max(
                                                    0, st.session_state.match_score - 2
                                                )
                                            st.session_state.match_col_mismatch = (lp, rp)
                                            st.session_state.match_sel_left = None
                                            st.session_state.match_sel_right = None
                                    st.rerun()

                if col_mismatch:
                    time.sleep(0.65)
                    st.session_state.match_col_mismatch = None
                    st.rerun()


# ================= 模組 5：錯題複習 Review Mistakes =================
elif selected_module.startswith("錯題複習"):
    tab_options = ["全部 All", "L1", "L2", "L3", "L4", "L5", "L6"]
    selected_tab = st.radio(
        "篩選課別 Filter by Lesson",
        tab_options,
        horizontal=True,
        key="review_filter_tab",
        label_visibility="collapsed",
    )

    all_wrong = st.session_state.wrong_words
    if selected_tab.startswith("全部"):
        filtered_words = sorted(
            all_wrong,
            key=lambda w: get_lesson_num(w.get("lesson_key", "當代中文B2-L99")),
        )
    else:
        filtered_words = [
            w for w in all_wrong if w.get("lesson_code") == selected_tab
        ]

    if not filtered_words:
        empty_msg = (
            "🎉 目前沒有錯題，繼續保持！No mistakes yet — keep it up!"
            if selected_tab.startswith("全部")
            else f"🎉 第 {selected_tab[1:]} 課目前沒有錯題！No mistakes in {selected_tab}!"
        )
        with st.container(border=True):
            st.markdown(
                f"<div style='font-size: 1.15rem; font-weight: 700; margin-bottom: 0.4rem;'>"
                f"{empty_msg}"
                f"</div>",
                unsafe_allow_html=True,
            )
            st.caption(
                "在「猜生詞」、「聽音選字」或「配對遊戲」答錯的生詞會自動收集在這裡。"
                "Missed words from Word Quiz, Listen & Find, and Matching Game appear here automatically."
            )
    else:
        hdr_col, clear_col = st.columns([3.5, 1.3], vertical_alignment="center")
        with hdr_col:
            st.caption(
                f"📝 共 **{len(filtered_words)}** 個待複習生詞 ({len(filtered_words)} words to review)"
            )
        with clear_col:
            if st.button("🧹 清空本頁 Clear", width="stretch"):
                if selected_tab.startswith("全部"):
                    st.session_state.wrong_words = []
                else:
                    st.session_state.wrong_words = [
                        w
                        for w in st.session_state.wrong_words
                        if w.get("lesson_code") != selected_tab
                    ]
                st.rerun()

        play_request: tuple[Path, str] | None = None

        for idx, word in enumerate(filtered_words):
            w_hanzi = word.get("hanzi", "")
            w_pinyin = word.get("pinyin", "")
            w_meaning = word.get("meaning", "")
            w_lesson_key = word.get("lesson_key", selected_lesson_key)
            w_code = word.get("lesson_code", "")
            audio_file = resolve_audio_path(w_lesson_key, w_hanzi)

            with st.container(border=True):
                c_word, c_audio, c_del = st.columns(
                    [3.0, 1.2, 1.2], vertical_alignment="center"
                )
                with c_word:
                    badge_html = (
                        f"<span style='display: inline-block; font-size: 0.78rem; font-weight: 600; "
                        f"color: #60a5fa; background: rgba(96, 165, 250, 0.15); "
                        f"border-radius: 0.35rem; padding: 0.05rem 0.45rem; margin-right: 0.45rem;'>"
                        f"{w_code}</span>"
                        if selected_tab.startswith("全部") and w_code
                        else ""
                    )
                    st.markdown(
                        f"<div style='font-size: 1.15rem; font-weight: 700;'>"
                        f"{badge_html}{w_hanzi} "
                        f"<code style='font-size: 0.98rem; font-weight: 400;'>{w_pinyin}</code>"
                        f"</div>"
                        f"<div style='font-size: 0.88rem; color: rgba(250, 250, 250, 0.65); margin-top: 0.15rem;'>"
                        f"{w_meaning}</div>",
                        unsafe_allow_html=True,
                    )
                with c_audio:
                    if audio_file is not None:
                        if st.button(
                            "🔊 播放 Play",
                            key=f"rev_play_{w_lesson_key}_{w_hanzi}_{idx}",
                            width="stretch",
                        ):
                            nonce = st.session_state.get("review_play_nonce", 0) + 1
                            st.session_state.review_play_nonce = nonce
                            play_request = (
                                audio_file,
                                f"rev-{w_lesson_key}-{w_hanzi}-{nonce}",
                            )
                    else:
                        st.button(
                            "🔇 無音檔 No Audio",
                            key=f"rev_noaudio_{w_lesson_key}_{w_hanzi}_{idx}",
                            width="stretch",
                            disabled=True,
                        )
                with c_del:
                    if st.button(
                        "🗑️ 移出 Remove",
                        key=f"rev_del_{w_lesson_key}_{w_hanzi}_{idx}",
                        width="stretch",
                    ):
                        st.session_state.wrong_words = [
                            item
                            for item in st.session_state.wrong_words
                            if not (
                                item.get("lesson_key") == w_lesson_key
                                and item.get("hanzi") == w_hanzi
                            )
                        ]
                        st.rerun()

        if play_request is not None:
            play_hidden_audio(play_request[0], play_request[1])