"""
handlers.py
All aiogram Routers: AI chat, Vision, YouTube Hub, Profile/Settings, Admin.

A single `router` object is exported and included from main.py.
"""

from __future__ import annotations

import logging
import os

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    FSInputFile,
    Message,
)
from aiogram.utils.chat_action import ChatActionSender

from config import settings
from database import db
from keyboards import (
    BTN_AI_CHAT,
    BTN_HELP,
    BTN_PREMIUM,
    BTN_PROFILE,
    BTN_SETTINGS,
    BTN_STATS,
    BTN_TTS,
    BTN_VISION,
    BTN_YOUTUBE,
    CB_PERSONA_PREFIX,
    CB_VOICE_PREFIX,
    CB_YT_AUDIO,
    CB_YT_SEARCH,
    CB_YT_SUMMARY,
    PERSONAS,
    VOICE_STYLES,
    cancel_kb,
    main_menu_kb,
    settings_kb,
    voice_style_kb,
    youtube_hub_kb,
)
from services import openrouter_service, voice_modifier_service, wants_file_output, youtube_service, zip_service

logger = logging.getLogger(__name__)

router = Router(name="root")


# ==================================================================== #
# FSM STATES
# ==================================================================== #
class AIChatStates(StatesGroup):
    chatting = State()


class VisionStates(StatesGroup):
    waiting_prompt = State()


class YouTubeStates(StatesGroup):
    waiting_video_query = State()
    waiting_audio_query = State()
    waiting_summary_url = State()


class VoiceModifierStates(StatesGroup):
    waiting_voice_style = State()
    waiting_voice = State()


class AdminStates(StatesGroup):
    waiting_broadcast = State()
    waiting_ban_id = State()


CANCEL_TEXT = "❌ Bekor qilish"


# ==================================================================== #
# BAN-CHECK MIDDLEWARE (simple inline filter, applied per-handler)
# ==================================================================== #
async def _is_user_banned(user_id: int) -> bool:
    return await db.is_banned(user_id)


# ==================================================================== #
# COMMON: /start, cancel, help
# ==================================================================== #
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await db.add_or_update_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.full_name,
    )
    await message.answer(
        "👋 <b>AI Multi-Media & YouTube Hub Bot</b>ga xush kelibsiz!\n\n"
        "🤖 Hub Ai bilan suhbatlashing va kod/loyihalar generatsiya qiling\n"
        "👁 Rasmlarni AI orqali tahlil qiling\n"
        "🌐 YouTube'dan video/audio yuklab oling va konspekt tayyorlang\n\n"
        "Quyidagi menyudan birini tanlang 👇",
        reply_markup=main_menu_kb(),
        parse_mode="HTML",
    )


@router.message(F.text == CANCEL_TEXT)
async def cancel_any_state(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi. Bosh menyu:", reply_markup=main_menu_kb())


@router.message(F.text == BTN_HELP)
async def show_help(message: Message):
    await message.answer(
        "ℹ️ <b>Yordam</b>\n\n"
        "🤖 AI Chat — Hub Ai bilan erkin suhbat, kod so'rasangiz kod, "
        "\"zip/fayl\" desangiz tayyor loyiha arxivi olasiz.\n"
        "🖼 Rasm Yaratish — matn yozib rasm generatsiya qiling.\n"
        "🌐 YouTube Hub — video/audio qidirish, yuklash va konspekt.\n"
        "🎙 Ovoz yozish — botga ovozli xabar yuborib, uning ovozini o'zgartirish (Princess/Pirate).\n"
        "👤 Profil — statistikangiz.\n"
        "⚙️ Sozlamalar — AI xarakterini tanlang.",
        parse_mode="HTML",
    )


@router.message(F.text == BTN_PREMIUM)
async def show_premium(message: Message):
    await message.answer("💎 Premium tez orada ishga tushadi! Kuzatib boring.")


# ==================================================================== #
# PROFILE
# ==================================================================== #
@router.message(F.text == BTN_PROFILE)
async def show_profile(message: Message):
    user = await db.get_user(message.from_user.id)
    if user is None:
        await db.add_or_update_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
        user = await db.get_user(message.from_user.id)

    status = "🚫 Bloklangan" if user["is_banned"] else "✅ Faol"
    persona_label = PERSONAS.get(user["persona"], user["persona"])

    text = (
        "👤 <b>Profil ma'lumotlari</b>\n\n"
        f"🆔 ID: <code>{user['user_id']}</code>\n"
        f"📛 Ism: {user['full_name']}\n"
        f"📊 So'rovlar soni: {user['total_requests']}\n"
        f"🎭 Tanlangan rejim: {persona_label}\n"
        f"📅 Ro'yxatdan o'tgan: {user['registered_at'][:10]}\n"
        f"🕓 Oxirgi faollik: {user['last_active_at'][:10]}\n"
        f"📌 Holat: {status}"
    )
    await message.answer(text, parse_mode="HTML")


# ==================================================================== #
# SETTINGS / PERSONA
# ==================================================================== #
@router.message(F.text == BTN_SETTINGS)
async def show_settings(message: Message):
    persona = await db.get_persona(message.from_user.id)
    await message.answer(
        "⚙️ <b>Sozlamalar</b>\n\nAI uchun xarakter (persona) tanlang:",
        reply_markup=settings_kb(persona),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith(CB_PERSONA_PREFIX))
async def set_persona_callback(callback: CallbackQuery):
    persona_key = callback.data.removeprefix(CB_PERSONA_PREFIX)
    if persona_key not in PERSONAS:
        await callback.answer("Noma'lum rejim", show_alert=True)
        return
    await db.set_persona(callback.from_user.id, persona_key)
    await callback.message.edit_reply_markup(reply_markup=settings_kb(persona_key))
    await callback.answer(f"✅ Tanlandi: {PERSONAS[persona_key]}")


# ==================================================================== #
# AI CHAT
# ==================================================================== #
@router.message(F.text == BTN_AI_CHAT)
async def start_ai_chat(message: Message, state: FSMContext):
    await state.set_state(AIChatStates.chatting)
    await state.update_data(history=[])
    await message.answer(
        "🤖 AI Chat rejimi yoqildi. Savolingizni yozing.\n"
        "Kod/loyiha va uni <b>zip/fayl</b> qilib yuborishimni xohlasangiz, shunday deb yozing 😉\n\n " 
        "bot bir oz sekin ulanishni kuting😉"
        f"Chiqish uchun: {CANCEL_TEXT}",
        reply_markup=cancel_kb(),
        parse_mode="HTML",
    )


@router.message(StateFilter(AIChatStates.chatting), F.text, ~F.text.startswith("/"))
async def handle_ai_chat_message(message: Message, state: FSMContext, bot: Bot):
    if await _is_user_banned(message.from_user.id):
        await message.answer("🚫 Siz botdan foydalanishdan bloklangansiz.")
        return

    user_prompt = message.text
    data = await state.get_data()
    history = data.get("history", [])
    persona = await db.get_persona(message.from_user.id)

    async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
        reply_text = await openrouter_service.chat(history, user_prompt, persona)

    await db.log_request(message.from_user.id, "ai_chat")

    # update rolling history (kept short to control token usage)
    history.append({"role": "user", "parts": [user_prompt]})
    history.append({"role": "model", "parts": [reply_text]})
    await state.update_data(history=history[-20:])

    needs_file = wants_file_output(user_prompt)

    if needs_file:
        async with ChatActionSender.upload_document(chat_id=message.chat.id, bot=bot):
            files = zip_service.extract_code_blocks(reply_text)
            if len(files) == 1:
                filename, content = next(iter(files.items()))
                file_bytes, fname = zip_service.build_single_file(filename, content)
            else:
                file_bytes, fname = zip_service.build_zip(files, "ai_project.zip")

            await message.answer_document(
                BufferedInputFile(file_bytes, filename=fname),
                caption="✅ Tayyor! Loyihangiz fayli tayyorlandi.",
            )
        # also send a short text summary
        short = reply_text[:800] + ("..." if len(reply_text) > 800 else "")
        await message.answer(f"📝 <b>Qisqacha izoh:</b>\n{short}", parse_mode="HTML")
    else:
        await _send_long_message(message, reply_text)


async def _send_long_message(message: Message, text: str, chunk_size: int = 4000):
    for i in range(0, len(text), chunk_size):
        await message.answer(text[i : i + chunk_size],)


# ==================================================================== #
# VISION -> IMAGE GENERATION
# ==================================================================== #
@router.message(F.text == BTN_VISION)
async def start_vision(message: Message, state: FSMContext):
    await state.set_state(VisionStates.waiting_prompt)
    await message.answer(
        "🖼 Yaratmoqchi bo'lgan rasmingizni tasvirlab bering (masalan: 'cyberpunk shaharda uchayotgan mashina').",
        reply_markup=cancel_kb(),
    )


@router.message(StateFilter(VisionStates.waiting_prompt), F.text, ~F.text.startswith("/"))
async def handle_image_prompt(message: Message, state: FSMContext, bot: Bot):
    if await _is_user_banned(message.from_user.id):
        await message.answer("🚫 Siz botdan foydalanishdan bloklangansiz.")
        return

    prompt = message.text

    await message.answer("⏳ Rasm yaratilmoqda, kuting...")
    async with ChatActionSender.upload_photo(chat_id=message.chat.id, bot=bot):
        success, result = await openrouter_service.generate_image(prompt)

    await db.log_request(message.from_user.id, "image_generation")
    await state.clear()
    
    if success:
        await message.answer_photo(
            BufferedInputFile(result, filename="generated.jpg"),
            caption="🎨 Sizning rasmingiz tayyor!"
        )
    else:
        await message.answer(result)
        
    await message.answer("Yana rasm yaratishingiz mumkin, yoki menyudan boshqa bo'limni tanlang.", reply_markup=main_menu_kb())


# ==================================================================== #
# YOUTUBE HUB
# ==================================================================== #
@router.message(F.text == BTN_YOUTUBE)
async def open_youtube_hub(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🌐 <b>YouTube Hub</b>\n\nKerakli bo'limni tanlang:",
        reply_markup=youtube_hub_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data == CB_YT_SEARCH)
async def yt_ask_video_query(callback: CallbackQuery, state: FSMContext):
    await state.set_state(YouTubeStates.waiting_video_query)
    await callback.message.answer(
        "🔍 Video nomi yoki kalit so'zlarni yozing (masalan: <i>lofi hip hop mix</i>).",
        reply_markup=cancel_kb(),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == CB_YT_AUDIO)
async def yt_ask_audio_query(callback: CallbackQuery, state: FSMContext):
    await state.set_state(YouTubeStates.waiting_audio_query)
    await callback.message.answer(
        "🎵 Yuklab olinadigan qo'shiq/audio nomini yozing.",
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.callback_query(F.data == CB_YT_SUMMARY)
async def yt_ask_summary_url(callback: CallbackQuery, state: FSMContext):
    await state.set_state(YouTubeStates.waiting_summary_url)
    await callback.message.answer(
        "📝 Konspekt/summary tayyorlash uchun YouTube video havolasini (URL) yuboring.",
        reply_markup=cancel_kb(),
    )
    await callback.answer()


@router.message(StateFilter(YouTubeStates.waiting_video_query), F.text, ~F.text.startswith("/"))
async def yt_do_video_search(message: Message, state: FSMContext, bot: Bot):
    if await _is_user_banned(message.from_user.id):
        await message.answer("🚫 Siz botdan foydalanishdan bloklangansiz.")
        return

    query = message.text
    await message.answer("⏳ Qidirilmoqda va yuklanmoqda, biroz kuting...")

    async with ChatActionSender.upload_video(chat_id=message.chat.id, bot=bot):
        result = await youtube_service.search_and_download_video(query)

    if not result.success:
        await message.answer(f"❌ {result.error}")
    else:
        try:
            await message.answer_video(
                FSInputFile(result.file_path),
                caption=f"🎬 {result.title}",
            )
        except TelegramBadRequest as e:
            await message.answer(f"❌ Videoni yuborishda xatolik: {e}")
        finally:
            _safe_remove(result.file_path)

    await db.log_request(message.from_user.id, "youtube_video")
    await state.clear()
    await message.answer("Bosh menyu:", reply_markup=main_menu_kb())


@router.message(StateFilter(YouTubeStates.waiting_audio_query), F.text, ~F.text.startswith("/"))
async def yt_do_audio_search(message: Message, state: FSMContext, bot: Bot):
    if await _is_user_banned(message.from_user.id):
        await message.answer("🚫 Siz botdan foydalanishdan bloklangansiz.")
        return

    query = message.text
    await message.answer("⏳ Audio qidirilmoqda va MP3'ga o'girilmoqda...")

    async with ChatActionSender.record_voice(chat_id=message.chat.id, bot=bot):
        result = await youtube_service.search_and_download_audio(query)

    if not result.success:
        await message.answer(f"❌ {result.error}")
    else:
        try:
            await message.answer_audio(
                FSInputFile(result.file_path),
                title=result.title,
                caption=f"🎵 {result.title}",
            )
        except TelegramBadRequest as e:
            await message.answer(f"❌ Audioni yuborishda xatolik: {e}")
        finally:
            _safe_remove(result.file_path)

    await db.log_request(message.from_user.id, "youtube_audio")
    await state.clear()
    await message.answer("Bosh menyu:", reply_markup=main_menu_kb())


@router.message(StateFilter(YouTubeStates.waiting_summary_url), F.text, ~F.text.startswith("/"))
async def yt_do_summary(message: Message, state: FSMContext, bot: Bot):
    if await _is_user_banned(message.from_user.id):
        await message.answer("🚫 Siz botdan foydalanishdan bloklangansiz.")
        return

    url = message.text.strip()
    if "youtu" not in url:
        await message.answer("⚠️ Iltimos, to'g'ri YouTube havolasini yuboring.")
        return

    await message.answer("⏳ Transkript olinmoqda va AI konspekt tayyorlanmoqda...")

    async with ChatActionSender.typing(chat_id=message.chat.id, bot=bot):
        transcript_result = await youtube_service.get_transcript(url)
        if not transcript_result.success:
            await message.answer(f"❌ {transcript_result.error}")
            await state.clear()
            await message.answer("Bosh menyu:", reply_markup=main_menu_kb())
            return

        transcript = transcript_result.extra.get("transcript", "")
        summary = await openrouter_service.summarize_transcript(transcript, transcript_result.title or "Video")

    await db.log_request(message.from_user.id, "youtube_summary")
    await state.clear()
    await _send_long_message(message, f"📝 <b>{transcript_result.title}</b>\n\n{summary}".replace("<b>", "").replace("</b>", ""))
    await message.answer("Bosh menyu:", reply_markup=main_menu_kb())


def _safe_remove(path: str | None):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        logger.warning("Could not remove temp file: %s", path)


# ==================================================================== #
# VOICE MODIFIER (OVOZNI O'ZGARTIRISH)
# ==================================================================== #
@router.message(F.text == BTN_TTS)
async def start_voice_modifier(message: Message, state: FSMContext):
    await state.set_state(VoiceModifierStates.waiting_voice_style)
    await message.answer(
        "🎙 <b>Ovoz yozish</b>\n\nAvval ovoz turini tanlang:",
        reply_markup=voice_style_kb(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith(CB_VOICE_PREFIX))
async def voice_modifier_select_style(callback: CallbackQuery, state: FSMContext):
    voice_key = callback.data.removeprefix(CB_VOICE_PREFIX)
    if voice_key not in VOICE_STYLES:
        await callback.answer("Noma'lum ovoz turi", show_alert=True)
        return
    await state.update_data(voice_style=voice_key)
    await state.set_state(VoiceModifierStates.waiting_voice)
    await callback.message.answer(
        f"✅ Ovoz tanlandi: {VOICE_STYLES[voice_key]}\n\n"
        "Endi menga <b>ovozli xabar (voice)</b> yuboring:",
        reply_markup=cancel_kb(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(StateFilter(VoiceModifierStates.waiting_voice), F.voice)
async def voice_modifier_process(message: Message, state: FSMContext, bot: Bot):
    if await _is_user_banned(message.from_user.id):
        await message.answer("🚫 Siz botdan foydalanishdan bloklangansiz.")
        return

    data = await state.get_data()
    voice_style = data.get("voice_style", "normal")
    
    if message.voice.duration > 300:
        await message.answer("❌ Ovozli xabar juda uzun (maksimum 5 daqiqa).")
        return

    await message.answer("⏳ Ovoz o'zgartirilmoqda, kuting...")
    
    import uuid
    temp_id = uuid.uuid4().hex[:8]
    input_ogg = os.path.join(settings.DOWNLOAD_DIR, f"input_voice_{temp_id}.ogg")
    
    try:
        # Download the voice message
        await bot.download(message.voice.file_id, destination=input_ogg)
        
        async with ChatActionSender.record_voice(chat_id=message.chat.id, bot=bot):
            success, result = await voice_modifier_service.modify_voice(input_ogg, voice_style)

        if not success:
            await message.answer(f"❌ {result}")
        else:
            try:
                await message.answer_voice(
                    FSInputFile(result),
                    caption=f"🎙 {VOICE_STYLES.get(voice_style, 'Normal')} ovoziga o'zgartirildi",
                )
            except TelegramBadRequest as e:
                await message.answer(f"❌ Ovozni yuborishda xatolik: {e}")
            finally:
                _safe_remove(result)
    except Exception as e:
        logger.exception("Voice download failed")
        await message.answer(f"❌ Xatolik yuz berdi: {e}")
    finally:
        _safe_remove(input_ogg)

    await db.log_request(message.from_user.id, "voice_modifier")
    await state.clear()
    await message.answer("Bosh menyu:", reply_markup=main_menu_kb())


@router.message(StateFilter(VoiceModifierStates.waiting_voice))
async def voice_modifier_wrong_type(message: Message):
    await message.answer("Iltimos, menga matn emas, <b>ovozli xabar (voice)</b> yuboring.", parse_mode="HTML")


# ==================================================================== #
# ADMIN PANEL
# ==================================================================== #
def _is_admin(user_id: int) -> bool:
    return user_id == settings.ADMIN_ID


@router.message(Command("stat"))
async def admin_stat(message: Message):
    if not _is_admin(message.from_user.id):
        return
    stats = await db.get_stats()
    text = (
        "📊 <b>Bot statistikasi</b>\n\n"
        f"👥 Jami foydalanuvchilar: {stats['total_users']}\n"
        f"🟢 Bugun faol: {stats['active_today']}\n"
        f"🤖 Jami AI so'rovlar: {stats['total_requests']}\n"
        f"🚫 Bloklangan foydalanuvchilar: {stats['banned_users']}\n"
        f"💾 DB holati: {stats['db_health']}"
    )
    await message.answer(text, parse_mode="HTML")


@router.message(Command("post"))
async def admin_post_start(message: Message, state: FSMContext):
    if not _is_admin(message.from_user.id):
        return
    await state.set_state(AdminStates.waiting_broadcast)
    await message.answer(
        "📢 Broadcast rejimi. Endi barcha foydalanuvchilarga yubormoqchi bo'lgan "
        "xabaringizni yuboring (matn, rasm, video — captionlar bilan). "
        f"Bekor qilish: {CANCEL_TEXT}"
    )


@router.message(StateFilter(AdminStates.waiting_broadcast))
async def admin_post_broadcast(message: Message, state: FSMContext, bot: Bot):
    if not _is_admin(message.from_user.id):
        return
    await state.clear()

    user_ids = await db.get_all_user_ids()
    sent, failed = 0, 0

    status_msg = await message.answer(f"📤 Yuborilmoqda... (0/{len(user_ids)})")

    for idx, uid in enumerate(user_ids, start=1):
        try:
            await message.copy_to(chat_id=uid)
            sent += 1
        except TelegramForbiddenError:
            failed += 1
        except Exception as e:
            logger.warning("Broadcast failed for %s: %s", uid, e)
            failed += 1

        if idx % 25 == 0:
            try:
                await status_msg.edit_text(f"📤 Yuborilmoqda... ({idx}/{len(user_ids)})")
            except TelegramBadRequest:
                pass

    await message.answer(f"✅ Broadcast tugadi.\n📨 Yuborildi: {sent}\n❌ Yetkazilmadi: {failed}")


@router.message(Command("ban"))
async def admin_ban(message: Message):
    if not _is_admin(message.from_user.id):
        return
    args = message.text.split(maxsplit=1)
    if len(args) < 2 or not args[1].strip().isdigit():
        await message.answer("Foydalanish: /ban <user_id>")
        return
    target_id = int(args[1].strip())
    await db.ban_user(target_id)
    await message.answer(f"🚫 Foydalanuvchi {target_id} bloklandi.")


@router.message(Command("unban"))
async def admin_unban(message: Message):
    if not _is_admin(message.from_user.id):
        return
    args = message.text.split(maxsplit=1)
    if len(args) < 2 or not args[1].strip().isdigit():
        await message.answer("Foydalanish: /unban <user_id>")
        return
    target_id = int(args[1].strip())
    await db.unban_user(target_id)
    await message.answer(f"✅ Foydalanuvchi {target_id} blokdan chiqarildi.")


# ==================================================================== #
# FALLBACK
# ==================================================================== #
@router.message(F.text == BTN_STATS)
async def user_stats_shortcut(message: Message):
    user = await db.get_user(message.from_user.id)
    if user is None:
        await message.answer("Iltimos, /start bosing.")
        return
    await message.answer(f"📊 Siz jami {user['total_requests']} ta so'rov yubordingiz.")


@router.message()
async def fallback_handler(message: Message):
    await message.answer(
        "🤔 Tushunmadim. Iltimos, quyidagi menyudan foydalaning:",
        reply_markup=main_menu_kb(),
    )
