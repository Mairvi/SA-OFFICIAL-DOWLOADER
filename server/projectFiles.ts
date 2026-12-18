import fs from 'node:fs';
import path from 'node:path';
import JSZip from 'jszip';

export interface BotFileEntry {
  path: string;
  folder: string;
  language: string;
  summary: string;
  sizeBytes: number;
  lines: number;
}

interface AllowedFileSpec {
  path: string;
  folder: string;
  language: string;
  summary: string;
}

const BOT_DIR = path.resolve(process.cwd(), 'bot');

const ALLOWED_FILES: readonly AllowedFileSpec[] = [
  { path: 'main.py', folder: 'Root', language: 'python', summary: 'Entry point, webhook reset, startup lifecycle, and polling loop' },
  { path: 'config.py', folder: 'Root', language: 'python', summary: 'Environment validation and strict admin ID + username authorization' },
  { path: 'requirements.txt', folder: 'Root', language: 'text', summary: 'Pinned Python dependencies (aiogram 3, yt-dlp, aiosqlite, dotenv)' },
  { path: '.env.example', folder: 'Root', language: 'env', summary: 'Environment template with blank BOT_TOKEN and admin lock defaults' },
  { path: '.gitignore', folder: 'Root', language: 'text', summary: 'Excludes .env, virtual environments, temp downloads, and SQLite data' },
  { path: 'README.md', folder: 'Root', language: 'markdown', summary: 'Installation, BotFather setup, systemd VPS deployment, and troubleshooting' },
  { path: 'database/__init__.py', folder: 'database', language: 'python', summary: 'Database package exports' },
  { path: 'database/db.py', folder: 'database', language: 'python', summary: 'Async SQLite repository with parameterized queries and WAL mode' },
  { path: 'handlers/__init__.py', folder: 'handlers', language: 'python', summary: 'Handlers package marker' },
  { path: 'handlers/middlewares.py', folder: 'handlers', language: 'python', summary: 'User sync, ban enforcement, and maintenance mode guard middleware' },
  { path: 'handlers/start.py', folder: 'handlers', language: 'python', summary: '/start, /help, /stats, /cancel commands and main menu callbacks' },
  { path: 'handlers/download.py', folder: 'handlers', language: 'python', summary: 'URL detection, quality picker, throttled progress updates, and uploads' },
  { path: 'handlers/admin.py', folder: 'handlers', language: 'python', summary: 'Admin-only panel, stats, broadcast, ban/unban, and maintenance controls' },
  { path: 'handlers/errors.py', folder: 'handlers', language: 'python', summary: 'Global error handler preventing silent failures' },
  { path: 'keyboards/__init__.py', folder: 'keyboards', language: 'python', summary: 'Keyboards package marker' },
  { path: 'keyboards/inline.py', folder: 'keyboards', language: 'python', summary: 'Welcome menu and dynamic quality selection inline keyboards' },
  { path: 'keyboards/admin.py', folder: 'keyboards', language: 'python', summary: 'Admin panel and broadcast confirmation inline keyboards' },
  { path: 'services/__init__.py', folder: 'services', language: 'python', summary: 'Services package marker' },
  { path: 'services/downloader.py', folder: 'services', language: 'python', summary: 'yt-dlp + FFmpeg wrapper with redirect validation, DRM & size checks' },
  { path: 'services/queue_manager.py', folder: 'services', language: 'python', summary: 'Concurrency semaphore, bounded queue, cancel events, and pending store' },
  { path: 'services/rate_limiter.py', folder: 'services', language: 'python', summary: 'Bounded per-user cooldown rate limiter' },
  { path: 'utils/__init__.py', folder: 'utils', language: 'python', summary: 'Utilities package marker' },
  { path: 'utils/validators.py', folder: 'utils', language: 'python', summary: 'Strict host allowlist, URL normalization, and public-IP verification' },
  { path: 'utils/formatters.py', folder: 'utils', language: 'python', summary: 'HTML escaping, progress bars, durations, stats, and safe filenames' },
  { path: 'utils/cleanup.py', folder: 'utils', language: 'python', summary: 'Confined UUID temp directories and stale file cleanup' },
  { path: 'utils/filters.py', folder: 'utils', language: 'python', summary: 'IsAdminFilter restricting access to authorized Telegram ID and handle' },
  { path: 'utils/logging_setup.py', folder: 'utils', language: 'python', summary: 'Structured logging with automatic bot token redaction' },
  { path: 'tests/__init__.py', folder: 'tests', language: 'python', summary: 'Test package marker' },
  { path: 'tests/test_bot.py', folder: 'tests', language: 'python', summary: 'Automated 16-test unit suite covering security, queue, and SQLite' },
];

const ALLOWED_MAP = new Map<string, AllowedFileSpec>(ALLOWED_FILES.map((item) => [item.path, item]));

function resolveConfinedPath(relativePath: string): string | null {
  if (!ALLOWED_MAP.has(relativePath)) {
    return null;
  }
  const resolved = path.resolve(BOT_DIR, relativePath);
  const boundary = BOT_DIR.endsWith(path.sep) ? BOT_DIR : BOT_DIR + path.sep;
  if (!resolved.startsWith(boundary)) {
    return null;
  }
  return resolved;
}

export function listBotFiles(): BotFileEntry[] {
  const entries: BotFileEntry[] = [];
  for (const spec of ALLOWED_FILES) {
    const abs = resolveConfinedPath(spec.path);
    if (!abs || !fs.existsSync(abs)) continue;
    const content = fs.readFileSync(abs, 'utf8');
    const stat = fs.statSync(abs);
    entries.push({
      path: spec.path,
      folder: spec.folder,
      language: spec.language,
      summary: spec.summary,
      sizeBytes: stat.size,
      lines: content.length === 0 ? 0 : content.split('\n').length,
    });
  }
  return entries;
}

export function readBotFile(relativePath: string): { meta: BotFileEntry; content: string } | null {
  const spec = ALLOWED_MAP.get(relativePath);
  if (!spec) return null;
  const abs = resolveConfinedPath(relativePath);
  if (!abs || !fs.existsSync(abs)) return null;
  const content = fs.readFileSync(abs, 'utf8');
  const stat = fs.statSync(abs);
  return {
    meta: {
      path: spec.path,
      folder: spec.folder,
      language: spec.language,
      summary: spec.summary,
      sizeBytes: stat.size,
      lines: content.length === 0 ? 0 : content.split('\n').length,
    },
    content,
  };
}

export async function buildBotZipBuffer(): Promise<Buffer> {
  const zip = new JSZip();
  const root = zip.folder('sahil-official-downloader');
  if (!root) {
    throw new Error('Could not initialize ZIP archive.');
  }
  for (const spec of ALLOWED_FILES) {
    const abs = resolveConfinedPath(spec.path);
    if (!abs || !fs.existsSync(abs)) continue;
    const content = fs.readFileSync(abs, 'utf8');
    root.file(spec.path, content);
  }
  return zip.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE', compressionOptions: { level: 9 } });
}
