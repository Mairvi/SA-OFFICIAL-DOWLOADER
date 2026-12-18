import net from 'node:net';

export type MediaPlatform = 'youtube' | 'tiktok';

export interface ValidatedMediaUrl {
  platform: MediaPlatform;
  label: string;
  originalUrl: string;
  normalizedUrl: string;
  host: string;
  mediaId: string | null;
  isShort: boolean;
  requiresRedirectResolution: boolean;
}

const MAX_URL_LENGTH = 2048;

const YOUTUBE_HOSTS = new Set([
  'youtube.com',
  'www.youtube.com',
  'm.youtube.com',
  'youtu.be',
  'music.youtube.com',
]);

const TIKTOK_HOSTS = new Set([
  'tiktok.com',
  'www.tiktok.com',
  'm.tiktok.com',
  'vm.tiktok.com',
  'vt.tiktok.com',
]);

const TIKTOK_SHORT_HOSTS = new Set(['vm.tiktok.com', 'vt.tiktok.com']);

const YOUTUBE_ID_RE = /^[A-Za-z0-9_-]{11}$/;
const TIKTOK_VIDEO_PATH_RE = /^\/@[A-Za-z0-9._-]{1,64}\/video\/(\d{5,25})\/?$/;
const TIKTOK_ALT_PATH_RE = /^\/(?:t\/([A-Za-z0-9_-]{4,32})|v\/(\d{5,25})(?:\.html)?)\/?$/;
const TIKTOK_SHORT_PATH_RE = /^\/([A-Za-z0-9_-]{4,32})\/?$/;
const URL_EXTRACT_RE = /https?:\/\/[^\s<>'"`]+/i;
const CONTROL_OR_SPACE_RE = /[\x00-\x20\x7f]/;

export function extractFirstUrl(text: string): string | null {
  if (!text) return null;
  const match = URL_EXTRACT_RE.exec(text.trim());
  if (!match) return null;
  return match[0].replace(/[.,);!?\]}>]+$/, '');
}

export function validateMediaUrl(
  rawUrl: unknown,
): { ok: true; data: ValidatedMediaUrl } | { ok: false; error: string } {
  if (typeof rawUrl !== 'string' || !rawUrl.trim()) {
    return { ok: false, error: 'Please provide a TikTok or YouTube link.' };
  }

  const candidate = rawUrl.trim();
  if (candidate.length > MAX_URL_LENGTH) {
    return { ok: false, error: 'The link is too long. Please paste a direct video URL.' };
  }
  if (CONTROL_OR_SPACE_RE.test(candidate)) {
    return { ok: false, error: 'The link contains whitespace or invalid control characters.' };
  }

  let parsed: URL;
  try {
    parsed = new URL(candidate);
  } catch {
    return { ok: false, error: 'Could not parse that link. Include https:// and try again.' };
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return { ok: false, error: 'Only http:// and https:// links are supported.' };
  }
  if (parsed.username || parsed.password) {
    return { ok: false, error: 'Links containing embedded credentials are not permitted.' };
  }
  if (
    parsed.port &&
    !((parsed.protocol === 'http:' && parsed.port === '80') || (parsed.protocol === 'https:' && parsed.port === '443'))
  ) {
    return { ok: false, error: 'Custom ports are not permitted.' };
  }

  const host = parsed.hostname.toLowerCase().replace(/\.$/, '').replace(/^\[|\]$/g, '');
  if (!host || net.isIP(host) !== 0) {
    return { ok: false, error: 'Please provide a standard youtube.com, youtu.be, or tiktok.com link.' };
  }

  if (YOUTUBE_HOSTS.has(host)) {
    return parseYoutube(candidate, host, parsed);
  }
  if (TIKTOK_HOSTS.has(host)) {
    return parseTiktok(candidate, host, parsed.pathname);
  }

  return {
    ok: false,
    error: 'Unsupported host. Only public TikTok and YouTube (including Shorts) links are supported.',
  };
}

function parseYoutube(
  originalUrl: string,
  host: string,
  parsed: URL,
): { ok: true; data: ValidatedMediaUrl } | { ok: false; error: string } {
  const cleanPath = parsed.pathname.replace(/\/+$/, '');
  let videoId: string | null = null;
  let isShort = false;

  if (host === 'youtu.be') {
    const seg = cleanPath.replace(/^\/+/, '').split('/')[0] ?? '';
    if (YOUTUBE_ID_RE.test(seg)) videoId = seg;
  } else if (cleanPath === '/watch') {
    const v = parsed.searchParams.get('v') ?? '';
    if (YOUTUBE_ID_RE.test(v)) videoId = v;
  } else if (cleanPath.startsWith('/shorts/')) {
    const seg = cleanPath.slice('/shorts/'.length).split('/')[0] ?? '';
    if (YOUTUBE_ID_RE.test(seg)) {
      videoId = seg;
      isShort = true;
    }
  } else if (cleanPath.startsWith('/embed/')) {
    const seg = cleanPath.slice('/embed/'.length).split('/')[0] ?? '';
    if (YOUTUBE_ID_RE.test(seg)) videoId = seg;
  } else if (cleanPath.startsWith('/live/')) {
    const seg = cleanPath.slice('/live/'.length).split('/')[0] ?? '';
    if (YOUTUBE_ID_RE.test(seg)) videoId = seg;
  }

  if (!videoId) {
    return {
      ok: false,
      error: 'Send a direct YouTube video or Shorts link. Playlists and channels are not supported.',
    };
  }

  return {
    ok: true,
    data: {
      platform: 'youtube',
      label: isShort ? 'YouTube Shorts' : 'YouTube Video',
      originalUrl,
      normalizedUrl: isShort
        ? `https://www.youtube.com/shorts/${videoId}`
        : `https://www.youtube.com/watch?v=${videoId}`,
      host,
      mediaId: videoId,
      isShort,
      requiresRedirectResolution: false,
    },
  };
}

function parseTiktok(
  originalUrl: string,
  host: string,
  pathname: string,
): { ok: true; data: ValidatedMediaUrl } | { ok: false; error: string } {
  if (TIKTOK_SHORT_HOSTS.has(host)) {
    const match = TIKTOK_SHORT_PATH_RE.exec(pathname);
    if (!match) {
      return { ok: false, error: 'Please send a valid TikTok share link.' };
    }
    return {
      ok: true,
      data: {
        platform: 'tiktok',
        label: 'TikTok Short Link',
        originalUrl,
        normalizedUrl: `https://${host}/${match[1]}/`,
        host,
        mediaId: match[1] ?? null,
        isShort: true,
        requiresRedirectResolution: true,
      },
    };
  }

  const videoMatch = TIKTOK_VIDEO_PATH_RE.exec(pathname);
  if (videoMatch) {
    return {
      ok: true,
      data: {
        platform: 'tiktok',
        label: 'TikTok Video',
        originalUrl,
        normalizedUrl: `https://www.tiktok.com${pathname.replace(/\/+$/, '')}`,
        host,
        mediaId: videoMatch[1] ?? null,
        isShort: false,
        requiresRedirectResolution: false,
      },
    };
  }

  const altMatch = TIKTOK_ALT_PATH_RE.exec(pathname);
  if (altMatch) {
    if (altMatch[1]) {
      return {
        ok: true,
        data: {
          platform: 'tiktok',
          label: 'TikTok Short Link',
          originalUrl,
          normalizedUrl: `https://www.tiktok.com/t/${altMatch[1]}/`,
          host,
          mediaId: altMatch[1],
          isShort: true,
          requiresRedirectResolution: true,
        },
      };
    }
    return {
      ok: true,
      data: {
        platform: 'tiktok',
        label: 'TikTok Video',
        originalUrl,
        normalizedUrl: `https://www.tiktok.com/v/${altMatch[2]}.html`,
        host,
        mediaId: altMatch[2] ?? null,
        isShort: false,
        requiresRedirectResolution: true,
      },
    };
  }

  return {
    ok: false,
    error: 'Send a direct TikTok video link (e.g. tiktok.com/@user/video/... or vm.tiktok.com/...).',
  };
}
