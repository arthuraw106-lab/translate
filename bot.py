"""
Manga Translator - Telegram Bot Integration
Run alongside your existing bots or standalone.

Usage:
    python bot.py  # Starts the bot
"""
import os
import sys
import time
import logging
import zipfile
import io
import shutil
from pathlib import Path
import telebot
from telebot.types import Message

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))
from core import MangaTranslator

# ── Config ──────────────────────────────────────────────────────
BOT_TOKEN = os.environ.get("MANGA_BOT_TOKEN", "")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger("manga-bot")

bot = telebot.TeleBot(BOT_TOKEN)

# User language preferences
user_lang = {}  # chat_id -> target_lang
user_mode = {}  # chat_id -> "auto" or "fast"

DEFAULT_LANG = "persian"

TELEGRAM_MAX_LEN = 4096


def _split_long_text(text, max_len=TELEGRAM_MAX_LEN):
    """Split long text into chunks for Telegram's message limit."""
    chunks = []
    current = ""
    for line in text.split("\n"):
        if len(current) + len(line) + 1 > max_len:
            if current:
                chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return chunks


# ── Handlers ────────────────────────────────────────────────────

@bot.message_handler(commands=["start"])
def cmd_start(message: Message):
    welcome = (
        "🎌 **Manga Translator AI Bot**\n\n"
        "تصویر صفحه مانهوا / مانگا / وبهتون رو بفرست، ترجمه هر زبانی به فارسی (یا هر زبان دیگه) دریافت کن!\n\n"
        "دستورات:\n"
        "• `/lang [name]` — تنظیم زبان مقصد (مثال: `/lang english`, `/lang korean`)\n"
        "• `/mode auto` — ترجمه + نمایش روی تصویر\n"
        "• `/mode fast` — فقط متن ترجمه (سریع‌تر)\n"
        "• `/help` — راهنما\n\n"
        "📦 میتونی فایل ZIP هم بفرستی! ترجمه همه تصاویر داخلش رو تک‌تک به صورت متن دریافت کن\n\n"
        "فقط کافیه یه عکس بفرستی تا شروع کنم 🚀"
    )
    bot.reply_to(message, welcome, parse_mode="Markdown")


@bot.message_handler(commands=["help"])
def cmd_help(message: Message):
    help_text = (
        "📖 **راهنما**\n\n"
        "1️⃣ عکس صفحه مانهوا رو بفرست\n"
        "2️⃣ من پنل‌ها رو تشخیص می‌دم\n"
        "3️⃣ متن هر پنل رو با AI می‌خونم و ترجمه می‌کنم\n"
        "4️⃣ ترجمه رو روی تصویر می‌نویسم\n\n"
        "📦 **زیپ:** میتونی یه فایل ZIP شامل چندین صفحه بفرستی — تک‌تک ترجمه و به صورت متن می‌فرستم\n\n"
        "🌍 **زبان‌های پشتیبانی شده:**\n"
        "persian, english, korean, japanese, chinese, arabic, turkish,\n"
        "french, german, spanish, russian, hindi, urdu, indonesian,\n"
        "thai, vietnamese, italian, portuguese, dutch, polish\n\n"
        "⚙️ **تنظیمات:**\n"
        "• `/lang persian` — ترجمه به فارسی\n"
        "• `/mode fast` — فقط متن (بدون تصویر)\n"
        "• `/mode auto` — ترجمه روی تصویر"
    )
    bot.reply_to(message, help_text, parse_mode="Markdown")


@bot.message_handler(commands=["lang"])
def cmd_lang(message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        bot.reply_to(message,
                     f"🌍 زبان فعلی: `{user_lang.get(message.chat.id, DEFAULT_LANG)}`\n"
                     "برای تغییر: `/lang english` یا `/lang korean`",
                     parse_mode="Markdown")
        return

    lang = args[1].strip().lower()
    supported = MangaTranslator.SUPPORTED_LANGUAGES

    if lang not in supported:
        msg = f"❌ زبان `{lang}` پشتیبانی نمیشه.\n\nزبان‌های موجود:\n"
        langs_list = ", ".join(f"`{k}`" for k in supported.keys())
        msg += langs_list
        bot.reply_to(message, msg, parse_mode="Markdown")
        return

    user_lang[message.chat.id] = lang
    lang_name = {
        "persian": "فارسی", "english": "انگلیسی", "korean": "کره‌ای",
        "japanese": "ژاپنی", "chinese": "چینی", "arabic": "عربی",
        "turkish": "ترکی", "french": "فرانسوی", "german": "آلمانی",
        "spanish": "اسپانیایی", "russian": "روسی", "hindi": "هندی",
        "urdu": "اردو", "indonesian": "اندونزیایی", "thai": "تایلندی",
        "vietnamese": "ویتنامی", "italian": "ایتالیایی",
        "portuguese": "پرتغالی", "dutch": "هلندی", "polish": "لهستانی",
    }
    bot.reply_to(message, f"✅ زبان مقصد به **{lang_name.get(lang, lang)}** تغییر یافت!",
                 parse_mode="Markdown")


@bot.message_handler(commands=["mode"])
def cmd_mode(message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        current = user_mode.get(message.chat.id, "auto")
        bot.reply_to(message,
                     f"📋 حالت فعلی: `{current}`\n"
                     "`/mode auto` — ترجمه روی تصویر\n"
                     "`/mode fast` — فقط متن",
                     parse_mode="Markdown")
        return

    mode = args[1].strip().lower()
    if mode not in ("auto", "fast"):
        bot.reply_to(message, "❌ حالت باید `auto` یا `fast` باشه", parse_mode="Markdown")
        return

    user_mode[message.chat.id] = mode
    mode_desc = "ترجمه روی تصویر" if mode == "auto" else "فقط متن ترجمه"
    bot.reply_to(message, f"✅ حالت به **{mode_desc}** تغییر یافت!", parse_mode="Markdown")


@bot.message_handler(content_types=["photo"])
def handle_photo(message: Message):
    """Handle photo messages - translate the manga page."""
    chat_id = message.chat.id

    # Send initial status
    status_msg = bot.reply_to(message, "📥 دریافت تصویر...")

    try:
        # Download photo
        file_info = bot.get_file(message.photo[-1].file_id)
        downloaded = bot.download_file(file_info.file_path)

        # Save to temp file
        tmp_dir = Path("/tmp/manga_translations")
        tmp_dir.mkdir(exist_ok=True)
        input_path = tmp_dir / f"input_{chat_id}_{int(time.time())}.png"
        input_path.write_bytes(downloaded)

        # Get settings
        target_lang = user_lang.get(chat_id, DEFAULT_LANG)
        mode = user_mode.get(chat_id, "auto")

        # Update status
        bot.edit_message_text(f"🔍 تشخیص پنل‌ها و ترجمه به {target_lang}...",
                              chat_id, status_msg.message_id)

        # Translate
        translator = MangaTranslator(target_lang=target_lang)

        if mode == "fast":
            # Fast mode: text only
            result = translator.translate_page_fast(str(input_path))

            bot.delete_message(chat_id, status_msg.message_id)
            bot.reply_to(message, f"📝 **ترجمه ({target_lang}):**\n\n{result}",
                         parse_mode="Markdown")
        else:
            # Auto mode: render on image
            output_path = tmp_dir / f"result_{chat_id}_{int(time.time())}.png"
            translator.translate_page(str(input_path), output_path=str(output_path))

            bot.delete_message(chat_id, status_msg.message_id)

            # Send result
            with open(output_path, "rb") as f:
                caption = f"✅ ترجمه به {target_lang} انجام شد!"
                bot.send_photo(chat_id, f, caption=caption)

        # Cleanup
        input_path.unlink(missing_ok=True)

    except Exception as e:
        log.error(f"Translation failed for chat {chat_id}: {e}")
        try:
            bot.edit_message_text(f"❌ خطا: {str(e)[:200]}", chat_id, status_msg.message_id)
        except:
            bot.reply_to(message, f"❌ خطا در ترجمه: {str(e)[:200]}")


@bot.message_handler(content_types=["document"])
def handle_document(message: Message):
    """Handle document (image or ZIP file) messages."""
    doc = message.document
    file_name = doc.file_name or ""
    chat_id = message.chat.id

    # ── ZIP file ─────────────────────────────────────────
    if doc.mime_type == "application/zip" or file_name.endswith(".zip"):
        status_msg = bot.reply_to(message, "📦 دریافت زیپ... استخراج تصاویر")
        try:
            file_info = bot.get_file(doc.file_id)
            downloaded = bot.download_file(file_info.file_path)

            # Extract ZIP
            tmp_dir = Path("/tmp/manga_translations")
            tmp_dir.mkdir(exist_ok=True)

            extract_dir = tmp_dir / f"zip_{chat_id}_{int(time.time())}"
            extract_dir.mkdir(exist_ok=True)

            with zipfile.ZipFile(io.BytesIO(downloaded)) as zf:
                zf.extractall(str(extract_dir))

            # Find images
            image_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
            images = sorted(
                p for p in extract_dir.rglob("*")
                if p.suffix.lower() in image_exts
            )

            if not images:
                bot.edit_message_text("❌ هیچ تصویری تو زیپ پیدا نشد",
                                      chat_id, status_msg.message_id)
                return

            total = len(images)
            bot.edit_message_text(f"📦 {total} تصویر پیدا شد. شروع ترجمه...",
                                  chat_id, status_msg.message_id)

            target_lang = user_lang.get(chat_id, DEFAULT_LANG)
            translator = MangaTranslator(target_lang=target_lang)

            # Translate each image one by one
            all_results = []
            for idx, img_path in enumerate(images, 1):
                try:
                    bot.edit_message_text(
                        f"🔄 ترجمه تصویر {idx}/{total}...",
                        chat_id, status_msg.message_id
                    )
                    result = translator.translate_page_fast(str(img_path))
                    all_results.append(f"📄 **صفحه {idx}**\n{result}")
                except Exception as e:
                    all_results.append(f"📄 **صفحه {idx}**\n⚠️ خطا: {e}")

            bot.delete_message(chat_id, status_msg.message_id)

            # Combine all results
            full_text = "\n\n".join(all_results)

            # Split if too long and send as multiple messages
            chunks = _split_long_text(full_text)

            for i, chunk in enumerate(chunks):
                if len(chunks) > 1:
                    header = f"📝 **ترجمه ({target_lang}) — بخش {i+1}/{len(chunks)}**\n\n"
                    bot.send_message(chat_id, header + chunk, parse_mode="Markdown")
                else:
                    bot.send_message(chat_id, f"📝 **ترجمه ({target_lang}):**\n\n{chunk}",
                                     parse_mode="Markdown")

            # Cleanup
            shutil.rmtree(extract_dir, ignore_errors=True)

        except Exception as e:
            log.error(f"ZIP processing failed: {e}")
            try:
                bot.edit_message_text(f"❌ خطا در پردازش زیپ: {str(e)[:200]}",
                                      chat_id, status_msg.message_id)
            except:
                bot.reply_to(message, f"❌ خطا: {str(e)[:200]}")

        return

    # ── Single image ─────────────────────────────────────
    if doc.mime_type and doc.mime_type.startswith("image/"):
        chat_id = message.chat.id
        status_msg = bot.reply_to(message, "📥 دریافت تصویر...")

        try:
            file_info = bot.get_file(doc.file_id)
            downloaded = bot.download_file(file_info.file_path)

            tmp_dir = Path("/tmp/manga_translations")
            tmp_dir.mkdir(exist_ok=True)
            ext = Path(doc.file_name).suffix or ".png"
            input_path = tmp_dir / f"input_{chat_id}_{int(time.time())}{ext}"
            input_path.write_bytes(downloaded)

            target_lang = user_lang.get(chat_id, DEFAULT_LANG)
            mode = user_mode.get(chat_id, "auto")

            bot.edit_message_text(f"🔍 تشخیص پنل‌ها و ترجمه به {target_lang}...",
                                  chat_id, status_msg.message_id)

            translator = MangaTranslator(target_lang=target_lang)

            if mode == "fast":
                result = translator.translate_page_fast(str(input_path))
                bot.delete_message(chat_id, status_msg.message_id)
                bot.reply_to(message, f"📝 **ترجمه ({target_lang}):**\n\n{result}",
                             parse_mode="Markdown")
            else:
                output_path = tmp_dir / f"result_{chat_id}_{int(time.time())}.png"
                translator.translate_page(str(input_path), output_path=str(output_path))

                bot.delete_message(chat_id, status_msg.message_id)
                with open(output_path, "rb") as f:
                    caption = f"✅ ترجمه به {target_lang} انجام شد!"
                    bot.send_photo(chat_id, f, caption=caption)

            input_path.unlink(missing_ok=True)

        except Exception as e:
            log.error(f"Document translation failed for chat {chat_id}: {e}")
            try:
                bot.edit_message_text(f"❌ خطا: {str(e)[:200]}", chat_id, status_msg.message_id)
            except:
                bot.reply_to(message, f"❌ خطا در ترجمه: {str(e)[:200]}")
    else:
        bot.reply_to(message, "❌ فقط عکس (PNG, JPG, WEBP) یا فایل ZIP بفرستید")


# ── Main ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    log.info("🚀 Manga Translator Bot starting...")
    log.info(f"Bot token: {BOT_TOKEN[:10]}...{BOT_TOKEN[-5:]}")
    log.info("Bot polling...")
    bot.infinity_polling()