# Somali Video Downloader Bot

Telegram video/audio downloader powered by yt-dlp and Python.

## Railway setup
1. Deploy this repository as a Railway service.
2. Add the secret variable `BOT_TOKEN` in Railway Variables (get it from BotFather; never commit it).
3. Optional: set `MAX_FILE_MB` (default 49).
4. Redeploy.

Send a supported video URL to the bot. Use `/audio` before sending a URL to request MP3.

The bot can only download media that yt-dlp supports and that the user is authorized to access. Website restrictions, DRM, private content, and Telegram file limits may prevent downloads.
