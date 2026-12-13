import asyncio
import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

TOKEN = os.getenv("BOT_TOKEN")
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "49"))
MAX_PLAYLIST_ITEMS = int(os.getenv("MAX_PLAYLIST_ITEMS", "10"))
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "video_bot"
DOWNLOAD_DIR.mkdir(exist_ok=True)
URL_RE = re.compile(r"https?://\S+", re.I)
logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("video-downloader")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)

TEXT = {
 "so": {"welcome":"🎬 Ku soo dhowow Somali Video Downloader!\nIi soo dir link-ga video ama playlist. /help — caawimaad\n/quality — tayada | /lang — luqadda",
       "help":"Ii soo dir link. Bot-ku wuxuu soo bandhigayaa preview, kadib dooro Video ama MP3. Playlist: ilaa {n} muuqaal. /quality iyo /lang.",
       "preview":"🎞️ **{title}**\n⏱️ {duration} | 🌐 {site}\nDooro waxa aad rabto:",
       "working":"⏳ Waan diyaarinayaa…","downloading":"⬇️ Soo dejinaya: {pct}%","sending":"📤 Telegram ayaan kuu dirayaa…",
       "failed":"❌ Soo dejintu way fashilantay: {error}","done":"✅ Waa la dhammeeyay.","choose":"Dooro tayada video-ga:","lang":"Luqadda waa Soomaali.","too_many":"Playlist-ku wuxuu ka badan yahay xadka {n} video."},
 "en": {"welcome":"🎬 Welcome to Somali Video Downloader!\nSend a video or playlist link. /help\n/quality — quality | /lang — language",
       "help":"Send a link. The bot shows a preview, then choose Video or MP3. Playlists: up to {n} items. Use /quality and /lang.",
       "preview":"🎞️ **{title}**\n⏱️ {duration} | 🌐 {site}\nChoose an action:",
       "working":"⏳ Preparing…","downloading":"⬇️ Downloading: {pct}%","sending":"📤 Sending to Telegram…",
       "failed":"❌ Download failed: {error}","done":"✅ Finished.","choose":"Choose video quality:","lang":"Language set to English.","too_many":"Playlist exceeds the {n}-video limit."},
 "ar": {"welcome":"🎬 أهلاً بك في أداة تنزيل الفيديو!\nأرسل رابط فيديو أو قائمة تشغيل. /help",
       "help":"أرسل الرابط، ثم اختر فيديو أو MP3. الحد الأقصى للقائمة {n}. /quality للجودة و/lang للغة.",
       "preview":"🎞️ **{title}**\n⏱️ {duration} | 🌐 {site}\nاختر الإجراء:",
       "working":"⏳ جارٍ التحضير…","downloading":"⬇️ جارٍ التنزيل: {pct}%","sending":"📤 جارٍ الإرسال إلى Telegram…",
       "failed":"❌ فشل التنزيل: {error}","done":"✅ اكتمل.","choose":"اختر جودة الفيديو:","lang":"تم ضبط اللغة إلى العربية.","too_many":"القائمة تتجاوز حد {n} فيديو."}
}
def tr(context, key, **kwargs):
    lang=context.user_data.get("lang","so")
    return TEXT.get(lang,TEXT["so"]).get(key,TEXT["so"].get(key,"")).format(**kwargs)

def fmt_duration(seconds):
    if not seconds: return "?"
    m,s=divmod(int(seconds),60); h,m=divmod(m,60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def base_opts():
    return {"quiet":True,"no_warnings":True,"noplaylist":False,"socket_timeout":30,"retries":3,
            "fragment_retries":3,"restrictfilenames":True,"outtmpl":str(DOWNLOAD_DIR/"%(title).70s-%(id)s.%(ext)s"),
            "max_filesize":MAX_FILE_MB*1024*1024,"ignoreerrors":False}

def extract_preview(url):
    opts=base_opts(); opts.update({"skip_download":True,"extract_flat":"in_playlist"})
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url,download=False)

async def start(update:Update,context:ContextTypes.DEFAULT_TYPE):
    welcome = (
        "╭━━━「 <b>SOMALI VIDEO DOWNLOADER</b> 」━━━╮\n"
        "│ 👋 <b>Ku soo dhowow!</b>\n"
        "│\n"
        "│ 🎬 Soo dejiso videos si fudud oo degdeg ah.\n"
        "│ 🎵 Ka dooro Video ama MP3.\n"
        "│ 💎 Dooro tayada kugu habboon ilaa 4K.\n"
        "│\n"
        "╰━━━━━━━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
        "📌 <b>Sida loo isticmaalo</b>\n"
        "1️⃣ Ii soo dir link-ga video-ga.\n"
        "2️⃣ Dooro Video ama MP3.\n"
        "3️⃣ Sug inta faylka laguu soo dirayo.\n\n"
        "⚙️ <b>Tayo:</b> /quality\n"
        "🌐 <b>Luqad:</b> /lang\n"
        "❓ <b>Caawimaad:</b> /help\n\n"
        "<i>⚡ Degdeg • Fudud • Bilaash</i>"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎞️ Dooro Quality", callback_data="show_quality")],
        [InlineKeyboardButton("❓ Help", callback_data="show_help"),
         InlineKeyboardButton("🌐 Language", callback_data="show_lang")]
    ])
    await update.effective_message.reply_text(welcome, reply_markup=keyboard, parse_mode="HTML")
async def help_cmd(update:Update,context:ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(tr(context,"help",n=MAX_PLAYLIST_ITEMS))
async def lang_cmd(update:Update,context:ContextTypes.DEFAULT_TYPE):
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("🇸🇴 Soomaali",callback_data="lang:so"),InlineKeyboardButton("🇬🇧 English",callback_data="lang:en"),InlineKeyboardButton("🇸🇦 العربية",callback_data="lang:ar")]])
    await update.effective_message.reply_text("Dooro luqad / Choose language / اختر اللغة",reply_markup=kb)
def quality_keyboard(selected=2160):
    options = [
        ("💎 4K Ultra HD", 2160), ("🔥 Full HD 1080p", 1080),
        ("⭐ HD 720p", 720), ("📱 480p", 480), ("⚡ 360p", 360)
    ]
    rows = []
    for label, value in options:
        mark = " ✓" if selected == value else ""
        rows.append([InlineKeyboardButton(label + mark, callback_data=f"quality:{value}")])
    rows.append([InlineKeyboardButton("🏆 Best Available", callback_data="quality:2160")])
    return InlineKeyboardMarkup(rows)

async def quality_cmd(update:Update,context:ContextTypes.DEFAULT_TYPE):
    selected = int(context.user_data.get("quality", 2160))
    text = (
        "╭━━━「 <b>VIDEO QUALITY</b> 」━━━╮\n"
        "│ 🎬 <b>Dooro tayada video-ga</b>\n"
        "│\n"
        "│ 💎 4K — Tayada ugu sarreysa\n"
        "│ 🔥 1080p — Full HD\n"
        "│ ⭐ 720p — HD\n"
        "│ 📱 480p — Dhexdhexaad\n"
        "│ ⚡ 360p — Fayl yar\n"
        "╰━━━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"✅ Tayada hadda kuu dooran: <b>{selected}p</b>\n"
        "<i>Tayadan ayaa loo adeegsan doonaa downloads-ka xiga.</i>"
    )
    await update.effective_message.reply_text(text, reply_markup=quality_keyboard(selected), parse_mode="HTML")
async def audio_cmd(update:Update,context:ContextTypes.DEFAULT_TYPE):
    context.user_data["next_audio"]=True
    await update.effective_message.reply_text("🎵 Hadda ii soo dir link-ga MP3.")

async def on_callback(update:Update,context:ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; await q.answer()
    data=q.data or ""
    if data.startswith("lang:"):
        context.user_data["lang"]=data.split(":")[1]
        await q.edit_message_text(tr(context,"lang")); return
    if data == "show_quality":
        selected = int(context.user_data.get("quality", 2160))
        text = f"🎬 <b>Dooro tayada video-ga</b>\n\n✅ Tayada hadda kuu dooran: <b>{selected}p</b>"
        await q.edit_message_text(text, reply_markup=quality_keyboard(selected), parse_mode="HTML")
        return
    if data == "show_help":
        await q.edit_message_text(tr(context, "help", n=MAX_PLAYLIST_ITEMS))
        return
    if data == "show_lang":
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("🇸🇴 Soomaali",callback_data="lang:so"),InlineKeyboardButton("🇬🇧 English",callback_data="lang:en"),InlineKeyboardButton("🇸🇦 العربية",callback_data="lang:ar")]])
        await q.edit_message_text("Dooro luqad / Choose language / اختر اللغة",reply_markup=kb)
        return
    if data.startswith("quality:"):
        context.user_data["quality"]=int(data.split(":")[1])
        selected = context.user_data["quality"]
        await q.edit_message_text(
            f"✅ <b>Tayada waa la kaydiyey: {selected}p</b>\n\n"
            "Tayadan ayaa loo adeegsan doonaa downloads-ka xiga.\n"
            "Mar kasta waxaad ka beddeli kartaa /quality.",
            parse_mode="HTML"
        )
        return
    if data.startswith("get:"):
        _,mode=data.split(":",1)
        url=context.user_data.get("pending_url")
        if not url:
            await q.edit_message_text("Fadlan link-ga mar kale soo dir.")
            return
        if q.message and q.message.photo:
            await q.edit_message_caption(caption=tr(context,"working"), reply_markup=None)
        else:
            await q.edit_message_text(tr(context,"working"), reply_markup=None)
        if mode=="playlist":
            await do_playlist(q.message,context,url)
        else:
            await do_download(q.message,context,url,mode=="audio")
        
async def handle_link(update:Update,context:ContextTypes.DEFAULT_TYPE):
    msg=update.effective_message
    match=URL_RE.search(msg.text or "")
    if not match:
        return
    url=match.group(0).rstrip(".,);]")
    status=await msg.reply_text(tr(context,"working"))
    try:
        info=await asyncio.to_thread(extract_preview,url)
        entries=info.get("entries") if info else None
        if entries is not None:
            entries=[e for e in entries if e]
            if len(entries)>MAX_PLAYLIST_ITEMS:
                await status.edit_text(tr(context,"too_many",n=MAX_PLAYLIST_ITEMS)); return
            title=info.get("title") or "Playlist"
            count=len(entries)
            await status.edit_text(f"📚 {title}\n🎬 {count} video(s)\nPlaylist-ka waa la aqoonsaday. Riix si aad u soo dejiso.")
            context.user_data["pending_url"]=url
            kb=InlineKeyboardMarkup([[InlineKeyboardButton("⬇️ Download playlist",callback_data="get:playlist")]])
            await status.edit_reply_markup(reply_markup=kb)
            return
        title=info.get("title","Video")
        duration=fmt_duration(info.get("duration"))
        site=urlparse(info.get("webpage_url",url)).netloc
        context.user_data["pending_url"]=url
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("🎬 Video",callback_data="get:video"),
                                  InlineKeyboardButton("🎵 MP3",callback_data="get:audio")]])
        thumb=info.get("thumbnail")
        caption=tr(context,"preview",title=title[:180],duration=duration,site=site)
        if thumb:
            try:
                await msg.reply_photo(photo=thumb,caption=caption,reply_markup=kb)
                await status.delete()
                return
            except Exception: pass
        await status.edit_text(caption,reply_markup=kb,parse_mode="Markdown")
    except Exception as exc:
        log.exception("Preview failed")
        await status.edit_text(tr(context,"failed",error=str(exc)[:500]))

async def progress_update(status,context,pct_box):
    pct=pct_box["pct"]
    try: await status.edit_text(tr(context,"downloading",pct=pct))
    except Exception: pass

def remux_video_copy(path):
    """Remux to MP4 with FFmpeg stream copy; never re-encode video/audio."""
    path = Path(path)
    if path.suffix.lower() == ".mp4":
        return path
    output = path.with_name(path.stem + "-copy.mp4")
    cmd = [
        "ffmpeg", "-y", "-i", str(path),
        "-map", "0:v?", "-map", "0:a?", "-c", "copy",
        "-movflags", "+faststart", str(output)
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if output.exists() and output.stat().st_size:
            path.unlink(missing_ok=True)
            return output
    except (OSError, subprocess.CalledProcessError) as exc:
        log.warning("FFmpeg stream-copy remux skipped for %s: %s", path, exc)
    output.unlink(missing_ok=True)
    return path

def download_media(url,audio_only,quality,progress_hook):
    opts=base_opts()
    opts.update({"noplaylist":True,"progress_hooks":[progress_hook]})
    if audio_only:
        opts.update({"format":"bestaudio/best","postprocessors":[{"key":"FFmpegExtractAudio","preferredcodec":"mp3","preferredquality":"192"}]})
    else:
        fmt=f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best[height<={quality}]/best"
        opts.update({"format":fmt,"merge_output_format":"mp4"})
    with yt_dlp.YoutubeDL(opts) as ydl:
        info=ydl.extract_info(url,download=True)
        path=Path(ydl.prepare_filename(info))
        if audio_only: path=path.with_suffix(".mp3")
        elif not path.exists():
            matches=list(DOWNLOAD_DIR.glob(f"*{info.get('id','')}*"))
            if matches: path=matches[0]
        if not audio_only:
            path = remux_video_copy(path)
        return path,info.get("title","Media")

async def do_download(message,context,url,audio_only=False):
    status=await message.reply_text(tr(context,"working"))
    pct_box={"pct":0}; last=[-1]
    loop=asyncio.get_running_loop()
    def hook(d):
        if d.get("status")=="downloading":
            total=d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                pct=int(d.get("downloaded_bytes",0)*100/total)
                if pct>=last[0]+5:
                    last[0]=pct; pct_box["pct"]=pct
                    asyncio.run_coroutine_threadsafe(progress_update(status,context,pct_box),loop)
    try:
        await context.bot.send_chat_action(message.chat_id,ChatAction.UPLOAD_DOCUMENT)
        quality=int(context.user_data.get("quality",2160))
        path,title=await asyncio.to_thread(download_media,url,audio_only,quality,hook)
        if not path.exists(): raise RuntimeError("Downloaded file was not found")
        size=path.stat().st_size/(1024*1024)
        if size>MAX_FILE_MB: raise RuntimeError(f"File is {size:.1f} MB; Telegram limit configured at {MAX_FILE_MB} MB")
        await status.edit_text(tr(context,"sending"))
        with path.open("rb") as media:
            if audio_only: await message.reply_audio(audio=media,title=title[:64],read_timeout=240,write_timeout=240)
            else: await message.reply_video(video=media,caption=title[:900],supports_streaming=True,read_timeout=240,write_timeout=240)
        await status.delete()
    except Exception as exc:
        log.exception("Download/send failed")
        await status.edit_text(tr(context,"failed",error=str(exc)[:600]))
    finally:
        for p in DOWNLOAD_DIR.glob("*"):
            try:
                if p.is_file(): p.unlink()
            except OSError: pass

async def playlist_callback(update:Update,context:ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    # handled via callback router below
async def do_playlist(message,context,url):
    status=await message.reply_text(tr(context,"working"))
    try:
        quality = int(context.user_data.get("quality", 2160))
        opts=base_opts()
        opts.update({"noplaylist":False,"playlistend":MAX_PLAYLIST_ITEMS,
                     "format":f"best[height<={quality}]/best","merge_output_format":"mp4"})
        with yt_dlp.YoutubeDL(opts) as ydl:
            await asyncio.to_thread(ydl.download,[url])
        files=sorted([p for p in DOWNLOAD_DIR.glob("*") if p.is_file()])
        if not files: raise RuntimeError("Playlist ma soo dejin wax fayl ah.")
        sent=0
        for path in files[:MAX_PLAYLIST_ITEMS]:
            path = remux_video_copy(path)
            if path.stat().st_size > MAX_FILE_MB*1024*1024:
                await message.reply_text(f"Skipped {path.name}: file exceeds Telegram size limit.")
                continue
            with path.open("rb") as media:
                await message.reply_video(video=media,caption=path.stem[:900],supports_streaming=True,read_timeout=240,write_timeout=240)
            sent+=1
        await status.edit_text(f"Playlist waa dhammaatay. Waxaa la diray {sent} video.")
    except Exception as exc:
        log.exception("Playlist failed")
        await status.edit_text(tr(context,"failed",error=str(exc)[:500]))
    finally:
        for p in DOWNLOAD_DIR.glob("*"):
            try:
                if p.is_file(): p.unlink()
            except OSError: pass

async def error_handler(update,context):
    log.exception("Unhandled Telegram handler error",exc_info=context.error)

def main():
    if not TOKEN: raise RuntimeError("BOT_TOKEN environment variable is missing")
    app=Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start",start))
    app.add_handler(CommandHandler("help",help_cmd))
    app.add_handler(CommandHandler("lang",lang_cmd))
    app.add_handler(CommandHandler("quality",quality_cmd))
    app.add_handler(CommandHandler("audio",audio_cmd))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,handle_link))
    app.add_error_handler(error_handler)
    log.info("Somali Video Downloader bot is starting")
    app.run_polling(drop_pending_updates=True)

if __name__=="__main__": main()
