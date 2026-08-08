"""
keyboards.py
All ReplyKeyboardMarkup / InlineKeyboardMarkup builders live here.

NOTE on the main menu:
The spec requested "exactly 8 buttons in 4 rows of 2" but only 5 labels were
explicitly named (AI Chat, Rasmni Tahlil Qilish, YouTube Hub, Profil,
Sozlamalar). To satisfy the 4x2 grid requirement, three extra utility
buttons were added: "🆘 Yordam", "💎 Premium" and "📊 Statistika".
Swap MAIN_MENU_EXTRA_BUTTONS below if you had different labels in mind.
"""

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from config import settings

# ------------------------------------------------------------------ #
# Main persistent reply keyboard (5 rows x 2 buttons)
# ------------------------------------------------------------------ #
BTN_AI_CHAT = "🤖 AI Chat"
BTN_VISION = "🖼 Rasm Yaratish"
BTN_YOUTUBE = "🌐 YouTube Hub"
BTN_TTS = "🎙 Ovoz yozish"
BTN_HELP = "🆘 Yordam"
BTN_STATS = "📊 Statistika"
BTN_PREMIUM = "💎 Premium"
BTN_PROFILE = "👤 Profil"
BTN_SETTINGS = "⚙️ Sozlamalar"


def main_menu_kb() -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton(text=BTN_AI_CHAT), KeyboardButton(text=BTN_VISION)],
        [KeyboardButton(text=BTN_YOUTUBE), KeyboardButton(text=BTN_TTS)],
        [KeyboardButton(text=BTN_HELP), KeyboardButton(text=BTN_STATS)],
        [KeyboardButton(text=BTN_PREMIUM), KeyboardButton(text=BTN_PROFILE)],
        [KeyboardButton(text=BTN_SETTINGS)],
    ]
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True, is_persistent=True)


# ------------------------------------------------------------------ #
# YouTube Hub inline keyboard
# ------------------------------------------------------------------ #
CB_YT_SEARCH = "yt_search_video"
CB_YT_AUDIO = "yt_search_audio"
CB_YT_SUMMARY = "yt_summary"


def youtube_hub_kb() -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="🔍 Video Topish", callback_data=CB_YT_SEARCH)],
        [
            InlineKeyboardButton(
                text="📊 Kanal Statistika",
                url=f"https://t.me/{settings.YOUTUBE_ANALYSER_BOT}",
            )
        ],
        [InlineKeyboardButton(text="🎵 MP3 / Audio Yuklash", callback_data=CB_YT_AUDIO)],
        [InlineKeyboardButton(text="📝 Video Konspekt / Summary", callback_data=CB_YT_SUMMARY)],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


# ------------------------------------------------------------------ #
# TTS Voice style inline keyboard
# ------------------------------------------------------------------ #
CB_VOICE_PREFIX = "voice_"

VOICE_STYLES = {
    "princess": "👩 Ayol Ovozi (Princess)",
    "pirate": "🏴‍☠️ Erkak Ovozi (Pirate)",
    "chipmunk": "🐿 Burunduk (Chipmunk)",
    "monster": "👹 Maxluq (Monster)",
    "normal": "🎙 Asl Ovoz (Normal)",
}


def voice_style_kb() -> InlineKeyboardMarkup:
    rows = []
    for key, label in VOICE_STYLES.items():
        rows.append(
            [InlineKeyboardButton(text=label, callback_data=f"{CB_VOICE_PREFIX}{key}")]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ------------------------------------------------------------------ #
# Settings / persona inline keyboard
# ------------------------------------------------------------------ #
# "adaptive" (🎭 O'zgaruvchan) — DEFAULT persona for every new user.
# The rest are selectable any time from ⚙️ Sozlamalar.
PERSONAS = {
    "adaptive": "🎭 O'zgaruvchan",
    "codex": "💻 Codex",
    "bro": "🤖 Friendly Bro",
    "sarcastic": "🔥 Sarcastic AI",
    "hazilkash": "😂 Hazilkash",
    "romantic": "💕 Romantic",
    "urushqoq": "⚔️ Urushqoq",
    "Kamsituvchi": "😏 Kamsituvchi",
    "Sexy": "🔞 Sexy Ai"
}

CB_PERSONA_PREFIX = "persona_"


def settings_kb(current_persona: str = "adaptive") -> InlineKeyboardMarkup:
    rows = []
    for key, label in PERSONAS.items():
        prefix = "✅ " if key == current_persona else ""
        rows.append(
            [InlineKeyboardButton(text=f"{prefix}{label}", callback_data=f"{CB_PERSONA_PREFIX}{key}")]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ------------------------------------------------------------------ #
# Generic cancel / back keyboard
# ------------------------------------------------------------------ #
def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Bekor qilish")]],
        resize_keyboard=True,
    )
