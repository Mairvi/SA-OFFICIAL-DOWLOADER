import { Database, Lock, ShieldCheck } from 'lucide-react';
import type { SystemStatus } from '../types';

interface AdminAccessViewProps {
  status: SystemStatus | null;
}

const ADMIN_COMMANDS = [
  { command: '/admin', description: 'Opens the interactive inline admin panel with live summary counters and buttons.' },
  { command: '/adminstats', description: 'Displays total users, active users (24h and 7d), banned count, downloads by platform, MP3 count, failures, and active queue jobs.' },
  { command: '/broadcast <message>', description: 'Previews the announcement and asks for explicit confirmation before sending plain text to all non-banned users with flood backoff.' },
  { command: '/ban <user_id> [reason]', description: 'Blocks a numeric Telegram user ID from using the bot. Refuses to ban any configured administrator ID.' },
  { command: '/unban <user_id>', description: 'Restores access for a previously banned user ID and clears the stored ban reason.' },
  { command: '/maintenance [on|off]', description: 'Toggles or explicitly sets maintenance mode. Regular users receive a clear pause notice while the admin retains full access.' },
];

const SCHEMA_TABLES = [
  {
    table: 'users',
    columns: 'user_id (PK), username, first_name, last_name, is_banned, ban_reason, created_at, last_active_at',
    purpose: 'Tracks every user interacting with the bot, last activity timestamps for 24h/7d counts, and ban status.',
  },
  {
    table: 'downloads',
    columns: 'id (PK), user_id (FK), platform, media_type, quality, title, media_id, file_size_bytes, duration_seconds, status, error_message, created_at',
    purpose: 'Records completed, failed, and cancelled TikTok/YouTube video and MP3 downloads with foreign key to users.',
  },
  {
    table: 'bot_settings',
    columns: 'key (PK), value, updated_at',
    purpose: 'Persists runtime bot settings such as maintenance_mode across restarts.',
  },
];

export function AdminAccessView({ status }: AdminAccessViewProps) {
  const adminIds = status?.bot.adminIds ?? [7666927782];
  const adminUsernames = status?.bot.adminUsernames ?? ['sahilmairvi'];

  return (
    <div className="space-y-8">
      <div className="space-y-1 max-w-2xl">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Admin access and data</h1>
        <p className="text-sm text-slate-600 leading-relaxed">
          All administrative controls, user lists, broadcasts, and bans operate strictly inside Telegram
          after verifying your account. This web preview exposes no public user-management endpoints or personal user data.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white divide-y md:divide-y-0 md:divide-x divide-slate-200 grid grid-cols-1 md:grid-cols-3">
        <div className="p-5 space-y-1.5">
          <p className="text-xs font-medium text-slate-500 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-sky-700" aria-hidden="true" />
            Required numeric Telegram ID
          </p>
          <p className="text-xl font-bold font-mono tabular-nums text-slate-900">
            {adminIds.join(', ')}
          </p>
          <p className="text-xs text-slate-600">
            Immutable account identifier set via <span className="font-mono">ADMIN_IDS</span>.
          </p>
        </div>

        <div className="p-5 space-y-1.5">
          <p className="text-xs font-medium text-slate-500 flex items-center gap-1.5">
            <Lock className="w-4 h-4 text-sky-700" aria-hidden="true" />
            Required active username
          </p>
          <p className="text-xl font-bold font-mono text-slate-900">
            {adminUsernames.length > 0 ? adminUsernames.map((u) => `@${u}`).join(', ') : 'Not restricted'}
          </p>
          <p className="text-xs text-slate-600">
            Verified alongside the ID (never accepted alone, since usernames can change on Telegram).
          </p>
        </div>

        <div className="p-5 space-y-1.5">
          <p className="text-xs font-medium text-slate-500 flex items-center gap-1.5">
            <Database className="w-4 h-4 text-sky-700" aria-hidden="true" />
            SQLite engine
          </p>
          <p className="text-xl font-bold text-slate-900">WAL mode</p>
          <p className="text-xs text-slate-600">
            Parameterized queries only, stored in <span className="font-mono">bot/data/bot_data.db</span>.
          </p>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200">
          <h2 className="text-base font-semibold text-slate-900">Admin-only Telegram commands</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Any other Telegram account receives an access-denied reply on both commands and inline buttons.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-xs text-slate-500">
                <th className="py-2.5 px-6 font-medium whitespace-nowrap">Command</th>
                <th className="py-2.5 px-6 font-medium">Behavior</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {ADMIN_COMMANDS.map((row) => (
                <tr key={row.command} className="hover:bg-slate-50/60 transition-colors">
                  <td className="py-3.5 px-6 font-mono text-xs font-medium text-slate-900 whitespace-nowrap">
                    {row.command}
                  </td>
                  <td className="py-3.5 px-6 text-xs text-slate-600 leading-relaxed">
                    {row.description}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200">
          <h2 className="text-base font-semibold text-slate-900">SQLite schema summary</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Automatically created on first launch by database/db.py
          </p>
        </div>
        <div className="divide-y divide-slate-200">
          {SCHEMA_TABLES.map((item) => (
            <div key={item.table} className="px-6 py-4 space-y-1.5">
              <p className="text-sm font-mono font-semibold text-slate-900">{item.table}</p>
              <p className="text-xs font-mono text-slate-600 break-words">{item.columns}</p>
              <p className="text-xs text-slate-600">{item.purpose}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
