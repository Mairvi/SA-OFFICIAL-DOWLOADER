import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { extractFirstUrl, validateMediaUrl } from './urlValidator.ts';

export type BotRunnerState =
  | 'not_configured'
  | 'invalid_token'
  | 'connecting'
  | 'running'
  | 'unauthorized'
  | 'conflict'
  | 'error';

export interface BotRunnerStatus {
  tokenConfigured: boolean;
  state: BotRunnerState;
  botUsername: string | null;
  message: string;
  adminIds: number[];
  adminUsernames: string[];
}

interface TgUser {
  id: number;
  is_bot?: boolean;
  username?: string;
  first_name?: string;
  last_name?: string;
}

interface TgMessage {
  message_id: number;
  from?: TgUser;
  chat: { id: number; type: string };
  text?: string;
}

interface TgCallbackQuery {
  id: string;
  from: TgUser;
  message?: TgMessage;
  data?: string;
}

interface TgUpdate {
  update_id: number;
  message?: TgMessage;
  callback_query?: TgCallbackQuery;
}

const TOKEN_RE = /^\d{6,15}:[A-Za-z0-9_-]{20,}$/;
const DB_PATH = path.resolve(process.cwd(), 'bot', 'data', 'bot_data.db');

const WELCOME_TEXT = [
  '👋 Welcome to SAHIL OFFICIAL DOWNLOADER!',
  '',
  '🎬 Download TikTok &amp; YouTube videos easily.',
  '⚡ Fast processing',
  '🔥 High-quality downloads',
  '💎 Easy to use',
].join('\n');

const MAIN_MENU_MARKUP = {
  inline_keyboard: [
    [
      { text: '🎵 TikTok Downloader', callback_data: 'menu:tiktok' },
      { text: '▶️ YouTube Downloader', callback_data: 'menu:youtube' },
    ],
    [
      { text: '📊 My Statistics', callback_data: 'menu:stats' },
      { text: 'ℹ️ Help & Support', callback_data: 'menu:help' },
    ],
    [{ text: '👨‍💻 Developer', callback_data: 'menu:developer' }],
  ],
};

const BACK_MENU_MARKUP = {
  inline_keyboard: [[{ text: '⬅️ Back to Menu', callback_data: 'menu:home' }]],
};

const SCHEMA_SQL = `
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    is_banned INTEGER NOT NULL DEFAULT 0 CHECK (is_banned IN (0, 1)),
    ban_reason TEXT,
    created_at TEXT NOT NULL,
    last_active_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS downloads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    platform TEXT NOT NULL CHECK (platform IN ('tiktok', 'youtube')),
    media_type TEXT NOT NULL CHECK (media_type IN ('video', 'audio')),
    quality TEXT NOT NULL,
    title TEXT,
    media_id TEXT,
    file_size_bytes INTEGER DEFAULT 0,
    duration_seconds INTEGER DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('completed', 'failed', 'cancelled')),
    error_message TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bot_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
`;

function cleanEnvValue(raw: string | undefined): string {
  if (!raw) return '';
  let value = raw.trim();
  if (value.length >= 2 && value[0] === value[value.length - 1] && (value[0] === '"' || value[0] === "'")) {
    value = value.slice(1, -1).trim();
  }
  return value;
}

function escapeHtml(raw: string | undefined | null): string {
  if (!raw) return '';
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function parseAdminIds(raw: string | undefined): number[] {
  const cleaned = cleanEnvValue(raw);
  if (!cleaned) return [7666927782];
  const ids = cleaned
    .split(',')
    .map((part) => part.trim())
    .filter((part) => /^\d+$/.test(part))
    .map((part) => Number(part));
  return ids.length > 0 ? Array.from(new Set(ids)) : [7666927782];
}

function parseAdminUsernames(raw: string | undefined): string[] {
  if (raw === undefined) return ['sahilmairvi'];
  return Array.from(
    new Set(
      raw
        .split(',')
        .map((part) => part.trim().replace(/^@/, '').toLowerCase())
        .filter(Boolean),
    ),
  );
}

function utcIsoNow(): string {
  return new Date().toISOString().replace(/\.\d{3}Z$/, '+00:00');
}

/**
 * Lightweight preview companion runner.
 * Only starts when BOT_TOKEN is supplied in server environment variables.
 * Never logs BOT_TOKEN and automatically yields on 409 Conflict if your VPS runs main.py.
 */
export class TelegramCompanionRunner {
  private readonly token: string;
  private readonly adminIds: number[];
  private readonly adminUsernames: string[];
  private state: BotRunnerState = 'not_configured';
  private botUsername: string | null = null;
  private message = 'Add BOT_TOKEN in Settings -> Secrets to test live Telegram replies, or deploy bot/main.py to a VPS.';
  private stopped = false;
  private offset = 0;
  private abortController: AbortController | null = null;
  private db: DatabaseSync | null = null;

  constructor() {
    this.token = cleanEnvValue(process.env.BOT_TOKEN);
    this.adminIds = parseAdminIds(process.env.ADMIN_IDS);
    this.adminUsernames = parseAdminUsernames(process.env.ADMIN_USERNAMES);
  }

  getStatus(): BotRunnerStatus {
    return {
      tokenConfigured: Boolean(this.token),
      state: this.state,
      botUsername: this.botUsername,
      message: this.message,
      adminIds: [...this.adminIds],
      adminUsernames: [...this.adminUsernames],
    };
  }

  getAnonymousAggregateCounts(): {
    totalUsers: number;
    totalDownloads: number;
    tiktokDownloads: number;
    youtubeDownloads: number;
    maintenanceMode: boolean;
  } | null {
    try {
      let handle = this.db;
      let openedTemporarily = false;
      if (!handle) {
        if (!fs.existsSync(DB_PATH)) return null;
        handle = new DatabaseSync(DB_PATH, { readOnly: true });
        openedTemporarily = true;
      }
      try {
        const usersRow = handle.prepare('SELECT COUNT(*) AS cnt FROM users').get() as { cnt?: number } | undefined;
        const dlRow = handle
          .prepare(
            `SELECT
              COUNT(CASE WHEN status = 'completed' THEN 1 END) AS total,
              COUNT(CASE WHEN status = 'completed' AND platform = 'tiktok' THEN 1 END) AS tiktok,
              COUNT(CASE WHEN status = 'completed' AND platform = 'youtube' THEN 1 END) AS youtube
            FROM downloads`,
          )
          .get() as { total?: number; tiktok?: number; youtube?: number } | undefined;
        const maintRow = handle
          .prepare('SELECT value FROM bot_settings WHERE key = ?')
          .get('maintenance_mode') as { value?: string } | undefined;
        return {
          totalUsers: Number(usersRow?.cnt ?? 0),
          totalDownloads: Number(dlRow?.total ?? 0),
          tiktokDownloads: Number(dlRow?.tiktok ?? 0),
          youtubeDownloads: Number(dlRow?.youtube ?? 0),
          maintenanceMode: maintRow?.value === '1',
        };
      } finally {
        if (openedTemporarily) handle.close();
      }
    } catch {
      return null;
    }
  }

  private isAdmin(user: TgUser | undefined): boolean {
    if (!user || !this.adminIds.includes(user.id)) return false;
    if (this.adminUsernames.length === 0) return true;
    if (!user.username) return false;
    return this.adminUsernames.includes(user.username.trim().replace(/^@/, '').toLowerCase());
  }

  private openDb(): DatabaseSync {
    if (this.db) return this.db;
    fs.mkdirSync(path.dirname(DB_PATH), { recursive: true });
    this.db = new DatabaseSync(DB_PATH);
    this.db.exec(SCHEMA_SQL);
    this.db
      .prepare('INSERT OR IGNORE INTO bot_settings (key, value, updated_at) VALUES (?, ?, ?)')
      .run('maintenance_mode', '0', utcIsoNow());
    return this.db;
  }

  private async tgCall<T>(method: string, body: Record<string, unknown>, timeoutMs = 15000): Promise<{ ok: boolean; status: number; result?: T; description?: string }> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    this.abortController = controller;
    try {
      const response = await fetch(`https://api.telegram.org/bot${this.token}/${method}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal: controller.signal,
      });
      const json = (await response.json()) as { ok: boolean; result?: T; description?: string };
      return { ok: json.ok, status: response.status, result: json.result, description: json.description };
    } catch (err) {
      const name = err instanceof Error ? err.name : 'Error';
      return { ok: false, status: 0, description: name === 'AbortError' ? 'Request aborted' : 'Network request failed' };
    } finally {
      clearTimeout(timer);
      if (this.abortController === controller) {
        this.abortController = null;
      }
    }
  }

  async start(): Promise<void> {
    if (!this.token) {
      this.state = 'not_configured';
      return;
    }
    if (!TOKEN_RE.test(this.token)) {
      this.state = 'invalid_token';
      this.message = 'BOT_TOKEN does not match the expected @BotFather format.';
      return;
    }

    this.state = 'connecting';
    this.message = 'Connecting to Telegram Bot API…';
    this.openDb();

    const me = await this.tgCall<{ id: number; username?: string }>('getMe', {});
    if (!me.ok || !me.result) {
      this.state = me.status === 401 ? 'unauthorized' : 'error';
      this.message =
        me.status === 401
          ? 'Telegram rejected BOT_TOKEN (401 Unauthorized). Revoke and set a fresh token from @BotFather.'
          : 'Could not reach Telegram Bot API.';
      return;
    }

    await this.tgCall('deleteWebhook', { drop_pending_updates: true });
    await this.tgCall('setMyCommands', {
      commands: [
        { command: 'start', description: 'Open main menu' },
        { command: 'help', description: 'How to use & limits' },
        { command: 'stats', description: 'View your download stats' },
        { command: 'cancel', description: 'Cancel current download' },
      ],
    });

    this.botUsername = me.result.username ?? null;
    this.state = 'running';
    this.message = `Connected as @${this.botUsername ?? 'bot'}. Menu, URL checks, stats, and admin commands are active; run bot/main.py on a host with yt-dlp and FFmpeg for media file downloads.`;
    void this.pollLoop();
  }

  stop(): void {
    this.stopped = true;
    this.abortController?.abort();
    this.db?.close();
    this.db = null;
  }

  private async pollLoop(): Promise<void> {
    while (!this.stopped && this.state === 'running') {
      const res = await this.tgCall<TgUpdate[]>(
        'getUpdates',
        { offset: this.offset, timeout: 25, allowed_updates: ['message', 'callback_query'] },
        35000,
      );
      if (this.stopped) break;
      if (!res.ok) {
        if (res.status === 409) {
          this.state = 'conflict';
          this.message = 'Paused preview polling because another instance (such as your VPS bot) is already connected with this token.';
          break;
        }
        if (res.status === 401) {
          this.state = 'unauthorized';
          this.message = 'Telegram rejected BOT_TOKEN (401 Unauthorized).';
          break;
        }
        await new Promise((r) => setTimeout(r, 3000));
        continue;
      }

      for (const update of res.result ?? []) {
        this.offset = update.update_id + 1;
        try {
          if (update.message) await this.handleMessage(update.message);
          else if (update.callback_query) await this.handleCallback(update.callback_query);
        } catch {
          // Keep polling loop resilient without printing secrets.
        }
      }
    }
  }

  private upsertUser(user: TgUser): { isBanned: boolean; reason: string | null } {
    const db = this.openDb();
    const now = utcIsoNow();
    db.prepare(
      `INSERT INTO users (user_id, username, first_name, last_name, is_banned, created_at, last_active_at)
       VALUES (?, ?, ?, ?, 0, ?, ?)
       ON CONFLICT(user_id) DO UPDATE SET
         username = excluded.username,
         first_name = excluded.first_name,
         last_name = excluded.last_name,
         last_active_at = excluded.last_active_at`,
    ).run(
      user.id,
      user.username?.trim() ?? null,
      user.first_name?.slice(0, 128) ?? null,
      user.last_name?.slice(0, 128) ?? null,
      now,
      now,
    );
    const row = db.prepare('SELECT is_banned, ban_reason FROM users WHERE user_id = ?').get(user.id) as
      | { is_banned?: number; ban_reason?: string | null }
      | undefined;
    return { isBanned: Boolean(row?.is_banned), reason: row?.ban_reason ?? null };
  }

  private getMaintenance(): boolean {
    const row = this.openDb()
      .prepare('SELECT value FROM bot_settings WHERE key = ?')
      .get('maintenance_mode') as { value?: string } | undefined;
    return row?.value === '1';
  }

  private formatUserStats(userId: number): string {
    const db = this.openDb();
    const row = db
      .prepare(
        `SELECT
          COUNT(CASE WHEN status = 'completed' THEN 1 END) AS total,
          COUNT(CASE WHEN status = 'completed' AND platform = 'tiktok' THEN 1 END) AS tiktok,
          COUNT(CASE WHEN status = 'completed' AND platform = 'youtube' THEN 1 END) AS youtube,
          COUNT(CASE WHEN status = 'completed' AND media_type = 'audio' THEN 1 END) AS audio
        FROM downloads WHERE user_id = ?`,
      )
      .get(userId) as { total?: number; tiktok?: number; youtube?: number; audio?: number } | undefined;
    return (
      '<b>📊 Your Statistics</b>\n\n' +
      `• Total Downloads: <b>${Number(row?.total ?? 0)}</b>\n` +
      `• TikTok Downloads: <b>${Number(row?.tiktok ?? 0)}</b>\n` +
      `• YouTube Downloads: <b>${Number(row?.youtube ?? 0)}</b>\n` +
      `• MP3 Extractions: <b>${Number(row?.audio ?? 0)}</b>`
    );
  }

  private async handleMessage(msg: TgMessage): Promise<void> {
    if (!msg.from || msg.from.is_bot || !msg.text) return;
    const isAdmin = this.isAdmin(msg.from);
    const status = this.upsertUser(msg.from);

    if (!isAdmin && status.isBanned) {
      await this.tgCall('sendMessage', {
        chat_id: msg.chat.id,
        text: '🚫 Your account is currently banned from using this bot.',
        parse_mode: 'HTML',
      });
      return;
    }
    if (!isAdmin && this.getMaintenance()) {
      await this.tgCall('sendMessage', {
        chat_id: msg.chat.id,
        text: '🛠 <b>Maintenance Mode</b>\nSAHIL OFFICIAL DOWNLOADER is temporarily undergoing maintenance.',
        parse_mode: 'HTML',
      });
      return;
    }

    const text = msg.text.trim();
    if (text.startsWith('/start')) {
      await this.tgCall('sendMessage', {
        chat_id: msg.chat.id,
        text: WELCOME_TEXT,
        parse_mode: 'HTML',
        reply_markup: MAIN_MENU_MARKUP,
      });
      return;
    }
    if (text.startsWith('/help')) {
      await this.tgCall('sendMessage', {
        chat_id: msg.chat.id,
        text:
          '<b>ℹ️ Help &amp; Support</b>\n\n' +
          'Send any public TikTok or YouTube (including Shorts) link to download.\n' +
          'Commands: /start, /help, /stats, /cancel\n' +
          'Support: @sahilmairvi\n\n' +
          '<i>Use only for authorized, publicly accessible content and respect copyright and platform terms.</i>',
        parse_mode: 'HTML',
        reply_markup: BACK_MENU_MARKUP,
      });
      return;
    }
    if (text.startsWith('/stats')) {
      await this.tgCall('sendMessage', {
        chat_id: msg.chat.id,
        text: this.formatUserStats(msg.from.id),
        parse_mode: 'HTML',
        reply_markup: BACK_MENU_MARKUP,
      });
      return;
    }
    if (text.startsWith('/cancel')) {
      await this.tgCall('sendMessage', {
        chat_id: msg.chat.id,
        text: 'ℹ️ You do not have an active download to cancel.',
      });
      return;
    }

    if (/^\/(admin|adminstats|broadcast|ban|unban|maintenance)\b/.test(text)) {
      if (!isAdmin) {
        await this.tgCall('sendMessage', {
          chat_id: msg.chat.id,
          text: '⛔ Access denied. Admin commands are restricted to the authorized administrator.',
        });
        return;
      }
      await this.handleAdminCommand(msg.chat.id, text);
      return;
    }

    const maybeUrl = extractFirstUrl(text);
    if (maybeUrl) {
      const checked = validateMediaUrl(maybeUrl);
      if (!checked.ok) {
        if (msg.chat.type === 'private') {
          await this.tgCall('sendMessage', {
            chat_id: msg.chat.id,
            text: `⚠️ ${escapeHtml(checked.error)}`,
            parse_mode: 'HTML',
          });
        }
        return;
      }
      await this.tgCall('sendMessage', {
        chat_id: msg.chat.id,
        text:
          `✅ Valid <b>${escapeHtml(checked.data.label)}</b> link detected.\n\n` +
          'Media extraction requires the full Python bot (<code>yt-dlp</code> + <code>FFmpeg</code>), which is not available inside this Node.js preview server.\n' +
          'Download the ZIP package from your dashboard and run <code>python main.py</code> on your VPS or computer to download videos and MP3 files.',
        parse_mode: 'HTML',
      });
      return;
    }

    if (msg.chat.type === 'private') {
      await this.tgCall('sendMessage', {
        chat_id: msg.chat.id,
        text: '📎 Send a public <b>TikTok</b> or <b>YouTube</b> link, or pick an option below:',
        parse_mode: 'HTML',
        reply_markup: MAIN_MENU_MARKUP,
      });
    }
  }

  private async handleAdminCommand(chatId: number, text: string): Promise<void> {
    const db = this.openDb();
    if (text.startsWith('/maintenance')) {
      const arg = text.split(/\s+/)[1]?.toLowerCase();
      const next = arg === 'on' ? true : arg === 'off' ? false : !this.getMaintenance();
      db.prepare(
        `INSERT INTO bot_settings (key, value, updated_at) VALUES (?, ?, ?)
         ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at`,
      ).run('maintenance_mode', next ? '1' : '0', utcIsoNow());
      await this.tgCall('sendMessage', {
        chat_id: chatId,
        text: `🛠 Maintenance mode is now <b>${next ? 'ENABLED' : 'DISABLED'}</b>.`,
        parse_mode: 'HTML',
      });
      return;
    }
    if (text.startsWith('/ban ')) {
      const parts = text.split(/\s+/);
      const target = Number(parts[1]);
      if (!Number.isInteger(target) || target <= 0 || this.adminIds.includes(target)) {
        await this.tgCall('sendMessage', { chat_id: chatId, text: '⚠️ Provide a valid non-admin numeric user ID.' });
        return;
      }
      const reason = parts.slice(2).join(' ').slice(0, 240) || null;
      const res = db.prepare('UPDATE users SET is_banned = 1, ban_reason = ? WHERE user_id = ?').run(reason, target);
      await this.tgCall('sendMessage', {
        chat_id: chatId,
        text: res.changes > 0 ? `🚫 User ${target} banned.` : `⚠️ User ${target} not found.`,
      });
      return;
    }
    if (text.startsWith('/unban ')) {
      const target = Number(text.split(/\s+/)[1]);
      if (!Number.isInteger(target) || target <= 0) {
        await this.tgCall('sendMessage', { chat_id: chatId, text: '⚠️ Provide a valid numeric user ID.' });
        return;
      }
      const res = db.prepare('UPDATE users SET is_banned = 0, ban_reason = NULL WHERE user_id = ?').run(target);
      await this.tgCall('sendMessage', {
        chat_id: chatId,
        text: res.changes > 0 ? `✅ User ${target} unbanned.` : `⚠️ User ${target} not found.`,
      });
      return;
    }
    if (text.startsWith('/broadcast ')) {
      const body = text.slice('/broadcast '.length).trim().slice(0, 3500);
      if (!body) {
        await this.tgCall('sendMessage', { chat_id: chatId, text: 'Usage: /broadcast <message>' });
        return;
      }
      const rows = db.prepare('SELECT user_id FROM users WHERE is_banned = 0').all() as Array<{ user_id: number }>;
      let sent = 0;
      let failed = 0;
      for (const row of rows) {
        const res = await this.tgCall('sendMessage', { chat_id: row.user_id, text: body });
        if (res.ok) sent += 1;
        else failed += 1;
        await new Promise((r) => setTimeout(r, 60));
      }
      await this.tgCall('sendMessage', {
        chat_id: chatId,
        text: `📢 Broadcast finished. Delivered: ${sent}, Failed: ${failed}.`,
      });
      return;
    }

    const counts = this.getAnonymousAggregateCounts();
    await this.tgCall('sendMessage', {
      chat_id: chatId,
      text:
        '<b>🛡 Admin Panel — SAHIL OFFICIAL DOWNLOADER</b>\n\n' +
        `• Total Users: <b>${counts?.totalUsers ?? 0}</b>\n` +
        `• Total Downloads: <b>${counts?.totalDownloads ?? 0}</b>\n` +
        `• TikTok: <b>${counts?.tiktokDownloads ?? 0}</b> · YouTube: <b>${counts?.youtubeDownloads ?? 0}</b>\n` +
        `• Maintenance: <b>${counts?.maintenanceMode ? 'ON' : 'OFF'}</b>\n\n` +
        'Commands: <code>/adminstats</code>, <code>/maintenance [on|off]</code>, <code>/ban &lt;id&gt;</code>, <code>/unban &lt;id&gt;</code>, <code>/broadcast &lt;msg&gt;</code>',
      parse_mode: 'HTML',
    });
  }

  private async handleCallback(cb: TgCallbackQuery): Promise<void> {
    const isAdmin = this.isAdmin(cb.from);
    const status = this.upsertUser(cb.from);
    if (!isAdmin && status.isBanned) {
      await this.tgCall('answerCallbackQuery', { callback_query_id: cb.id, text: 'Your account is banned.', show_alert: true });
      return;
    }
    if (!isAdmin && this.getMaintenance()) {
      await this.tgCall('answerCallbackQuery', { callback_query_id: cb.id, text: 'Bot is in maintenance mode.', show_alert: true });
      return;
    }

    const chatId = cb.message?.chat.id;
    const messageId = cb.message?.message_id;
    const data = cb.data ?? '';

    let text = WELCOME_TEXT;
    let markup: Record<string, unknown> = MAIN_MENU_MARKUP;

    if (data === 'menu:tiktok') {
      text = '<b>🎵 TikTok Downloader</b>\n\nSend any public TikTok video link (<code>tiktok.com/@user/video/...</code> or <code>vm.tiktok.com/...</code>).';
      markup = BACK_MENU_MARKUP;
    } else if (data === 'menu:youtube') {
      text = '<b>▶️ YouTube Downloader</b>\n\nSend any public YouTube video or Shorts link (<code>youtube.com/watch?v=...</code>, <code>youtu.be/...</code>, or <code>youtube.com/shorts/...</code>).';
      markup = BACK_MENU_MARKUP;
    } else if (data === 'menu:stats') {
      text = this.formatUserStats(cb.from.id);
      markup = BACK_MENU_MARKUP;
    } else if (data === 'menu:help') {
      text = '<b>ℹ️ Help &amp; Support</b>\n\nPaste a public TikTok or YouTube link.\nCommands: /start, /help, /stats, /cancel\nSupport: @sahilmairvi';
      markup = BACK_MENU_MARKUP;
    } else if (data === 'menu:developer') {
      text = '<b>👨‍💻 Developer</b>\n\nSAHIL OFFICIAL DOWNLOADER\nDeveloper: @sahilmairvi\nBuilt with Python, aiogram 3, yt-dlp, FFmpeg, and SQLite.';
      markup = BACK_MENU_MARKUP;
    }

    if (chatId && messageId) {
      await this.tgCall('editMessageText', {
        chat_id: chatId,
        message_id: messageId,
        text,
        parse_mode: 'HTML',
        reply_markup: markup,
      });
    }
    await this.tgCall('answerCallbackQuery', { callback_query_id: cb.id });
  }
}
