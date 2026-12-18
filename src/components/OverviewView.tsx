import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { formatBytes, type NavSection, type SystemStatus } from '../types';

interface OverviewViewProps {
  status: SystemStatus | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
  onNavigate: (section: NavSection) => void;
}

const REPLY_FIXES = [
  {
    title: 'Clears stale webhooks before polling',
    detail: 'Calls delete_webhook(drop_pending_updates=True) on startup so Telegram stops routing messages to an old webhook instead of getUpdates.',
  },
  {
    title: 'Sanitizes and validates BOT_TOKEN',
    detail: 'Strips accidental whitespace or wrapping quotes from .env and verifies the @BotFather format immediately on launch without printing the token.',
  },
  {
    title: 'Explicit allowed_updates and deterministic router order',
    detail: 'Passes dp.resolve_used_update_types() and orders errors, core commands, admin panel, unauthorized rejection, downloads, and private-chat fallback cleanly.',
  },
  {
    title: 'No silent drops in middleware or errors',
    detail: 'Banned users, maintenance-mode pauses, expired buttons, and unexpected exceptions always receive a clear reply instead of silence.',
  },
  {
    title: 'Graceful 409 Conflict detection',
    detail: 'Detects when another bot instance is already polling with the same token and pauses cleanly instead of crashing in a tight loop.',
  },
];

function botStateSummary(state: SystemStatus['bot']['state']): {
  label: string;
  tone: 'ok' | 'warn' | 'err';
} {
  switch (state) {
    case 'running':
      return { label: 'Connected and polling', tone: 'ok' };
    case 'connecting':
      return { label: 'Connecting to Telegram', tone: 'warn' };
    case 'conflict':
      return { label: 'Paused (another instance active)', tone: 'warn' };
    case 'unauthorized':
      return { label: 'Rejected by Telegram (401)', tone: 'err' };
    case 'invalid_token':
      return { label: 'Invalid token format', tone: 'err' };
    case 'error':
      return { label: 'Connection error', tone: 'err' };
    default:
      return { label: 'Waiting for BOT_TOKEN secret', tone: 'warn' };
  }
}

export function OverviewView({
  status,
  loading,
  error,
  onRefresh,
  onNavigate,
}: OverviewViewProps) {
  if (loading && !status) {
    return (
      <div className="space-y-6" aria-busy="true">
        <div className="h-28 rounded-xl border border-slate-200 bg-white animate-pulse" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[0, 1, 2, 3].map((idx) => (
            <div key={idx} className="h-24 rounded-xl border border-slate-200 bg-white animate-pulse" />
          ))}
        </div>
        <div className="h-72 rounded-xl border border-slate-200 bg-white animate-pulse" />
      </div>
    );
  }

  if (error && !status) {
    return (
      <div className="rounded-xl border border-red-200 bg-white p-6">
        <div className="flex items-start gap-3">
          <XCircle className="w-5 h-5 text-red-700 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="space-y-2">
            <h2 className="text-base font-semibold text-slate-900">Could not load workspace details</h2>
            <p className="text-sm text-slate-600">{error}</p>
            <button
              type="button"
              onClick={onRefresh}
              className="mt-2 inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 transition-colors cursor-pointer"
            >
              <RefreshCw className="w-4 h-4" aria-hidden="true" />
              Retry
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (!status) return null;

  const botSummary = botStateSummary(status.bot.state);
  const runtimeRows = [
    {
      name: 'Telegram Bot Token',
      installed: status.bot.tokenConfigured && status.bot.state !== 'invalid_token' && status.bot.state !== 'unauthorized',
      statusText: status.bot.tokenConfigured ? botSummary.label : 'Not configured in Secrets',
      detail: status.bot.botUsername ? `@${status.bot.botUsername}` : 'Set BOT_TOKEN in Settings → Secrets',
      tone: status.bot.tokenConfigured ? botSummary.tone : ('warn' as const),
    },
    {
      name: 'Python Runtime',
      installed: status.runtime.python.installed,
      statusText: status.runtime.python.installed ? 'Available' : 'Missing',
      detail: status.runtime.python.version ?? 'Install Python 3.11+ on your VPS',
      tone: status.runtime.python.installed ? ('ok' as const) : ('err' as const),
    },
    {
      name: 'FFmpeg',
      installed: status.runtime.ffmpeg.installed,
      statusText: status.runtime.ffmpeg.installed ? 'Available' : 'Missing',
      detail: status.runtime.ffmpeg.version ? status.runtime.ffmpeg.version.split('Copyright')[0].trim() : 'Required for 720p/1080p merge and MP3',
      tone: status.runtime.ffmpeg.installed ? ('ok' as const) : ('err' as const),
    },
    {
      name: 'yt-dlp & pip',
      installed: status.runtime.ytDlp.installed && status.runtime.pip.installed,
      statusText: status.runtime.ytDlp.installed ? 'Available' : 'Not installed in web preview',
      detail: status.runtime.ytDlp.version ?? 'Install via pip install -r requirements.txt on your VPS',
      tone: status.runtime.ytDlp.installed ? ('ok' as const) : ('warn' as const),
    },
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1.5 max-w-2xl">
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            SAHIL OFFICIAL DOWNLOADER
          </h1>
          <p className="text-sm sm:text-base text-slate-600 leading-relaxed">
            Complete Python (aiogram 3, yt-dlp, FFmpeg, SQLite) Telegram bot for TikTok and YouTube downloads,
            with automated tests, interactive chat preview, and one-click ZIP export.
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-2 self-start sm:self-auto rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
          Refresh check
        </button>
      </div>

      {/* Security & Token Hygiene Notice (all-around hairline border, no thick left bar) */}
      <section
        aria-label="Bot token security notice"
        className="rounded-xl border border-amber-200 bg-amber-50/70 p-5 sm:p-6"
      >
        <div className="flex items-start gap-3.5">
          <AlertTriangle className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="space-y-2 min-w-0">
            <h2 className="text-base font-semibold text-slate-900">
              Action required: Rotate your exposed bot token
            </h2>
            <p className="text-sm text-slate-700 leading-relaxed max-w-3xl">
              For your security, the token pasted in chat was <strong>not</strong> saved into source code or project files.
              Open <span className="font-mono text-slate-900">@BotFather</span> in Telegram, run{' '}
              <span className="font-mono text-slate-900">/revoke</span> to issue a fresh token, then store it as{' '}
              <span className="font-mono text-slate-900">BOT_TOKEN</span> in AI Studio{' '}
              <strong>Settings → Secrets</strong> (for live menu replies here) or inside{' '}
              <span className="font-mono text-slate-900">.env</span> on your VPS (for full yt-dlp media downloads).
            </p>
            <div className="pt-1 flex flex-wrap items-center gap-4 text-sm">
              <button
                type="button"
                onClick={() => onNavigate('deploy')}
                className="inline-flex items-center gap-1.5 font-semibold text-amber-900 hover:text-amber-700 underline underline-offset-4 cursor-pointer"
              >
                Open step-by-step token guide
                <ArrowRight className="w-4 h-4" aria-hidden="true" />
              </button>
              <a
                href="/api/project/archive"
                download="sahil-official-downloader.zip"
                className="inline-flex items-center gap-1.5 font-medium text-slate-700 hover:text-slate-900"
              >
                <Download className="w-4 h-4" aria-hidden="true" />
                Download complete Python ZIP ({formatBytes(status.project.totalBytes)})
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* Single-elevation 4-column summary strip separated by hairline dividers */}
      <section aria-label="Project and database overview" className="rounded-xl border border-slate-200 bg-white">
        <div className="grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 divide-x divide-slate-200">
          <div className="p-5 space-y-1">
            <p className="text-xs font-medium text-slate-500">Bot source files</p>
            <p className="text-2xl font-bold font-mono tabular-nums text-slate-900">
              {status.project.fileCount}
            </p>
            <p className="text-xs text-slate-500 tabular-nums">
              {status.project.totalLines.toLocaleString()} lines · {formatBytes(status.project.totalBytes)}
            </p>
          </div>
          <div className="p-5 space-y-1">
            <p className="text-xs font-medium text-slate-500">Authorized admin</p>
            <p className="text-lg font-bold font-mono tabular-nums text-slate-900 truncate">
              {status.bot.adminIds.join(', ')}
            </p>
            <p className="text-xs text-slate-500 truncate">
              {status.bot.adminUsernames.length > 0
                ? status.bot.adminUsernames.map((u) => `@${u}`).join(', ')
                : 'ID match only'}{' '}
              · ID + username
            </p>
          </div>
          <div className="p-5 space-y-1">
            <p className="text-xs font-medium text-slate-500">Recorded users</p>
            <p className="text-2xl font-bold font-mono tabular-nums text-slate-900">
              {status.database.totalUsers.toLocaleString()}
            </p>
            <p className="text-xs text-slate-500">
              Maintenance: {status.database.maintenanceMode ? 'Enabled' : 'Off'}
            </p>
          </div>
          <div className="p-5 space-y-1">
            <p className="text-xs font-medium text-slate-500">Completed downloads</p>
            <p className="text-2xl font-bold font-mono tabular-nums text-slate-900">
              {status.database.totalDownloads.toLocaleString()}
            </p>
            <p className="text-xs text-slate-500 tabular-nums">
              TikTok {status.database.tiktokDownloads} · YouTube {status.database.youtubeDownloads}
            </p>
          </div>
        </div>
      </section>

      {/* Main 2-column content grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Runtime environment table */}
        <section className="xl:col-span-7 rounded-xl border border-slate-200 bg-white overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Environment check</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Live capabilities detected on this server host
              </p>
            </div>
            <span className="text-xs font-mono text-slate-500 tabular-nums whitespace-nowrap">
              Node {status.runtime.node.version}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-medium text-slate-500 bg-slate-50/70">
                  <th className="py-2.5 px-6 font-medium">Component</th>
                  <th className="py-2.5 px-4 font-medium">State</th>
                  <th className="py-2.5 px-6 font-medium">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {runtimeRows.map((row) => (
                  <tr key={row.name} className="hover:bg-slate-50/60 transition-colors">
                    <td className="py-3.5 px-6 font-medium text-slate-900 whitespace-nowrap">
                      {row.name}
                    </td>
                    <td className="py-3.5 px-4 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center gap-1.5 text-xs font-medium ${
                          row.tone === 'ok'
                            ? 'text-emerald-700'
                            : row.tone === 'warn'
                              ? 'text-amber-700'
                              : 'text-red-700'
                        }`}
                      >
                        {row.tone === 'ok' ? (
                          <CheckCircle2 className="w-4 h-4 shrink-0" aria-hidden="true" />
                        ) : row.tone === 'warn' ? (
                          <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
                        ) : (
                          <XCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
                        )}
                        {row.statusText}
                      </span>
                    </td>
                    <td className="py-3.5 px-6 text-xs text-slate-600 font-mono">
                      {row.detail}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="px-6 py-4 border-t border-slate-200 bg-slate-50/50 text-xs text-slate-600 leading-relaxed">
            {status.bot.message}
          </div>
        </section>

        {/* Why bots don't reply — built-in fixes */}
        <section className="xl:col-span-5 rounded-xl border border-slate-200 bg-white overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200">
            <h2 className="text-base font-semibold text-slate-900">Reply reliability fixes included</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Preventing silent Telegram bots out of the box
            </p>
          </div>
          <ol className="divide-y divide-slate-200">
            {REPLY_FIXES.map((item, idx) => (
              <li key={item.title} className="px-6 py-3.5 space-y-1">
                <p className="text-sm font-medium text-slate-900">
                  <span className="font-mono text-xs text-slate-400 mr-2 tabular-nums">
                    0{idx + 1}.
                  </span>
                  {item.title}
                </p>
                <p className="text-xs text-slate-600 leading-relaxed pl-6">{item.detail}</p>
              </li>
            ))}
          </ol>
        </section>
      </div>

      {/* Quick navigation strip */}
      <section className="rounded-xl border border-slate-200 bg-white divide-y md:divide-y-0 md:divide-x divide-slate-200 grid grid-cols-1 md:grid-cols-3">
        <button
          type="button"
          onClick={() => onNavigate('preview')}
          className="p-5 text-left hover:bg-slate-50 transition-colors cursor-pointer space-y-1.5"
        >
          <p className="text-sm font-semibold text-slate-900 flex items-center justify-between">
            Test interface and URL validator
            <ArrowRight className="w-4 h-4 text-slate-400" aria-hidden="true" />
          </p>
          <p className="text-xs text-slate-600 leading-relaxed">
            Try the exact welcome menu, inline buttons, commands, and live TikTok or YouTube URL validation.
          </p>
        </button>
        <button
          type="button"
          onClick={() => onNavigate('files')}
          className="p-5 text-left hover:bg-slate-50 transition-colors cursor-pointer space-y-1.5"
        >
          <p className="text-sm font-semibold text-slate-900 flex items-center justify-between">
            Inspect Python source files
            <ArrowRight className="w-4 h-4 text-slate-400" aria-hidden="true" />
          </p>
          <p className="text-xs text-slate-600 leading-relaxed">
            Browse and copy main.py, handlers, keyboards, services, SQLite repository, utils, and 16 unit tests.
          </p>
        </button>
        <button
          type="button"
          onClick={() => onNavigate('admin')}
          className="p-5 text-left hover:bg-slate-50 transition-colors cursor-pointer space-y-1.5"
        >
          <p className="text-sm font-semibold text-slate-900 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-sky-700" aria-hidden="true" />
              Review admin access rules
            </span>
            <ArrowRight className="w-4 h-4 text-slate-400" aria-hidden="true" />
          </p>
          <p className="text-xs text-slate-600 leading-relaxed">
            Confirm the strict ID 7666927782 and @sahilmairvi lock, admin commands, and SQLite tables.
          </p>
        </button>
      </section>
    </div>
  );
}
