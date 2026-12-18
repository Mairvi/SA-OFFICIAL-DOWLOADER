import { useState, type FormEvent } from 'react';
import {
  CheckCircle2,
  Play,
  RotateCcw,
  Send,
  Shield,
  User,
  XCircle,
} from 'lucide-react';
import { BOT_AVATAR_SRC, type SystemStatus, type ValidatedMediaUrl } from '../types';

interface InlineButton {
  label: string;
  action: string;
}

interface ChatMessage {
  id: number;
  sender: 'bot' | 'user';
  text: string;
  buttons?: InlineButton[][];
}

interface BotPreviewViewProps {
  status: SystemStatus | null;
}

const WELCOME_TEXT = [
  '👋 Welcome to SAHIL OFFICIAL DOWNLOADER!',
  '',
  '🎬 Download TikTok & YouTube videos easily.',
  '⚡ Fast processing',
  '🔥 High-quality downloads',
  '💎 Easy to use',
].join('\n');

const MAIN_MENU_BUTTONS: InlineButton[][] = [
  [
    { label: '🎵 TikTok Downloader', action: 'menu:tiktok' },
    { label: '▶️ YouTube Downloader', action: 'menu:youtube' },
  ],
  [
    { label: '📊 My Statistics', action: 'menu:stats' },
    { label: 'ℹ️ Help & Support', action: 'menu:help' },
  ],
  [{ label: '👨‍💻 Developer', action: 'menu:developer' }],
];

const BACK_BUTTON: InlineButton[][] = [[{ label: '⬅️ Back to Menu', action: 'menu:home' }]];

const SAMPLE_URLS = [
  { label: 'YouTube watch', url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' },
  { label: 'YouTube Shorts', url: 'https://www.youtube.com/shorts/abcdefghijk' },
  { label: 'TikTok video', url: 'https://www.tiktok.com/@creator/video/7123456789012345678' },
  { label: 'TikTok short', url: 'https://vm.tiktok.com/ZM8abcdef/' },
  { label: 'Blocked host test', url: 'http://127.0.0.1/watch?v=dQw4w9WgXcQ' },
];

export function BotPreviewView({ status }: BotPreviewViewProps) {
  const [role, setRole] = useState<'user' | 'admin'>('user');
  const [avatarFailed, setAvatarFailed] = useState(false);
  const [input, setInput] = useState('');
  const [validating, setValidating] = useState(false);
  const [lastCheck, setLastCheck] = useState<
    { ok: true; data: ValidatedMediaUrl } | { ok: false; error: string } | null
  >(null);
  const [messages, setMessages] = useState<ChatMessage[]>([
    { id: 1, sender: 'bot', text: WELCOME_TEXT, buttons: MAIN_MENU_BUTTONS },
  ]);

  const maxMb = status?.project.standardUploadLimitMb ?? 49;

  const appendMessages = (...items: Omit<ChatMessage, 'id'>[]) => {
    setMessages((prev) => {
      let nextId = prev.length > 0 ? prev[prev.length - 1].id + 1 : 1;
      const mapped = items.map((item) => ({ ...item, id: nextId++ }));
      return [...prev.slice(-24), ...mapped];
    });
  };

  const resetChat = () => {
    setMessages([{ id: 1, sender: 'bot', text: WELCOME_TEXT, buttons: MAIN_MENU_BUTTONS }]);
    setLastCheck(null);
  };

  const handleAction = (action: string) => {
    if (action === 'menu:home') {
      appendMessages({ sender: 'bot', text: WELCOME_TEXT, buttons: MAIN_MENU_BUTTONS });
      return;
    }
    if (action === 'menu:tiktok') {
      appendMessages({
        sender: 'bot',
        text:
          '🎵 TikTok Downloader\n\nSend any public TikTok video link:\n• https://www.tiktok.com/@username/video/...\n• https://vm.tiktok.com/...\n• https://vt.tiktok.com/...\n\nThen pick No Watermark or With Watermark when available.',
        buttons: BACK_BUTTON,
      });
      return;
    }
    if (action === 'menu:youtube') {
      appendMessages({
        sender: 'bot',
        text:
          `▶️ YouTube Downloader\n\nSend any public YouTube video or Shorts link:\n• https://www.youtube.com/watch?v=...\n• https://youtu.be/...\n• https://www.youtube.com/shorts/...\n\nAvailable options: 360p, 480p, 720p, 1080p (when available) and MP3 Audio up to ${maxMb} MB.`,
        buttons: BACK_BUTTON,
      });
      return;
    }
    if (action === 'menu:stats') {
      const db = status?.database;
      appendMessages({
        sender: 'bot',
        text:
          '📊 Your Statistics\nSAHIL OFFICIAL DOWNLOADER\n\n' +
          `• Total Downloads: ${db?.totalDownloads ?? 0}\n` +
          `• TikTok Downloads: ${db?.tiktokDownloads ?? 0}\n` +
          `• YouTube Downloads: ${db?.youtubeDownloads ?? 0}\n` +
          '• MP3 Extractions: 0\n\n(Preview reads anonymous workspace totals only.)',
        buttons: BACK_BUTTON,
      });
      return;
    }
    if (action === 'menu:help') {
      appendMessages({
        sender: 'bot',
        text:
          'ℹ️ Help & Support — SAHIL OFFICIAL DOWNLOADER\n\n' +
          'Commands:\n• /start — Open the main menu\n• /help — Show help guide\n• /stats — View your statistics\n• /cancel — Cancel current download\n\n' +
          `Limits:\n• Max upload size: ${maxMb} MB (up to 2,000 MB with Local Bot API)\n• Max duration: 60 minutes\n• Cooldown: 8 seconds\n\nSupport: @sahilmairvi`,
        buttons: BACK_BUTTON,
      });
      return;
    }
    if (action === 'menu:developer') {
      appendMessages({
        sender: 'bot',
        text:
          '👨‍💻 Developer Information\n\n• Bot: SAHIL OFFICIAL DOWNLOADER\n• Developer: @sahilmairvi\n• Support: @sahilmairvi\n\nBuilt with Python, aiogram 3, yt-dlp, FFmpeg, and SQLite.',
        buttons: BACK_BUTTON,
      });
      return;
    }
    if (action.startsWith('quality:')) {
      const label = action.slice('quality:'.length);
      appendMessages({
        sender: 'bot',
        text:
          `Selected option: ${label}\n\n` +
          'In production (python main.py), the bot now queues your job, downloads into a unique temp directory with yt-dlp, merges/converts via FFmpeg, streams live progress updates, uploads directly to Telegram, and deletes the temporary folder automatically.',
        buttons: BACK_BUTTON,
      });
      return;
    }
    if (action === 'adm:stats') {
      appendMessages({
        sender: 'bot',
        text:
          '🛡 Admin Statistics\n\n' +
          `• Total Users: ${status?.database.totalUsers ?? 0}\n` +
          `• Total Downloads: ${status?.database.totalDownloads ?? 0}\n` +
          `• TikTok: ${status?.database.tiktokDownloads ?? 0} · YouTube: ${status?.database.youtubeDownloads ?? 0}\n` +
          `• Maintenance Mode: ${status?.database.maintenanceMode ? 'ENABLED' : 'DISABLED'}`,
        buttons: [[{ label: '⬅️ Back to Admin Panel', action: 'adm:home' }]],
      });
      return;
    }
    if (action === 'adm:home') {
      handleCommand('/admin');
      return;
    }
    if (action.startsWith('adm:')) {
      appendMessages({
        sender: 'bot',
        text:
          'This admin action runs exclusively inside the real Telegram bot after verifying numeric ID 7666927782 and username @sahilmairvi. The browser preview never modifies users or sends broadcasts.',
        buttons: [[{ label: '⬅️ Back to Admin Panel', action: 'adm:home' }]],
      });
    }
  };

  const handleCommand = (cmd: string) => {
    const normalized = cmd.toLowerCase().split(/\s+/)[0];
    if (normalized === '/start') {
      handleAction('menu:home');
    } else if (normalized === '/help') {
      handleAction('menu:help');
    } else if (normalized === '/stats') {
      handleAction('menu:stats');
    } else if (normalized === '/cancel') {
      appendMessages({ sender: 'bot', text: 'ℹ️ You do not have an active download to cancel.' });
    } else if (normalized === '/admin') {
      if (role !== 'admin') {
        appendMessages({
          sender: 'bot',
          text: '⛔ Access denied. Admin commands are restricted to the authorized administrator.',
        });
      } else {
        appendMessages({
          sender: 'bot',
          text:
            '🛡 Admin Panel — SAHIL OFFICIAL DOWNLOADER\n\n' +
            `• Users: ${status?.database.totalUsers ?? 0}\n` +
            `• Downloads: ${status?.database.totalDownloads ?? 0}\n` +
            `• Maintenance: ${status?.database.maintenanceMode ? 'ON' : 'OFF'}\n\n` +
            'Commands: /adminstats · /broadcast · /ban · /unban · /maintenance',
          buttons: [
            [
              { label: '📊 Statistics', action: 'adm:stats' },
              { label: '📥 Recent Downloads', action: 'adm:recent' },
            ],
            [{ label: '📢 Broadcast Message', action: 'adm:broadcast' }],
            [
              { label: '🚫 Ban User', action: 'adm:ban' },
              { label: '✅ Unban User', action: 'adm:unban' },
            ],
            [{ label: '🟠 Toggle Maintenance', action: 'adm:maintenance' }],
          ],
        });
      }
    } else {
      appendMessages({
        sender: 'bot',
        text: 'ℹ️ Unknown command. Use /start, /help, /stats, or /cancel — or paste a TikTok or YouTube link.',
        buttons: MAIN_MENU_BUTTONS,
      });
    }
  };

  const submitText = async (raw: string) => {
    const trimmed = raw.trim();
    if (!trimmed) return;
    setInput('');
    appendMessages({ sender: 'user', text: trimmed });

    if (trimmed.startsWith('/')) {
      handleCommand(trimmed);
      return;
    }

    if (/^https?:\/\//i.test(trimmed) || /^(javascript|file|ftp):/i.test(trimmed)) {
      setValidating(true);
      try {
        const res = await fetch('/api/validate-url', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: trimmed }),
        });
        const data = (await res.json()) as
          | { valid: true; parsed: ValidatedMediaUrl }
          | { valid: false; error: string };
        if (!data.valid) {
          setLastCheck({ ok: false, error: data.error });
          appendMessages({ sender: 'bot', text: `⚠️ ${data.error}` });
          return;
        }
        setLastCheck({ ok: true, data: data.parsed });
        const qualityButtons: InlineButton[][] =
          data.parsed.platform === 'youtube'
            ? [
                [{ label: '🎬 360p MP4', action: 'quality:360p MP4' }],
                [{ label: '🎬 480p MP4', action: 'quality:480p MP4' }],
                [{ label: '🎬 720p MP4', action: 'quality:720p MP4' }],
                [{ label: '🎬 1080p MP4', action: 'quality:1080p MP4' }],
                [{ label: '🎵 MP3 Audio (192k)', action: 'quality:MP3 Audio (192k)' }],
                [{ label: '✖️ Cancel', action: 'menu:home' }],
              ]
            : [
                [{ label: '✨ No Watermark (HD)', action: 'quality:TikTok No Watermark' }],
                [{ label: '💧 With Watermark', action: 'quality:TikTok With Watermark' }],
                [{ label: '✖️ Cancel', action: 'menu:home' }],
              ];
        appendMessages({
          sender: 'bot',
          text:
            `${data.parsed.platform === 'tiktok' ? '🎵' : '▶️'} ${data.parsed.label} validated\n\n` +
            `• Host: ${data.parsed.host}\n` +
            `• ID: ${data.parsed.mediaId ?? 'Resolved on fetch'}\n` +
            `• Normalized: ${data.parsed.normalizedUrl}\n\n` +
            'Select a download option (in Python production, yt-dlp displays title, duration, and thumbnail first and lists only available qualities):',
          buttons: qualityButtons,
        });
      } catch {
        appendMessages({ sender: 'bot', text: '⚠️ Could not reach the URL validator endpoint.' });
      } finally {
        setValidating(false);
      }
      return;
    }

    appendMessages({
      sender: 'bot',
      text: '📎 Send a public TikTok or YouTube link to test validation, or choose an option below:',
      buttons: MAIN_MENU_BUTTONS,
    });
  };

  const onFormSubmit = (event: FormEvent) => {
    event.preventDefault();
    void submitText(input);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Bot interface preview
          </h1>
          <p className="text-sm text-slate-600">
            Interactive Telegram layout preview paired with the real server-side URL validator.
            Does not execute media downloads or bypass Telegram admin authentication.
          </p>
        </div>

        <div className="flex items-center gap-1 p-1 bg-slate-200/70 rounded-lg self-start sm:self-auto shrink-0">
          <button
            type="button"
            onClick={() => setRole('user')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap cursor-pointer ${
              role === 'user' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <User className="w-3.5 h-3.5" aria-hidden="true" />
            Standard user
          </button>
          <button
            type="button"
            onClick={() => setRole('admin')}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap cursor-pointer ${
              role === 'admin' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Shield className="w-3.5 h-3.5" aria-hidden="true" />
            Admin view
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Telegram chat preview window */}
        <div className="lg:col-span-7 rounded-xl border border-slate-200 bg-white overflow-hidden flex flex-col">
          <div className="px-4 py-3 border-b border-slate-200 bg-slate-900 text-white flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              {!avatarFailed ? (
                <img
                  src={BOT_AVATAR_SRC}
                  alt="SAHIL OFFICIAL DOWNLOADER bot emblem"
                  referrerPolicy="no-referrer"
                  onError={() => setAvatarFailed(true)}
                  className="w-9 h-9 rounded-full object-cover shrink-0 bg-slate-800"
                />
              ) : (
                <div className="w-9 h-9 rounded-full bg-sky-700 flex items-center justify-center shrink-0">
                  <Play className="w-4 h-4 text-white" aria-hidden="true" />
                </div>
              )}
              <div className="min-w-0">
                <p className="text-sm font-semibold truncate">SAHIL OFFICIAL DOWNLOADER</p>
                <p className="text-xs text-slate-300 truncate">
                  {status?.bot.botUsername ? `@${status.bot.botUsername}` : 'Interface preview'} ·{' '}
                  {role === 'admin' ? 'Viewing as 7666927782' : 'Viewing as user'}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={resetChat}
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
              Reset
            </button>
          </div>

          <div className="bg-slate-100/90 p-4 space-y-3 h-[460px] overflow-y-auto">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${msg.sender === 'user' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-[88%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed whitespace-pre-wrap break-words ${
                    msg.sender === 'user'
                      ? 'bg-sky-700 text-white'
                      : 'bg-white text-slate-900 border border-slate-200'
                  }`}
                >
                  {msg.text}
                </div>
                {msg.buttons && (
                  <div className="mt-1.5 w-full max-w-[88%] space-y-1">
                    {msg.buttons.map((row, rIdx) => (
                      <div key={rIdx} className={`grid gap-1 ${row.length >= 2 ? 'grid-cols-2' : 'grid-cols-1'}`}>
                        {row.map((btn) => (
                          <button
                            key={btn.label}
                            type="button"
                            onClick={() => handleAction(btn.action)}
                            className="rounded-lg bg-slate-800/90 hover:bg-slate-800 text-white text-xs font-medium px-2.5 py-2 transition-colors truncate cursor-pointer"
                          >
                            {btn.label}
                          </button>
                        ))}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <form onSubmit={onFormSubmit} className="p-3 border-t border-slate-200 bg-white flex items-center gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Paste a YouTube or TikTok URL, or type /start, /admin…"
              aria-label="Message or URL to test"
              className="flex-1 min-w-0 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={validating || !input.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-700 hover:bg-sky-800 disabled:opacity-50 px-4 py-2 text-sm font-medium text-white transition-colors whitespace-nowrap shrink-0 cursor-pointer disabled:cursor-not-allowed"
            >
              <Send className="w-4 h-4" aria-hidden="true" />
              {validating ? 'Checking' : 'Send'}
            </button>
          </form>
        </div>

        {/* Right helper column: commands, sample URLs, validator output */}
        <div className="lg:col-span-5 space-y-6">
          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Quick commands</h2>
            <div className="flex flex-wrap gap-2">
              {['/start', '/help', '/stats', '/cancel', '/admin'].map((cmd) => (
                <button
                  key={cmd}
                  type="button"
                  onClick={() => void submitText(cmd)}
                  className="rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 px-3 py-1.5 text-xs font-mono font-medium text-slate-800 transition-colors cursor-pointer"
                >
                  {cmd}
                </button>
              ))}
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200">
              <h2 className="text-sm font-semibold text-slate-900">Test sample URLs</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Sent to POST /api/validate-url (same allowlist as validators.py)
              </p>
            </div>
            <div className="divide-y divide-slate-200">
              {SAMPLE_URLS.map((sample) => (
                <button
                  key={sample.url}
                  type="button"
                  onClick={() => void submitText(sample.url)}
                  className="w-full px-5 py-3 text-left hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  <p className="text-xs font-medium text-slate-900">{sample.label}</p>
                  <p className="text-xs font-mono text-slate-500 truncate mt-0.5">{sample.url}</p>
                </button>
              ))}
            </div>
          </section>

          {lastCheck && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-2.5">
              <div className="flex items-center gap-2">
                {lastCheck.ok ? (
                  <>
                    <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" aria-hidden="true" />
                    <h2 className="text-sm font-semibold text-emerald-800">URL accepted</h2>
                  </>
                ) : (
                  <>
                    <XCircle className="w-4 h-4 text-red-700 shrink-0" aria-hidden="true" />
                    <h2 className="text-sm font-semibold text-red-800">URL rejected</h2>
                  </>
                )}
              </div>
              {lastCheck.ok ? (
                <dl className="grid grid-cols-3 gap-y-1.5 text-xs">
                  <dt className="text-slate-500">Platform</dt>
                  <dd className="col-span-2 font-mono text-slate-900">{lastCheck.data.label}</dd>
                  <dt className="text-slate-500">Host</dt>
                  <dd className="col-span-2 font-mono text-slate-900">{lastCheck.data.host}</dd>
                  <dt className="text-slate-500">Media ID</dt>
                  <dd className="col-span-2 font-mono text-slate-900">{lastCheck.data.mediaId ?? 'Pending redirect'}</dd>
                  <dt className="text-slate-500">Redirect hop</dt>
                  <dd className="col-span-2 font-mono text-slate-900">
                    {lastCheck.data.requiresRedirectResolution ? 'Verified hop-by-hop' : 'Direct'}
                  </dd>
                </dl>
              ) : (
                <p className="text-xs text-slate-700 leading-relaxed">{lastCheck.error}</p>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
