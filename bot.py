import asyncio
import json
import logging
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

TOKEN = os.getenv("BOT_TOKEN")
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "49"))
MAX_PLAYLIST_ITEMS = int(os.getenv("MAX_PLAYLIST_ITEMS", "10"))
ADMIN_IDS = {int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "video_bot"
DOWNLOAD_DIR.mkdir(exist_ok=True)
URL_RE = re.compile(r"https?://\S+", re.I)
STATS = {"users": set(), "downloads": 0, "audio": 0, "playlists": 0, "started": time.time()}
logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("video-downloader")
for name in ("httpx", "httpcore", "telegram"):
    logging.getLogger(name).setLevel(logging.WARNING)

TEXT = {
 "so": {
  "welcome":"🎬 Ku soo dhowow Somali Video Downloader!\nIi soo dir link-ga video ama playlist. /help — caawimaad\n/quality — tayada | /lang — luqadda",
  "help":"Ii soo dir link. Bot-ku wuxuu kuu soo bandhigayaa preview, kadib dooro Video ama MP3. Playlist: ilaa {n} muuqaal. /quality tayada, /lang luqadda, /audio MP3.",
  "preview":"🎞️ <b>{title}</b>\n⏱️ {duration}  •  🌐 {site}\n📦 {size}\nDooro waxa aad rabto:",
  "working":"⏳ Waan diyaarinayaa…","downloading":"⬇️ Soo dejinaya\n{bar} {pct}%\n⚡ {speed}  •  ⏱️ {eta}",
  "sending":"📤 Telegram ayaan kuu dirayaa…","failed":"❌ Soo dejintu way fashilantay: {error}","done":"✅ Waa la dhammeeyay.",
  "choose":"Dooro tayada video-ga:","lang":"Luqadda waa Soomaali.","too_many":"Playlist-ku wuxuu ka badan yahay xadka {n} video.",
  "admin":"📊 <b>Admin Dashboard</b>\n👥 Users: {users}\n📥 Video downloads: {downloads}\n🎵 MP3 downloads: {audio}\n📚 Playlists: {playlists}\n⏱️ Uptime: {uptime}",
  "not_admin":"⛔ Amarkan waxaa isticmaali kara admin-ka oo keliya.",
  "myid":"🆔 Telegram ID-gaagu waa: <code>{id}</code>\nKu dar Railway variable-ka ADMIN_IDS si aad u furto /admin.",
  "playlist":"📚 <b>{title}</b>\n🎬 {count} video(s)\nRiix si aad u soo dejiso playlist-ka.",
  "playlist_done":"✅ Playlist waa dhammaatay. Waxaa la diray {sent} video.",
  "skip_size":"⚠️ {name} waa ka weyn yahay xadka Telegram ({limit} MB), waa laga booday.",
  "quality_saved":"✅ Tayada waa la kaydiyey: <b>{quality}</b>\nWaxaad mar kasta ka beddeli kartaa /quality."
 },
 "en": {
  "welcome":"🎬 Welcome to Somali Video Downloader!\nSend a video or playlist link. /help\n/quality — quality | /lang — language",
  "help":"Send a link. Preview appears before you choose Video or MP3. Playlists: up to {n} items. /quality, /lang, /audio.",
  "preview":"🎞️ <b>{title}</b>\n⏱️ {duration}  •  🌐 {site}\n📦 {size}\nChoose an action:",
  "working":"⏳ Preparing…","downloading":"⬇️ Downloading\n{bar} {pct}%\n⚡ {speed}  •  ⏱️ {eta}",
  "sending":"📤 Sending to Telegram…","failed":"❌ Download failed: {error}","done":"✅ Finished.",
  "choose":"Choose video quality:","lang":"Language set to English.","too_many":"Playlist exceeds the {n}-video limit.",
  "admin":"📊 <b>Admin Dashboard</b>\n👥 Users: {users}\n📥 Video downloads: {downloads}\n🎵 MP3 downloads: {audio}\n📚 Playlists: {playlists}\n⏱️ Uptime: {uptime}",
  "not_admin":"⛔ Admin only.","myid":"🆔 Your Telegram ID: <code>{id}</code>\nAdd it to Railway variable ADMIN_IDS to enable /admin.",
  "playlist":"📚 <b>{title}</b>\n🎬 {count} videos\nTap to download the playlist.",
  "playlist_done":"✅ Playlist finished. Sent {sent} videos.",
  "skip_size":"⚠️ {name} exceeds Telegram's {limit} MB limit; skipped.",
  "quality_saved":"✅ Quality saved: <b>{quality}</b>\nChange it anytime with /quality."
 },
 "ar": {
  "welcome":"🎬 أهلاً بك في أداة تنزيل الفيديو!\nأرسل رابط فيديو أو قائمة تشغيل. /help",
  "help":"أرسل رابطاً، ثم اختر فيديو أو MP3. الحد الأقصى للقائمة {n}. /quality للجودة و/lang للغة.",
  "preview":"🎞️ <b>{title}</b>\n⏱️ {duration}  •  🌐 {site}\n📦 {size}\nاختر الإجراء:",
  "working":"⏳ جارٍ التحضير…","downloading":"⬇️ جارٍ التنزيل\n{bar} {pct}%\n⚡ {speed}  •  ⏱️ {eta}",
  "sending":"📤 جارٍ الإرسال إلى Telegram…","failed":"❌ فشل التنزيل: {error}","done":"✅ اكتمل.",
  "choose":"اختر جودة الفيديو:","lang":"تم ضبط اللغة إلى العربية.","too_many":"القائمة تتجاوز حد {n} فيديو.",
  "admin":"📊 <b>لوحة الإدارة</b>\n👥 المستخدمون: {users}\n📥 تنزيلات الفيديو: {downloads}\n🎵 تنزيلات MP3: {audio}\n📚 قوائم التشغيل: {playlists}\n⏱️ مدة التشغيل: {uptime}",
  "not_admin":"⛔ هذا الأمر للمسؤول فقط.","myid":"🆔 رقم Telegram الخاص بك: <code>{id}</code>\nأضفه إلى ADMIN_IDS في Railway لتفعيل /admin.",
  "playlist":"📚 <b>{title}</b>\n🎬 {count} فيديو\nاضغط لتنزيل القائمة.",
  "playlist_done":"✅ اكتملت القائمة. تم إرسال {sent} فيديو.",
  "skip_size":"⚠️ الملف {name} أكبر من حد Telegram ({limit} MB)، تم تخطيه.",
  "quality_saved":"✅ تم حفظ الجودة: <b>{quality}</b>."
 }
}

def tr(context, key, **kwargs):
    lang = context.user_data.get("lang", "so")
    template = TEXT.get(lang, TEXT["so"]).get(key, TEXT["so"].get(key, key))
    return template.format(**kwargs)

def fmt_duration(seconds):
    if not seconds: return "?"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def fmt_size(size):
    if not size: return "Cabbirka lama yaqaan"
    return f"{size / 1024 / 1024:.1f} MB" if size >= 1024 * 1024 else f"{size / 1024:.0f} KB"

def fmt_speed(value):
    if not value: return "—"
    return f"{value / 1024 / 1024:.1f} MB/s" if value >= 1024 * 1024 else f"{value / 1024:.0f} KB/s"

def base_opts():
    return {"quiet": True, "no_warnings": True, "noplaylist": False, "socket_timeout": 30,
            "retries": 3, "fragment_retries": 3, "restrictfilenames": True,
            "outtmpl": str(DOWNLOAD_DIR / "%(title).70s-%(id)s.%(ext)s"),
            "max_filesize": MAX_FILE_MB * 1024 * 1024, "ignoreerrors": False}

def extract_preview(url):
    opts = base_opts()
    opts.update({"skip_download": True, "extract_flat": False})
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)

def quality_keyboard(selected="auto"):
    options = [("🧠 Smart / Best", "auto"), ("💎 4K Ultra HD", "2160"),
               ("🔥 Full HD 1080p", "1080"), ("⭐ HD 720p", "720"),
               ("📱 480p", "480"), ("⚡ 360p", "360")]
    rows = [[InlineKeyboardButton(label + (" ✓" if selected == value else ""), callback_data=f"quality:{value}")]
            for label, value in options]
    return InlineKeyboardMarkup(rows)

def language_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🇸🇴 Soomaali", callback_data="lang:so"),
                                  InlineKeyboardButton("🇬🇧 English", callback_data="lang:en"),
                                  InlineKeyboardButton("🇸🇦 العربية", callback_data="lang:ar")]])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    STATS["users"].add(update.effective_user.id)
    welcome = (
        "╭━━━「 <b>SOMALI VIDEO DOWNLOADER</b> 」━━━╮\n"
        "│ 👋 <b>Ku soo dhowow!</b>\n│\n"
        "│ 🎬 Soo dejiso videos si fudud oo degdeg ah.\n"
        "│ 🎵 Ka dooro Video ama MP3.\n"
        "│ 💎 Tayada ilaa 4K + Smart Quality.\n"
        "│ 📊 Progress live ah inta la soo dejinayo.\n"
        "╰━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
        "📌 <b>Sida loo isticmaalo</b>\n1️⃣ Ii soo dir link-ga video-ga.\n"
        "2️⃣ Eeg preview-ga, dooro Video ama MP3.\n3️⃣ Sug inta faylka laguu soo dirayo.\n\n"
        "⚙️ /quality  •  🌐 /lang  •  ❓ /help"
    )
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🎞️ Quality", callback_data="show_quality"),
                                InlineKeyboardButton("🌐 Language", callback_data="show_lang")],
                               [InlineKeyboardButton("❓ Help", callback_data="show_help")]])
    await update.effective_message.reply_text(welcome, reply_markup=kb, parse_mode="HTML")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(tr(context, "help", n=MAX_PLAYLIST_ITEMS))

async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("Dooro luqad / Choose language / اختر اللغة", reply_markup=language_keyboard())

async def quality_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    selected = str(context.user_data.get("quality", "auto"))
    await update.effective_message.reply_text(tr(context, "choose"), reply_markup=quality_keyboard(selected))

async def audio_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["next_audio"] = True
    await update.effective_message.reply_text("🎵 Ii soo dir link-ga video-ga si aan MP3 uga dhigo. / Send a video link to convert to MP3.")

async def myid_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(tr(context, "myid", id=update.effective_user.id), parse_mode="HTML")

async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        await update.effective_message.reply_text(tr(context, "not_admin"))
        return
    uptime = fmt_duration(time.time() - STATS["started"])
    await update.effective_message.reply_text(tr(context, "admin", users=len(STATS["users"]),
        downloads=STATS["downloads"], audio=STATS["audio"], playlists=STATS["playlists"], uptime=uptime), parse_mode="HTML")

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data or ""
    if data.startswith("lang:"):
        context.user_data["lang"] = data.split(":")[1]
        await q.edit_message_text(tr(context, "lang"))
        return
    if data == "show_quality":
        await q.edit_message_text(tr(context, "choose"), reply_markup=quality_keyboard(str(context.user_data.get("quality", "auto"))))
        return
    if data == "show_help":
        await q.edit_message_text(tr(context, "help", n=MAX_PLAYLIST_ITEMS))
        return
    if data == "show_lang":
        await q.edit_message_text("Dooro luqad / Choose language / اختر اللغة", reply_markup=language_keyboard())
        return
    if data.startswith("quality:"):
        value = data.split(":", 1)[1]
        context.user_data["quality"] = value if value == "auto" else int(value)
        label = "Smart / Best Available" if value == "auto" else f"{value}p"
        await q.edit_message_text(tr(context, "quality_saved", quality=label), parse_mode="HTML")
        return
    if data.startswith("get:"):
        mode = data.split(":", 1)[1]
        url = context.user_data.get("pending_url")
        if not url:
            await q.edit_message_text("Fadlan link-ga mar kale soo dir.")
            return
        # The preview is usually a photo with a caption; edit its caption,
        # not its text. Telegram rejects edit_message_text on photo messages.
        if q.message and q.message.photo:
            await q.edit_message_caption(caption=tr(context, "working"), reply_markup=None)
        else:
            await q.edit_message_text(tr(context, "working"), reply_markup=None)
        if mode == "playlist":
            await do_playlist(q.message, context, url)
        else:
            await do_download(q.message, context, url, mode == "audio")

async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    match = URL_RE.search(msg.text or "")
    if not match: return
    STATS["users"].add(update.effective_user.id)
    url = match.group(0).rstrip(".,);]")
    status = await msg.reply_text(tr(context, "working"))
    try:
        info = await asyncio.to_thread(extract_preview, url)
        entries = info.get("entries") if info else None
        if entries is not None:
            entries = [entry for entry in entries if entry]
            if len(entries) > MAX_PLAYLIST_ITEMS:
                await status.edit_text(tr(context, "too_many", n=MAX_PLAYLIST_ITEMS))
                return
            context.user_data["pending_url"] = url
            title = info.get("title") or "Playlist"
            await status.edit_text(tr(context, "playlist", title=title[:180], count=len(entries)), parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬇️ Download playlist", callback_data="get:playlist")]]))
            return
        title = info.get("title") or "Video"
        duration = fmt_duration(info.get("duration"))
        site = urlparse(info.get("webpage_url", url)).netloc
        size = fmt_size(info.get("filesize") or info.get("filesize_approx"))
        context.user_data["pending_url"] = url
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("🎬 Video", callback_data="get:video"),
                                    InlineKeyboardButton("🎵 MP3", callback_data="get:audio")]])
        caption = tr(context, "preview", title=title[:180], duration=duration, site=site, size=size)
        thumb = info.get("thumbnail")
        if thumb:
            try:
                await msg.reply_photo(photo=thumb, caption=caption, reply_markup=kb, parse_mode="HTML")
                await status.delete()
                return
            except Exception:
                pass
        await status.edit_text(caption, reply_markup=kb, parse_mode="HTML")
    except Exception as exc:
        log.exception("Preview failed")
        await status.edit_text(tr(context, "failed", error=str(exc)[:450]))

def remux_video_copy(path):
    """Change container to MP4 without re-encoding the audio/video streams."""
    path = Path(path)
    if path.suffix.lower() == ".mp4": return path
    output = path.with_name(path.stem + "-copy.mp4")
    cmd = ["ffmpeg", "-y", "-i", str(path), "-map", "0:v?", "-map", "0:a?",
           "-c", "copy", "-movflags", "+faststart", str(output)]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=300)
        if output.exists() and output.stat().st_size:
            path.unlink(missing_ok=True)
            return output
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        log.warning("Stream-copy remux skipped for %s: %s", path, exc)
    output.unlink(missing_ok=True)
    return path

def download_media(url, audio_only, quality, progress_hook):
    opts = base_opts()
    opts.update({"noplaylist": True, "progress_hooks": [progress_hook]})
    if audio_only:
        opts.update({"format": "bestaudio/best", "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"},
            {"key": "FFmpegMetadata"}]})
    else:
        if quality == "auto":
            fmt = "bestvideo+bestaudio/best"
        else:
            fmt = f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best[height<={quality}]/best"
        opts.update({"format": fmt, "merge_output_format": "mp4"})
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = Path(ydl.prepare_filename(info))
        if audio_only:
            path = path.with_suffix(".mp3")
        elif not path.exists():
            candidates = list(DOWNLOAD_DIR.glob(f"*{info.get('id', '')}*"))
            if candidates: path = candidates[0]
        if not audio_only: path = remux_video_copy(path)
        return path, info.get("title", "Media")

async def progress_update(status, context, pct_box):
    try:
        pct = pct_box["pct"]
        bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
        await status.edit_text(tr(context, "downloading", pct=pct, bar=bar,
                                  speed=pct_box["speed"], eta=pct_box["eta"]))
    except Exception:
        pass

async def do_download(message, context, url, audio_only=False):
    status = await message.reply_text(tr(context, "working"))
    pct_box = {"pct": 0, "speed": "—", "eta": "—"}
    last = [-10]
    loop = asyncio.get_running_loop()
    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes", 0)
            pct = int(downloaded * 100 / total) if total else 0
            speed = fmt_speed(d.get("speed"))
            eta = fmt_duration(d.get("eta")) if d.get("eta") is not None else "—"
            if pct >= last[0] + 5 or d.get("status") == "finished":
                last[0] = pct
                pct_box.update({"pct": pct, "speed": speed, "eta": eta})
                asyncio.run_coroutine_threadsafe(progress_update(status, context, pct_box), loop)
    try:
        await context.bot.send_chat_action(message.chat_id, ChatAction.UPLOAD_DOCUMENT)
        quality = context.user_data.get("quality", "auto")
        path, title = await asyncio.to_thread(download_media, url, audio_only, quality, hook)
        if not path.exists(): raise RuntimeError("Downloaded file was not found")
        size = path.stat().st_size / (1024 * 1024)
        if size > MAX_FILE_MB: raise RuntimeError(f"File is {size:.1f} MB; Telegram limit configured at {MAX_FILE_MB} MB")
        await status.edit_text(tr(context, "sending"))
        with path.open("rb") as media:
            if audio_only:
                await message.reply_audio(audio=media, title=title[:64], read_timeout=240, write_timeout=240)
                STATS["audio"] += 1
            else:
                await message.reply_video(video=media, caption=title[:900], supports_streaming=True,
                                          read_timeout=240, write_timeout=240)
                STATS["downloads"] += 1
        await status.edit_text(tr(context, "done"))
    except Exception as exc:
        log.exception("Download/send failed")
        await status.edit_text(tr(context, "failed", error=str(exc)[:550]))
    finally:
        for p in DOWNLOAD_DIR.glob("*"):
            try:
                if p.is_file(): p.unlink()
            except OSError:
                pass

async def do_playlist(message, context, url):
    status = await message.reply_text(tr(context, "working"))
    try:
        quality = context.user_data.get("quality", "auto")
        fmt = "bestvideo+bestaudio/best" if quality == "auto" else f"best[height<={quality}]/best"
        opts = base_opts()
        opts.update({"noplaylist": False, "playlistend": MAX_PLAYLIST_ITEMS,
                     "format": fmt, "merge_output_format": "mp4"})
        with yt_dlp.YoutubeDL(opts) as ydl:
            await asyncio.to_thread(ydl.download, [url])
        files = sorted([p for p in DOWNLOAD_DIR.glob("*") if p.is_file()])
        if not files: raise RuntimeError("Playlist ma soo dejin wax fayl ah.")
        sent = 0
        for path in files[:MAX_PLAYLIST_ITEMS]:
            path = remux_video_copy(path)
            if path.stat().st_size > MAX_FILE_MB * 1024 * 1024:
                await message.reply_text(tr(context, "skip_size", name=path.name, limit=MAX_FILE_MB))
                continue
            with path.open("rb") as media:
                await message.reply_video(video=media, caption=path.stem[:900], supports_streaming=True,
                                          read_timeout=240, write_timeout=240)
            sent += 1
            STATS["downloads"] += 1
        STATS["playlists"] += 1
        await status.edit_text(tr(context, "playlist_done", sent=sent))
    except Exception as exc:
        log.exception("Playlist failed")
        await status.edit_text(tr(context, "failed", error=str(exc)[:500]))
    finally:
        for p in DOWNLOAD_DIR.glob("*"):
            try:
                if p.is_file(): p.unlink()
            except OSError:
                pass

async def error_handler(update, context):
    log.exception("Unhandled Telegram handler error", exc_info=context.error)

def main():
    if not TOKEN: raise RuntimeError("BOT_TOKEN environment variable is missing")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("quality", quality_cmd))
    app.add_handler(CommandHandler("audio", audio_cmd))
    app.add_handler(CommandHandler("myid", myid_cmd))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))
    app.add_error_handler(error_handler)
    log.info("Somali Video Downloader bot is starting")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
