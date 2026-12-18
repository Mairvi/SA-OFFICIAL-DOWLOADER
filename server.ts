import 'dotenv/config';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import express from 'express';
import { buildBotZipBuffer, listBotFiles, readBotFile } from './server/projectFiles.ts';
import { TelegramCompanionRunner } from './server/telegramBot.ts';
import { validateMediaUrl } from './server/urlValidator.ts';

interface BinaryProbe {
  installed: boolean;
  version: string | null;
}

function probeBinary(command: string, args: string[]): BinaryProbe {
  try {
    const out = execFileSync(command, args, {
      encoding: 'utf8',
      timeout: 2000,
      stdio: ['ignore', 'pipe', 'pipe'],
    }).trim();
    const firstLine = out.split('\n')[0]?.slice(0, 80) ?? null;
    return { installed: true, version: firstLine };
  } catch {
    return { installed: false, version: null };
  }
}

const runtimeCapabilities = {
  node: { installed: true, version: process.version },
  python: probeBinary('python3', ['--version']),
  ffmpeg: probeBinary('ffmpeg', ['-version']),
  ytDlp: probeBinary('yt-dlp', ['--version']),
  pip: probeBinary('python3', ['-m', 'pip', '--version']),
};

async function startServer(): Promise<void> {
  const app = express();
  const port = Number(process.env.PORT) || 3000;
  const isProd = process.env.NODE_ENV === 'production';

  app.disable('x-powered-by');
  app.use(express.json({ limit: '32kb' }));

  app.use((_req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
    next();
  });

  const botRunner = new TelegramCompanionRunner();
  void botRunner.start();

  app.get('/api/system/status', (_req, res) => {
    const files = listBotFiles();
    const counts = botRunner.getAnonymousAggregateCounts();
    res.json({
      bot: botRunner.getStatus(),
      runtime: runtimeCapabilities,
      project: {
        fileCount: files.length,
        totalLines: files.reduce((sum, file) => sum + file.lines, 0),
        totalBytes: files.reduce((sum, file) => sum + file.sizeBytes, 0),
        standardUploadLimitMb: 49,
        localApiUploadLimitMb: 2000,
        rateLimitSeconds: 8,
        maxConcurrentDownloads: 3,
      },
      database: counts ?? {
        totalUsers: 0,
        totalDownloads: 0,
        tiktokDownloads: 0,
        youtubeDownloads: 0,
        maintenanceMode: false,
      },
    });
  });

  app.get('/api/project/files', (_req, res) => {
    res.json({ files: listBotFiles() });
  });

  app.get('/api/project/file', (req, res) => {
    const requestedPath = typeof req.query.path === 'string' ? req.query.path : '';
    const record = readBotFile(requestedPath);
    if (!record) {
      res.status(404).json({ error: 'File not found.' });
      return;
    }
    res.json(record);
  });

  app.get('/api/project/archive', async (_req, res) => {
    try {
      const zipBuffer = await buildBotZipBuffer();
      res.setHeader('Content-Type', 'application/zip');
      res.setHeader('Content-Disposition', 'attachment; filename="sahil-official-downloader.zip"');
      res.setHeader('Cache-Control', 'no-store');
      res.send(zipBuffer);
    } catch {
      res.status(500).json({ error: 'Could not generate project archive.' });
    }
  });

  app.post('/api/validate-url', (req, res) => {
    const body = req.body as { url?: unknown } | null;
    const result = validateMediaUrl(body?.url);
    if (!result.ok) {
      res.status(400).json({ valid: false, error: result.error });
      return;
    }
    res.json({ valid: true, parsed: result.data });
  });

  if (isProd) {
    const distDir = path.resolve(process.cwd(), 'dist');
    app.use(express.static(distDir));
    app.use((_req, res) => {
      const indexFile = path.join(distDir, 'index.html');
      if (fs.existsSync(indexFile)) {
        res.sendFile(indexFile);
      } else {
        res.status(404).send('Build output not found.');
      }
    });
  } else {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  const server = app.listen(port, '0.0.0.0', () => {
    console.log(`SAHIL OFFICIAL DOWNLOADER workspace listening on http://0.0.0.0:${port}`);
  });

  const shutdown = () => {
    botRunner.stop();
    server.close(() => process.exit(0));
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

void startServer();
