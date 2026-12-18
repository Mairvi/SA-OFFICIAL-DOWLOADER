export type NavSection = 'overview' | 'preview' | 'files' | 'admin' | 'deploy';

export interface BinaryProbe {
  installed: boolean;
  version: string | null;
}

export interface SystemStatus {
  bot: {
    tokenConfigured: boolean;
    state:
      | 'not_configured'
      | 'invalid_token'
      | 'connecting'
      | 'running'
      | 'unauthorized'
      | 'conflict'
      | 'error';
    botUsername: string | null;
    message: string;
    adminIds: number[];
    adminUsernames: string[];
  };
  runtime: {
    node: BinaryProbe;
    python: BinaryProbe;
    ffmpeg: BinaryProbe;
    ytDlp: BinaryProbe;
    pip: BinaryProbe;
  };
  project: {
    fileCount: number;
    totalLines: number;
    totalBytes: number;
    standardUploadLimitMb: number;
    localApiUploadLimitMb: number;
    rateLimitSeconds: number;
    maxConcurrentDownloads: number;
  };
  database: {
    totalUsers: number;
    totalDownloads: number;
    tiktokDownloads: number;
    youtubeDownloads: number;
    maintenanceMode: boolean;
  };
}

export interface BotFileEntry {
  path: string;
  folder: string;
  language: string;
  summary: string;
  sizeBytes: number;
  lines: number;
}

export interface ValidatedMediaUrl {
  platform: 'youtube' | 'tiktok';
  label: string;
  originalUrl: string;
  normalizedUrl: string;
  host: string;
  mediaId: string | null;
  isShort: boolean;
  requiresRedirectResolution: boolean;
}

export const BOT_AVATAR_SRC = '/src/assets/images/bot_avatar_emblem_1797581252608.jpg';

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
