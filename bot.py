import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path

import yt_dlp
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = os.getenv("BOT_TOKEN")
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "49"))
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "video_bot"
DOWNLOAD_DIR.mkdir(exist_ok=True)
URL_RE = re.compile(r"https?://\S+", re.I)

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=os.getenv("LOG_LEVEL", "INFO"),
)
log = logging.getLogger("video-downloader")
# Avoid leaking the Telegram bot token through HTTP request URLs in Railway logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎬 Ku soo dhowow Somali Video Downloader!\n\n"
        "Ii soo dir link-ga video-ga. Waxaan isku dayayaa inaan kuu soo dejiyo "
        "tayada ugu sarreysa ee Telegram aqbalo.\n"
        "Amarro: /start /help /audio"
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Sida loo isticmaalo:\n"
        "1. Nuqul ka samee link-ga video-ga.\n"
        "2. Halkan iigu soo dir.\n"
        "3. Sug inta uu soo degayo.\n\n"
        "Waxaan adeegsadaa yt-dlp; helitaanka website kasta wuxuu ku xiran yahay "
        "taageerada yt-dlp iyo xeerarka website-ka. Ha soo dirin wax aadan xaq u lahayn."
    )


async def audio_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["audio_only"] = True
    await update.message.reply_text("🎵 Hadda ii soo dir link-ga; waxaan ka soo saaraya MP3.")


def download(url: str, audio_only: bool):
    opts = {
        "outtmpl": str(DOWNLOAD_DIR / "%(title).80s-%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
        "max_filesize": MAX_FILE_MB * 1024 * 1024,
        "socket_timeout": 25,
        "retries": 2,
        "fragment_retries": 2,
    }
    if audio_only:
        opts.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        })
    else:
        opts["format"] = (
            f"best[filesize<={MAX_FILE_MB}M][ext=mp4]/"
            f"best[height<=1080][filesize<={MAX_FILE_MB}M]/"
            f"best[filesize<={MAX_FILE_MB}M]/best"
        )
        opts["merge_output_format"] = "mp4"

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = Path(ydl.prepare_filename(info))
        if audio_only:
            filename = filename.with_suffix(".mp3")
        elif not filename.exists():
            candidates = list(DOWNLOAD_DIR.glob(f"*{info.get('id', '')}*"))
            if candidates:
                filename = candidates[0]
        return filename, info.get("title", "Downloaded media")


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    match = URL_RE.search(message.text or "")
    if not match:
        return
    url = match.group(0).rstrip(".,)")
    audio_only = context.user_data.pop("audio_only", False)
    status = await message.reply_text("⏳ Link-ga waan hubinayaa, sug fadlan...")
    try:
        await context.bot.send_chat_action(message.chat_id, ChatAction.TYPING)
        path, title = await asyncio.to_thread(download, url, audio_only)
        if not path.exists():
            raise RuntimeError("Faylka lama helin kadib soo dejinta.")
        size_mb = path.stat().st_size / (1024 * 1024)
        if size_mb > MAX_FILE_MB:
            raise RuntimeError(f"Faylku waa {size_mb:.1f} MB; xadka hadda waa {MAX_FILE_MB} MB.")
        await status.edit_text("📤 Soo dejintu way dhammaatay; Telegram ayaan kuu dirayaa...")
        with path.open("rb") as media:
            if audio_only:
                await message.reply_audio(audio=media, title=title[:64], read_timeout=180, write_timeout=180)
            else:
                await message.reply_video(video=media, caption=title[:900], read_timeout=180, write_timeout=180, supports_streaming=True)
        await status.delete()
    except Exception as exc:
        log.exception("Download failed")
        try:
            await status.edit_text(f"❌ Ma suuragelin: {str(exc)[:700]}\n\nHubi link-ga ama isku day mid kale.")
        except Exception:
            pass
    finally:
        for p in DOWNLOAD_DIR.glob("*"):
            try:
                if p.is_file():
                    p.unlink()
            except OSError:
                pass


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing. Add it in Railway Variables.")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("audio", audio_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))
    log.info("Somali Video Downloader bot is starting")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
