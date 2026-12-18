# SAHIL OFFICIAL DOWNLOADER

A production-ready Telegram video downloader bot built with **Python 3.11+**, **aiogram 3.x**, **yt-dlp**, **FFmpeg**, and **SQLite (`aiosqlite`)**.

> **Authorized Use Notice:** Use this bot only for authorized, publicly accessible, non-DRM content and always respect copyright laws and platform terms of service.

## Features

- **Automatic Platform Detection:** Paste any public TikTok or YouTube (including Shorts) URL.
- **TikTok Downloads:** Choose between standard no-watermark and watermarked streams when published by the platform.
- **YouTube & Shorts:** Select `360p`, `480p`, `720p`, or `1080p` MP4 (only qualities actually available for the video are shown), or extract **MP3 audio (192 kbps)** via FFmpeg.
- **Live Progress & Cancellation:** Throttled status updates with progress bar, speed, ETA, and `/cancel` support at any stage.
- **Automatic Cleanup:** Every download runs in an isolated UUID folder that is deleted immediately after upload, plus a periodic sweeper removes stale files after crashes.
- **Admin Panel (`/admin`):** Locked strictly to numeric Telegram ID `7666927782` **and** username `@sahilmairvi` (configurable in `.env`). Includes total/active users, TikTok/YouTube/MP3 download counts, recent downloads, broadcast with confirmation, ban/unban, banned list, and maintenance mode toggle.
- **Built-in Reliability & Security:**
  - Clears old webhooks (`delete_webhook(drop_pending_updates=True)`) on startup so polling receives messages immediately.
  - Redacts `BOT_TOKEN` automatically from all log output.
  - Strict hostname allowlist (`youtube.com`, `youtu.be`, `tiktok.com`, `vm.tiktok.com`, `vt.tiktok.com`) plus public-IP DNS verification and hop-by-hop redirect validation.
  - Rejects private, live, playlist-only, and DRM-protected URLs.
  - Parameterized SQLite queries (WAL mode) and HTML escaping for all dynamic captions and user fields.
  - Per-user cooldown rate limiting, bounded download queue, and 1 active job per user.

## Project Structure

```text
.
├── main.py                  # Entry point, lifecycle, webhook reset, polling
├── config.py                # Environment configuration & strict admin verification
├── requirements.txt         # Python dependencies
├── .env.example             # Environment variable template (no secrets)
├── README.md                # Setup & VPS deployment guide
├── database/
│   └── db.py                # Async SQLite repository (users, downloads, settings)
├── handlers/
│   ├── middlewares.py       # User sync, ban check, maintenance mode
│   ├── start.py             # /start, /help, /stats, /cancel, main menu callbacks
│   ├── download.py          # URL handling, format selection, progress, uploads
│   ├── admin.py             # Admin panel, broadcast, ban/unban, maintenance
│   └── errors.py            # Global error handler
├── keyboards/
│   ├── inline.py            # User menu & quality selection keyboards
│   └── admin.py             # Admin panel keyboards
├── services/
│   ├── downloader.py        # yt-dlp + FFmpeg metadata & download service
│   ├── queue_manager.py     # Concurrency semaphore, queue & pending store
│   └── rate_limiter.py      # Per-user cooldown limiter
├── utils/
│   ├── validators.py        # Strict URL parsing & public IP verification
│   ├── formatters.py        # Escaped HTML builders, progress bar, filenames
│   ├── cleanup.py           # Confined temp dirs & automatic cleanup
│   ├── filters.py           # IsAdminFilter (ID + username)
│   └── logging_setup.py     # Token-redacting logging filter
└── tests/
    └── test_bot.py          # Automated unit test suite
```

## 1. Connect Your Telegram Bot Token

> **Important Security Reminder:** Never paste your real `BOT_TOKEN` into source code, chat logs, or public repositories. If a token was ever shared, open `@BotFather` in Telegram, run `/revoke`, select your bot, and use the newly issued token.

1. Open `@BotFather` on Telegram and run `/newbot` (or `/mybots` → **API Token** / **Revoke current token**).
2. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   chmod 600 .env
   ```
3. Edit `.env` and paste your token after `BOT_TOKEN=`:
   ```env
   BOT_TOKEN=your_new_token_from_botfather
   ADMIN_IDS=7666927782
   ADMIN_USERNAMES=sahilmairvi
   ```
   > **Note on Admin Lock:** Admin access requires **both** a matching numeric ID in `ADMIN_IDS` and (when `ADMIN_USERNAMES` is non-empty) a matching active `@username`. If you ever change your Telegram username, update `ADMIN_USERNAMES` in `.env` and restart the bot.

## 2. Local Installation

### Ubuntu / Debian
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip ffmpeg
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

### macOS
```bash
brew install python@3.11 ffmpeg
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

### Windows (PowerShell)
```powershell
winget install Python.Python.3.11 Gyan.FFmpeg
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## 3. VPS Deployment (Ubuntu 22.04 / 24.04 with systemd)

1. Upload the project to `/opt/sahil-downloader` and install dependencies as a dedicated non-root user:
   ```bash
   sudo useradd -r -m -s /bin/bash sahilbot
   sudo mkdir -p /opt/sahil-downloader
   sudo chown -R sahilbot:sahilbot /opt/sahil-downloader
   # Copy bot files into /opt/sahil-downloader, then:
   sudo -u sahilbot bash -c '
     cd /opt/sahil-downloader
     python3 -m venv .venv
     .venv/bin/pip install --upgrade pip
     .venv/bin/pip install -r requirements.txt
     cp .env.example .env
     chmod 600 .env
   '
   sudo -u sahilbot nano /opt/sahil-downloader/.env
   ```

2. Create `/etc/systemd/system/sahil-downloader.service`:
   ```ini
   [Unit]
   Description=SAHIL OFFICIAL DOWNLOADER Telegram Bot
   After=network-online.target
   Wants=network-online.target

   [Service]
   Type=simple
   User=sahilbot
   Group=sahilbot
   WorkingDirectory=/opt/sahil-downloader
   EnvironmentFile=/opt/sahil-downloader/.env
   ExecStart=/opt/sahil-downloader/.venv/bin/python /opt/sahil-downloader/main.py
   Restart=always
   RestartSec=5
   NoNewPrivileges=true
   PrivateTmp=true
   ProtectSystem=strict
   ReadWritePaths=/opt/sahil-downloader/data /opt/sahil-downloader/tmp_downloads

   [Install]
   WantedBy=multi-user.target
   ```

3. Enable and start the service:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now sahil-downloader
   sudo journalctl -u sahil-downloader -f
   ```

## 4. Handling Large Files (> 50 MB)

Telegram's standard Bot API limits bot uploads to **50 MB** (`MAX_FILE_SIZE_MB=49` by default). To upload files up to **2,000 MB**, run the official [Telegram Bot API Server](https://github.com/tdlib/telegram-bot-api) locally on your VPS and set:

```env
LOCAL_BOT_API_URL=http://127.0.0.1:8081
MAX_FILE_SIZE_MB=500
```

## 5. Keeping yt-dlp Up to Date & Running Tests

Run the automated test suite:
```bash
python3 -m unittest discover -s tests -v
```

Update `yt-dlp` whenever YouTube or TikTok changes its player layout:
```bash
.venv/bin/pip install --upgrade yt-dlp
sudo systemctl restart sahil-downloader
```

## Troubleshooting: Bot Not Replying

1. **Invalid or missing token:** Check logs for `BOT_TOKEN is missing` or `401 Unauthorized`. Make sure there are no extra spaces or broken lines in `.env`.
2. **Stale webhook:** `main.py` automatically calls `delete_webhook(drop_pending_updates=True)` on startup.
3. **Two instances running (`409 Conflict`):** Ensure only one process (e.g., your VPS service, not also your local terminal or web preview) is polling with the same token.
4. **Admin panel says "Access denied":** Verify your Telegram numeric ID is in `ADMIN_IDS` and your current `@username` matches `ADMIN_USERNAMES` (without `@`).
5. **1080p or MP3 fails:** Verify `ffmpeg -version` succeeds on the host where the bot runs.
