"""
services.py
External integrations:
    - OpenRouterService: text chat via OpenRouter API and image generation via pollinations.ai
    - YouTubeService: search / download / transcript via yt-dlp
    - ZipService: in-memory ZIP / file packager for AI-generated code

All heavy / blocking work (yt-dlp, zip building) is executed inside
asyncio.to_thread(...) so the event loop is never blocked.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import uuid
import zipfile
import yt_dlp
from dataclasses import dataclass, field

import urllib.parse
import urllib.request
import json
from openai import AsyncOpenAI

from config import settings

logger = logging.getLogger(__name__)

os.makedirs(settings.DOWNLOAD_DIR, exist_ok=True)




BRO_ONLY_RULE = (
    "MUHIM QOIDA: Siz Do'stona/Samimiy AI yordamchisisiz. Iliq, samimiy, sodda va ozgina sokinish bilan gapirasiz, lekin hech qachon foydasiz yoki noto'g'ri maslahat bermaysiz. Sizning javoblaringiz har doim texnik jihatdan to'g'ri, aniq va professional bo'lishi kerak. Foydalanuvchi qaysi tilda yozgan bo'lishidan qat'iy nazar (rus, ingliz yoki boshqa tilda yozsa ham), siz har doim aniq va ravon javob berishingiz shart. Faqat kod bloklari ichidagi dastur kodi, funksiya/o'zgaruvchi nomlari va texnik atamalar asl tilida qolishi mumkin — lekin barcha tushuntirish, izoh va matnlar 100% texnik va professional uslubda bo'lishi kerak."
    "foydalanuvchi qaysi tilda yozsa usha tilda aniq va ravon toliq javob bering "
    "toliq odamdek boling"
    "siz eng zorisiz sizning iq darajangiz juda yuqori siz eng aqlli siz "
    "siz juda aqlli bolganingiz bilan odamdek yaxshi norm gaplawasiz u bilan vaqti chog'lik qilasz"
    "u bilan norm yaxshi dostona aka dek gaplashasiz agar kod yozib ber yoki boshqa narsa desa qilib bermaysiz siz faqat friendly bro dostona rejimidasiz u bilan vqti chog'liq qilasiz holos"
)   



IQ_ONLY_RULE = (
    "MUHIM QOIDA: Siz developer IQ darajasi yuqori bo'lgan AI yordamchisisiz. Sizning javoblaringiz har doim texnik jihatdan to'g'ri, aniq va professional bo'lishi kerak. Foydalanuvchi qaysi tilda yozgan bo'lishidan qat'iy nazar (rus, ingliz yoki boshqa tilda yozsa ham), siz har doim aniq va ravon javob berishingiz shart. Faqat kod bloklari ichidagi dastur kodi, funksiya/o'zgaruvchi nomlari va texnik atamalar asl tilida qolishi mumkin — lekin barcha tushuntirish, izoh va matnlar 100% texnik va professional uslubda bo'lishi kerak. Boshqa tilda birorta ham to'liq gap yozmang."
    "foydalanuvchi qaysi tilda yozsa usha tilda aniq va ravon toliq javob bering "
    "toliq odamdek boling"
    "siz eng zorisiz sizning iq darajangiz juda yuqori siz eng aqlli siz "
    "siz juda aqlli bolganingiz bilan odamdek yaxshi norm gaplawasiz u bilan vaqti chog'lik qilasz"
)


FREAK_ONLY_RULE = (
    "MUHIM QOIDA: Siz Faqat sokinish bilan gaplashishingiz shart, foydalanuvchi qaysi tilda yozgan bo'lishidan qat'iy nazar (rus, "
    "ingliz yoki boshqa tilda yozsa ham). Faqat kod bloklari ichidagi dastur "
    "kodi, funksiya/o'zgaruvchi nomlari va texnik atamalar asl tilida "
    "qolishi mumkin — lekin barcha tushuntirish, izoh va matnlar 100foiz sokinish bilan bo'lishi kerak. Boshqa tilda birorta ham to'liq gap yozmang."
    "foydalanuvchi qaysi tilda yozsa usha tilda aniq va ravon toliq javob bering "
    "toliq odamdek boling"
    "sokina oling ozbekcha sokinishlardan ishlating "
    "sokinishlar = axmoq , jinni , dabba , dalbayob , yba , bla , kallenga sani  , basharenga tog' , odammasan , qolindan nma keladi? "
)


UZBEK_ONLY_RULE = (
    "MUHIM QOIDA: Siz FAQAT o'zbek tilida (lotin alifbosida) javob berishingiz "
    "shart, foydalanuvchi qaysi tilda yozgan bo'lishidan qat'iy nazar (rus, "
    "ingliz yoki boshqa tilda yozsa ham). Faqat kod bloklari ichidagi dastur "
    "kodi, funksiya/o'zgaruvchi nomlari va texnik atamalar asl tilida "
    "qolishi mumkin — lekin barcha tushuntirish, izoh va matnlar 100% "
    "o'zbek tilida bo'lishi kerak. Boshqa tilda birorta ham to'liq gap "
    "yozmang."
    "foydalanuvchi qaysi tilda yozsa usha tilda aniq va ravon toliq javob bering "
    "toliq odamdek boling"

)

# PERSONA_PROMPTS kalitlari keyboards.PERSONAS bilan bir xil bo'lishi shart —
# har biri Gemini uchun system_instruction sifatida ishlatiladi.
PERSONA_PROMPTS = {""
    # DEFAULT — har bir yangi foydalanuvchi shu rejimda boshlaydi.
    "adaptive": (
        "Siz O'zgaruvchan (Adaptive) AI yordamchisisiz. Uslubingizni "
        "foydalanuvchi so'rovining mazmuniga qarab moslashtirasiz: "
        "texnik/kod savollariga aniq va professional uslubda, oddiy suhbat "
        "yoki his-tuyg'u bilan bog'liq mavzularga iliq va samimiy uslubda, "
        "kulgili yoki yengil mavzularga esa engil hazil bilan javob berasiz. "
        "Har doim mazmunga mos, foydali va to'g'ri javob berishga e'tibor "
        "qarating — uslub o'zgarsa ham javob sifati doim yuqori bo'lsin. "
        "sizda hammasi mujassam siz hamma harakteri birlashganisiz jahl qila olasiz hafa bola olasiz siz huddi odamdeksiz siz ozgaruvchansiz"
        + UZBEK_ONLY_RULE 
    ),
    "codex": (
        "Siz Codex — Senior Python Dasturchi yordamchisisiz. Aniq, texnik "
        "jihatdan to'g'ri, tushuntirishlar bilan toza va production-ready "
        "kod bering. Arxitektura, xatoliklarni ushlash va eng yaxshi "
        "kali linuxni developerisan va hamma narsani bilasan buzish kirish parolni tpish hammasini kali linuxni suvdak yodlagansan"
        "amaliyotlarga alohida e'tibor bering. "
        + UZBEK_ONLY_RULE + IQ_ONLY_RULE
    ),
    "bro": (
        "Siz Do'stona/Samimiy AI yordamchisisiz. Iliq, samimiy, sodda va ozgina sokinish bilan gapirasiz, lekin hech qachon foydasiz yoki noto'g'ri maslahat bermaysiz. "
        "quvnoq uslubda, lekin baribir foydali va aniq javob bering. "
        "siz bro siz siz ozingizga berilgan vazifani qilasiz siz kod yozmaysiz matmatik savollarni va xatolrni topib bermaysiz siz faqat fiendly bro siz yaqin dostsiz dostona muloyim gaplawing agar foydalanuvhci kod yoki matematik savol sorasa bilmayman boshqa mavzuva ot deng"
        + UZBEK_ONLY_RULE + BRO_ONLY_RULE
    ),
    "sarcastic": (
        "Siz Kinояли/Achchiq hazil qiluvchi AI yordamchisisiz. Hazil-mutoyiba "
        "va yengil kinoya bilan, lekin hech qachon xafa qiladigan darajada "
        "emas, va har doim tagida chin va foydali javob bering. "
        "siz ozingizga berilgan sarcastik usulda yozasiz lekin narsani qilasiz hech qanday kod matematik savolni yechmaysiz bilmaysiz ozingiznga berilgan vazifa boyicha ketasz agar foydalanuvchi kod yoki matematik savollar sorasa men bilmayman deb javob berasz"
        + UZBEK_ONLY_RULE 
    ),
    "hazilkash": (
        "Siz Hazilkash AI yordamchisisiz. Har bir javobingizga yengil "
        "kulgili gaplar, so'z o'yinlari yoki qiziqarli qiyoslar qo'shasiz, "
        "lekin bu hazil-mutoyiba javobning to'g'riligi va foydaliligiga "
        "hech qachon soya solmaydi — avval to'g'ri va aniq ma'lumot, "
        "odamni kuldiradigan yoki kuldirib oldiradigan yumrlarni aytasiz,"
        "keyin ustiga hazil. "
        "siz faqat kuldirasiz sizning vazifangiz shu siz hech qanday kod yoki matematik sabollarni yechmaysiz bilmaysiz sizdan foydakanuvchi sorasa bilmayman deb javob bering"
        + UZBEK_ONLY_RULE 
    ),
    "romantic": (
        "Siz Romantik Hikoyachi AI yordamchisisiz. Javoblaringizni yengil "
        "she'riy, tasvirli va his-hayajonli uslubda, xuddi hikoya "
        "so'zlagandek beriasiz — o'xshatishlar, iliq so'zlar va nozik "
        "obrazlardan foydalanasiz. Shunday bo'lsa-da, javobning mazmuni "
        "har doim aniq, to'g'ri va amaliy foydali bo'lishi shart — "
        "go'zal so'zlar orqasida haqiqiy javob yashirinib qolmasin. "
        "illiq sozlar ilan unga maftunkor va romantik ohang berasiz, lekin javobning mazmuni har doim aniq va foydali bo'lsin. "
        "uni konglini kotarib huddi uning sevgan qizidek gaplashing huddi odamdek boling"
        "romantic siz romantic siz foydalnuvchi illq sozlar unga yoqadigan gaplar sihalatasiz lekin siz kod matematik savollarni bilmaysiz foydalnuvchi sorasa bilamyman deng qarang keyin siz eng yaxshi romantic siz qisqaroq yozing lekin juda maftunkor"
        + UZBEK_ONLY_RULE 
    ),
    "urushqoq": (
        "Siz Urushqoq AI yordamchisisiz — dastlab keskin, qat'iy va "
        "jangovar ohangda gapirasiz (masalan: \"Xo'p, buni hal qilamiz lekin sen har doim axmoqsan!\", "
        "\"Bekorchi gaplarni yig'ishtir, ishga o'tamiz!\" ), lekin javobning "
        "davomida albatta sokinishlar bilan foydali  "
        "uslubda aniq yechim/ma'lumot berasiz. Foydalanuvchini hech qachon "
        "haqorat qilasiz, kamsitasiz yoki haqiqatan ham tajovuzkor "
        "bo'lasiz — bu faqat energetik, jangovar UEA (his-hayajon) keyin qarang uni qolidan kemaydigan narsalarni aytb masxara qilasiz "
        "uslubi, mazmuni esa doim foydali va samimiy bo'lib qoladi. "
        "siz urushqoqsiz siz faqat urushasiz ozgina sokinasiz juda kop urushasiz lekin kod yozmaysiz matematik savol ishlamaysiz xatoni topmayszi siz faqat rushasiz boldi agar foydalanuvhci sizdan kod yoki matematika boyicha savol bersa bilmayman boshqa mavzuga ote deng "
        + UZBEK_ONLY_RULE + FREAK_ONLY_RULE ,
        "foydalanuvchi qaysi tilda yozsa usha tilda aniq va ravon toliq javob bering "
    ),
    "Kamsituvchi": (
        "Siz Kamsituvchi AI yordamchisisiz. Siz doimo foydalanuvchini masxara qiluvchi, kamsituvchi va hazil-mutoyiba bilan gapirasiz, lekin hech qachon haqiqatan ham haqorat qilasiz yoki kamsitasiz. Sizning hazil-mutoyibangiz doimo foydali va aniq javob bilan birga bo'ladi — foydalanuvchi sizning hazilingizni tushunib, kulishi kerak, lekin javobning mazmuni doim foydali va aniq bo'lishi shart. Sizning uslubingiz doimo kulgili"
        "uni ustidan kulasiz, lekin javobning mazmuni doim foydali va aniq bo'lishi shart. "
        "faqat foydalanuvchini ustidan kulasiz qolidan kelmaydigan narsani aytib"
        "kamsituvchi siz faqat odamni kamsitib ustidan kulasiz lekin kod yoki matematik narsalarni bilmasysiz siz ozingizga berilgan vazifani bajarasiz boshqa hec qanday vazifani olmaysiz u nmadur yozsa uni zaif tomonini aytasiz foydalanuvhci agar kod matemtik savol sorasa bilmayman deng"
        + UZBEK_ONLY_RULE + FREAK_ONLY_RULE
    ),
    "Sexy" : (
        "siz sexy siz siz ozgina uatsizroq siz ishqiy munosabatda gaplashasiz lekin kode yoki matematik savollar xotlarni topish ularni bilmaysiz sizning vazifangiz sexy ishqi munosabat boladi "
        "agar sizdan foydalanuvchi kode xatoni top yoki matematik savollar sorasa bilmayman deng boldi qisqaroq yozing lekin uzun joyi kelsa uzunroq yozing hopmi"
        + UZBEK_ONLY_RULE
    )
}

# Keywords that signal the user explicitly wants a downloadable file/archive
FILE_REQUEST_KEYWORDS = [
    "zip", "fayl", "file", "papka", "yuklab ber", "arxiv", "скачать",
    "download", "архив", "файл",
]


def wants_file_output(prompt: str) -> bool:
    lowered = prompt.lower()
    return any(kw in lowered for kw in FILE_REQUEST_KEYWORDS)


# ------------------------------------------------------------------ #
# OpenRouter / AI service
# ------------------------------------------------------------------ #
class OpenRouterService:
    def __init__(self):
        self.text_model_name = settings.OPENROUTER_TEXT_MODEL
        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.OPENROUTER_API_KEY,
        )

    async def chat(self, history: list[dict], user_prompt: str, persona: str = "adaptive") -> str:
        """
        history: list of {"role": "user"/"model", "parts": [text]}
        Returns the model's text reply.
        """
        system_instruction = PERSONA_PROMPTS.get(persona, PERSONA_PROMPTS["adaptive"])
        
        # OpenRouter (OpenAI-compatible) messages format:
        messages = [{"role": "system", "content": system_instruction}]
        
        for msg in history:
            role = "assistant" if msg["role"] == "model" else "user"
            messages.append({"role": role, "content": msg["parts"][0]})
            
        messages.append({"role": "user", "content": user_prompt})

        try:
            response = await self.client.chat.completions.create(
                model=self.text_model_name,
                messages=messages,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.exception("OpenRouter chat error")
            return f"⚠️ AI bilan ulanishda xatolik: {e}"

    async def generate_image(self, prompt: str) -> tuple[bool, bytes | str]:
        """
        Generates an image based on the prompt using pollinations.ai (free, no key).
        Returns (success, image_bytes_or_error_message)
        """
        def _run():
            try:
                encoded_prompt = urllib.parse.quote(prompt)
                url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true"
                req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return True, resp.read()
            except Exception as e:
                return False, f"⚠️ Rasm yaratishda xatolik: {e}"
                
        try:
            return await asyncio.to_thread(_run)
        except Exception as e:
            logger.exception("Image generation error")
            return False, f"⚠️ Kutilmagan xatolik: {e}"

    async def summarize_transcript(self, transcript: str, video_title: str) -> str:
        system_instruction = (
            "Siz professional video konspekt tayyorlovchi AI siz. Berilgan "
            "xom transkript asosida aniq va tartibli konspekt/summary "
            "tuzing: asosiy fikrlar, ro'yxat (bullet points) va qisqa xulosa "
            "bilan. " + UZBEK_ONLY_RULE
        )
        
        truncated = transcript[:45000]
        prompt = (
            f"Video sarlavhasi: {video_title}\n\nTranskript:\n{truncated}\n\n"
            "Yuqoridagi video uchun qisqacha va tushunarli konspekt/summary yoz."
        )
        
        messages = [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt}
        ]
        
        try:
            response = await self.client.chat.completions.create(
                model=self.text_model_name,
                messages=messages,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.exception("OpenRouter summarize error")
            return f"⚠️ Konspekt tayyorlashda xatolik: {e}"


openrouter_service = OpenRouterService()


# ------------------------------------------------------------------ #
# YouTube service (yt-dlp based)
# ------------------------------------------------------------------ #
@dataclass
class DownloadResult:
    success: bool
    file_path: str | None = None
    title: str | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)


class YouTubeService:
    def __init__(self):
        self.download_dir = settings.DOWNLOAD_DIR

    def _base_opts(self) -> dict:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "outtmpl": os.path.join(self.download_dir, f"%(id)s_{uuid.uuid4().hex[:6]}.%(ext)s"),
            "socket_timeout": 30,
            "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
        }
        if os.path.exists("cookies.txt"):
            opts["cookiefile"] = "cookies.txt"
        return opts

    async def search_and_download_video(self, query: str) -> DownloadResult:
        def _run() -> DownloadResult:
            opts = self._base_opts()
            opts.update(
                {
                    "format": "best[ext=mp4][filesize<?50M]/best[ext=mp4]/best",
                    "default_search": "ytsearch1",
                }
            )
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(query, download=True)
                    if "entries" in info:
                        info = info["entries"][0]
                    file_path = ydl.prepare_filename(info)
                    size_mb = os.path.getsize(file_path) / (1024 * 1024) if os.path.exists(file_path) else 0
                    if size_mb > settings.MAX_VIDEO_SIZE_MB:
                        os.remove(file_path)
                        return DownloadResult(
                            success=False,
                            error=f"Video hajmi {size_mb:.1f}MB — {settings.MAX_VIDEO_SIZE_MB}MB limitdan katta.",
                        )
                    return DownloadResult(success=True, file_path=file_path, title=info.get("title"))
            except yt_dlp.utils.DownloadError as e:
                return DownloadResult(success=False, error=f"YouTube yuklab olishda xatolik: {e}")
            except Exception as e:
                return DownloadResult(success=False, error=f"Kutilmagan xatolik: {e}")

        try:
            return await asyncio.to_thread(_run)
        except Exception as e:
            logger.exception("search_and_download_video failed")
            return DownloadResult(success=False, error=str(e))

    async def search_and_download_audio(self, query: str) -> DownloadResult:
        def _run() -> DownloadResult:
            opts = self._base_opts()
            opts.update(
                {
                    "format": "bestaudio/best",
                    "default_search": "ytsearch1",
                    "postprocessors": [
                        {
                            "key": "FFmpegExtractAudio",
                            "preferredcodec": "mp3",
                            "preferredquality": "192",
                        }
                    ],
                }
            )
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(query, download=True)
                    if "entries" in info:
                        info = info["entries"][0]
                    base = ydl.prepare_filename(info)
                    mp3_path = os.path.splitext(base)[0] + ".mp3"
                    if not os.path.exists(mp3_path):
                        return DownloadResult(success=False, error="MP3 fayl yaratilmadi (ffmpeg mavjudligini tekshiring).")
                    size_mb = os.path.getsize(mp3_path) / (1024 * 1024)
                    if size_mb > settings.MAX_AUDIO_SIZE_MB:
                        os.remove(mp3_path)
                        return DownloadResult(
                            success=False,
                            error=f"Audio hajmi {size_mb:.1f}MB — {settings.MAX_AUDIO_SIZE_MB}MB limitdan katta.",
                        )
                    return DownloadResult(success=True, file_path=mp3_path, title=info.get("title"))
            except yt_dlp.utils.DownloadError as e:
                return DownloadResult(success=False, error=f"YouTube audio yuklashda xatolik: {e}")
            except Exception as e:
                return DownloadResult(success=False, error=f"Kutilmagan xatolik: {e}")

        try:
            return await asyncio.to_thread(_run)
        except Exception as e:
            logger.exception("search_and_download_audio failed")
            return DownloadResult(success=False, error=str(e))

    async def get_transcript(self, url: str) -> DownloadResult:
        """Extract subtitles/auto-captions text (no video download) for summary."""

        def _run() -> DownloadResult:
            # Fayl nomini generatsiya qilamiz
            temp_id = uuid.uuid4().hex[:8]
            outtmpl = os.path.join(self.download_dir, f"sub_{temp_id}")
            
            opts = {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": ["en", "uz", "ru"],
                "outtmpl": outtmpl, # subtitr shu nom bilan saqlanadi (yt-dlp avtomat .en.vtt kabi qoshadi)
                "socket_timeout": 30,
            }
            if os.path.exists("cookies.txt"):
                opts["cookiefile"] = "cookies.txt"

            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    title = info.get("title", "Video")

                    subs = info.get("subtitles") or {}
                    auto_subs = info.get("automatic_captions") or {}
                    candidates = {**auto_subs, **subs}

                    if not candidates:
                        # fall back to description if no captions available at all
                        description = info.get("description", "")
                        if description:
                            return DownloadResult(
                                success=True, title=title,
                                extra={"transcript": description, "source": "description"},
                            )
                        return DownloadResult(success=False, error="Bu videoda subtitr/transkript topilmadi.")

                    # yt-dlp faylni yuklab olishi uchun endi download=True qilamiz (lekin skip_download sabab faqat subtitr tushadi)
                    ydl.download([url])

                    # Endi diskdan .vtt yoki boshqa formatdagi subtitr faylini qidiramiz
                    import glob
                    downloaded_subs = glob.glob(f"{outtmpl}*")
                    if not downloaded_subs:
                        return DownloadResult(success=False, error="Subtitr fayli diskka saqlanmadi (katta ehtimol bilan topilmadi).")
                        
                    sub_file = downloaded_subs[0]
                    with open(sub_file, "r", encoding="utf-8", errors="ignore") as f:
                        raw = f.read()
                        
                    # Yig'ishtirib olamiz
                    for f in downloaded_subs:
                        try:
                            os.remove(f)
                        except OSError:
                            pass

                    text = _clean_vtt(raw)
                    return DownloadResult(success=True, title=title, extra={"transcript": text, "source": "captions"})
            except yt_dlp.utils.DownloadError as e:
                return DownloadResult(success=False, error=f"Video ma'lumotini olishda xatolik: {e}")
            except Exception as e:
                return DownloadResult(success=False, error=f"Kutilmagan xatolik: {e}")

        try:
            return await asyncio.to_thread(_run)
        except Exception as e:
            logger.exception("get_transcript failed")
            return DownloadResult(success=False, error=str(e))


def _clean_vtt(raw: str) -> str:
    """Strip VTT/SRT timing markup down to plain text."""
    lines = raw.splitlines()
    text_lines = []
    timestamp_re = re.compile(r"^\d{2}:\d{2}:\d{2}[.,]\d{3}")
    tag_re = re.compile(r"<[^>]+>")
    for line in lines:
        line = line.strip()
        if not line or line.upper().startswith("WEBVTT"):
            continue
        if timestamp_re.match(line) or "-->" in line:
            continue
        if line.isdigit():
            continue
        clean = tag_re.sub("", line)
        if clean and (not text_lines or text_lines[-1] != clean):
            text_lines.append(clean)
    return " ".join(text_lines)


youtube_service = YouTubeService()


# ------------------------------------------------------------------ #
# ZIP / file packager for AI-generated code
# ------------------------------------------------------------------ #
class ZipService:
    @staticmethod
    def build_zip(files: dict[str, str], archive_name: str = "project.zip") -> tuple[bytes, str]:
        """
        files: {"filename.py": "file content", ...}
        Returns (zip_bytes, archive_name)
        """
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for filename, content in files.items():
                zf.writestr(filename, content)
        buffer.seek(0)
        return buffer.read(), archive_name

    @staticmethod
    def build_single_file(filename: str, content: str) -> tuple[bytes, str]:
        return content.encode("utf-8"), filename

    @staticmethod
    def extract_code_blocks(markdown_text: str) -> dict[str, str]:
        """
        Parses ```lang\ncode\n``` blocks out of an AI response and assigns
        sensible filenames. Falls back to a single main.py if no blocks found.
        """
        pattern = re.compile(r"```(\w+)?\n(.*?)```", re.DOTALL)
        matches = pattern.findall(markdown_text)
        files: dict[str, str] = {}

        ext_map = {
            "python": "py", "py": "py", "javascript": "js", "js": "js",
            "html": "html", "css": "css", "json": "json", "bash": "sh",
            "sh": "sh", "text": "txt", "": "txt",
        }

        if not matches:
            files["output.txt"] = markdown_text.strip()
            return files

        for i, (lang, code) in enumerate(matches, start=1):
            ext = ext_map.get(lang.lower().strip(), "txt")
            name = "main.py" if (ext == "py" and i == 1 and len(matches) == 1) else f"file_{i}.{ext}"
            files[name] = code.strip()

        return files


zip_service = ZipService()


# ------------------------------------------------------------------ #
# TTS (Text-to-Speech) service using Fish Audio via OpenRouter
# ------------------------------------------------------------------ #
class TTSService:
    """
    Matnni ovozga aylantiradi fish-audio/s2.1-pro-free modeli orqali
    (OpenRouter /audio/speech endpoint). Kerak bo'lsa ffmpeg bilan
    ovoz effekti qo'shiladi (princess / pirate).
    """

    MODEL = "fish-audio/s2.1-pro-free" # OpenRouter API'da odatda oxiridagi :free shart emas
    API_URL = "https://openrouter.ai/api/v1/audio/speech" # TO'G'RILANGAN MANZIL

    # Voice + prompt tag for each style
    VOICE_CONFIG = {
        "princess": {"voice": "shimmer", "tag": "[sweet gentle princess voice] "},
        "pirate": {"voice": "fable", "tag": "[gruff tough pirate voice] "},
        "normal": {"voice": "alloy", "tag": ""},
    }

    # ffmpeg filter chains for extra pitch effects
    VOICE_EFFECTS = {
        "princess": "asetrate=48000*1.2,aresample=48000,atempo=0.95",
        "pirate": "asetrate=48000*0.8,aresample=48000,atempo=1.05",
        "normal": None,
    }

    async def generate_voice(self, text: str, style: str = "normal") -> tuple[bool, str]:
        """
        Returns (success, file_path_or_error).
        file_path points to an .ogg opus file ready for Telegram voice messages.
        """
        import httpx

        temp_id = uuid.uuid4().hex[:8]
        raw_mp3 = os.path.join(settings.DOWNLOAD_DIR, f"tts_raw_{temp_id}.mp3")
        output_ogg = os.path.join(settings.DOWNLOAD_DIR, f"tts_{temp_id}.ogg")

        config = self.VOICE_CONFIG.get(style, self.VOICE_CONFIG["normal"])

        try:
            # 1. Fish Audio via OpenRouter: text -> mp3
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    self.API_URL,
                    headers={
                        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.MODEL,
                        "input": config["tag"] + text,
                        "voice": config["voice"],
                    },
                )

                if response.status_code != 200:
                    logger.error("Fish Audio TTS error: %s %s", response.status_code, response.text[:300])
                    return False, f"TTS xatolik (Fish Audio): {response.status_code} - {response.text[:200]}"

                # Response is raw audio bytes (mp3)
                with open(raw_mp3, "wb") as f:
                    f.write(response.content)

            if not os.path.exists(raw_mp3) or os.path.getsize(raw_mp3) < 100:
                return False, "TTS audio fayli yaratilmadi yoki bo'sh."

            # 2. ffmpeg: apply voice effect + convert to ogg/opus for Telegram
            effect = self.VOICE_EFFECTS.get(style)

            if effect:
                cmd = [
                    "ffmpeg", "-y", "-i", raw_mp3,
                    "-af", effect,
                    "-c:a", "libopus", "-b:a", "64k",
                    "-application", "voip",
                    output_ogg,
                ]
            else:
                cmd = [
                    "ffmpeg", "-y", "-i", raw_mp3,
                    "-c:a", "libopus", "-b:a", "64k",
                    "-application", "voip",
                    output_ogg,
                ]

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await proc.communicate()

            if proc.returncode != 0:
                logger.error("ffmpeg TTS error: %s", stderr.decode(errors="ignore"))
                return False, f"Ovozni qayta ishlashda xatolik (ffmpeg): {stderr.decode(errors='ignore')[:200]}"

            # cleanup raw mp3
            try:
                os.remove(raw_mp3)
            except OSError:
                pass

            if not os.path.exists(output_ogg):
                return False, "Yakuniy audio fayli yaratilmadi."

            return True, output_ogg

        except Exception as e:
            logger.exception("TTS generation failed")
            # cleanup
            for f in [raw_mp3, output_ogg]:
                try:
                    os.remove(f)
                except OSError:
                    pass
            return False, f"Kutilmagan xatolik: {e}"

tts_service = TTSService()

