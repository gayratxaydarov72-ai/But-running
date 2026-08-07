# AI Multi-Media & YouTube Hub Bot

Production-ready Telegram bot built with **aiogram 3.x**, **Google Gemini 1.5**, and **yt-dlp**.

## Features
- 🤖 Context-aware AI chat (Gemini 1.5 Flash) with 3 switchable personas
- 📦 Auto-generates downloadable `.zip`/code files when the user's prompt asks for one
- 👁 Image analysis via Gemini Vision (errors, math problems, objects)
- 🌐 YouTube video search & download, MP3 extraction, and AI-generated video summaries (via transcript/captions)
- 👤 Profile with live usage stats
- 🛡 Admin panel: `/stat`, `/post` (broadcast), `/ban`, `/unban`

## Setup

1. **System dependency**: install `ffmpeg` (required by yt-dlp for MP3 extraction):
   ```bash
   sudo apt-get install ffmpeg   # Debian/Ubuntu
   ```

2. **Python dependencies**:
   ```bash
   python -m venv venv
   source venv/bin/activate      # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Configure environment**:
   ```bash
   cp .env.example .env
   # then edit .env with your real BOT_TOKEN, ADMIN_ID, GEMINI_API_KEY
   ```

4. **Run**:
   ```bash
   python main.py
   ```

## Project structure
```
├── config.py       # Pydantic settings (.env loader)
├── database.py     # aiosqlite: users, personas, bans, metrics
├── keyboards.py     # Reply & inline keyboard builders
├── services.py      # Gemini AI, yt-dlp, in-memory ZIP builder
├── handlers.py       # All routers: AI chat, Vision, YouTube Hub, Admin
├── main.py           # Dispatcher bootstrap & middleware
├── requirements.txt
└── .env.example
```

## Notes
- The main reply keyboard spec provided only 5 explicit button labels for an
  8-button (4x2) grid. Three placeholder buttons ("🆘 Yordam", "📊 Statistika",
  "💎 Premium") were added to complete the layout — rename/replace them in
  `keyboards.py` (`main_menu_kb`) if you had different labels in mind.
- Telegram Bot API caps regular bot uploads at 50MB; `MAX_VIDEO_SIZE_MB` /
  `MAX_AUDIO_SIZE_MB` in `.env` enforce this before sending.
- YouTube summaries rely on available subtitles/auto-captions via yt-dlp; if a
  video has none, the bot falls back to the video description or returns a
  clear error instead of failing silently.
