"""
config.py
Centralized configuration using pydantic-settings.
All values are loaded from environment variables / .env file.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- Telegram ---
    BOT_TOKEN: str
    ADMIN_ID: int

    # --- OpenRouter ---
    OPENROUTER_API_KEY: str
    OPENROUTER_TEXT_MODEL: str = "google/gemma-2-9b-it:free"  # default free model
    TTS_MODEL: str = "fish-audio/s2.1-pro-free:free"  # TTS model

    # --- Database ---
    DB_PATH: str = "bot_database.db"

    # --- YouTube / yt-dlp ---
    YOUTUBE_ANALYSER_BOT: str = "YTchannelAnalyserXss_bot"
    MAX_VIDEO_SIZE_MB: int = 50          # Telegram bot API upload limit safeguard
    MAX_AUDIO_SIZE_MB: int = 50
    DOWNLOAD_DIR: str = "downloads"

    # --- Misc ---
    LOG_LEVEL: str = "INFO"

    # --- Render / Web Service ---
    # Render.com "Web Service" tipida deploy qilinganda avtomatik PORT
    # environment o'zgaruvchisini beradi va shu portni tinglashni talab
    # qiladi (aks holda "no open ports detected" xatosi bilan servis
    # to'xtatiladi). Bot Telegram bilan long-polling orqali ishlaydi,
    # shu sabab faqat health-check uchun yengil HTTP server ko'tariladi.
    PORT: int = 8000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
