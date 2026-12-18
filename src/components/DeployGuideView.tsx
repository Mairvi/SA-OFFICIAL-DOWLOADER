import { useState } from 'react';
import { Check, Copy, Download } from 'lucide-react';
import { copyToClipboard } from '../utils/clipboard';

type OsTab = 'ubuntu' | 'macos' | 'windows';

const ENV_TEMPLATE = `BOT_TOKEN=
ADMIN_IDS=7666927782
ADMIN_USERNAMES=sahilmairvi
BOT_NAME=SAHIL OFFICIAL DOWNLOADER
DEVELOPER_HANDLE=@sahilmairvi
SUPPORT_HANDLE=@sahilmairvi
MAX_FILE_SIZE_MB=49
MAX_DURATION_SECONDS=3600
MAX_CONCURRENT_DOWNLOADS=3
RATE_LIMIT_SECONDS=8`;

const INSTALL_COMMANDS: Record<OsTab, string> = {
  ubuntu: `sudo apt update && sudo apt install -y python3 python3-venv python3-pip ffmpeg unzip
unzip sahil-official-downloader.zip
cd sahil-official-downloader
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
# Edit .env and paste your new BOT_TOKEN from @BotFather, then run:
python main.py`,
  macos: `brew install python@3.11 ffmpeg
unzip sahil-official-downloader.zip
cd sahil-official-downloader
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and paste your new BOT_TOKEN from @BotFather, then run:
python main.py`,
  windows: `winget install Python.Python.3.11 Gyan.FFmpeg
Expand-Archive sahil-official-downloader.zip -DestinationPath .
cd sahil-official-downloader
py -3.11 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and paste your new BOT_TOKEN from @BotFather, then run:
python main.py`,
};

const SYSTEMD_UNIT = `[Unit]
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
WantedBy=multi-user.target`;

const SYSTEMD_ENABLE = `sudo useradd -r -m -s /bin/bash sahilbot
sudo mkdir -p /opt/sahil-downloader/data /opt/sahil-downloader/tmp_downloads
sudo chown -R sahilbot:sahilbot /opt/sahil-downloader
sudo systemctl daemon-reload
sudo systemctl enable --now sahil-downloader
sudo journalctl -u sahil-downloader -f`;

const MAINTENANCE_COMMANDS = `# Run all 16 automated unit tests
python3 -m unittest discover -s tests -v

# Keep yt-dlp current when YouTube or TikTok changes layouts
.venv/bin/pip install --upgrade yt-dlp
sudo systemctl restart sahil-downloader`;

function CodeBlock({ id, code, label }: { id: string; code: string; label: string }) {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const handleCopy = async () => {
    const ok = await copyToClipboard(code);
    if (ok) {
      setCopiedId(id);
      window.setTimeout(() => setCopiedId(null), 1800);
    }
  };

  return (
    <div className="rounded-lg overflow-hidden border border-slate-800 bg-slate-950">
      <div className="px-4 py-2 bg-slate-900 border-b border-slate-800 flex items-center justify-between gap-2">
        <span className="text-xs font-mono text-slate-300">{label}</span>
        <button
          type="button"
          onClick={() => void handleCopy()}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-300 hover:text-white transition-colors cursor-pointer whitespace-nowrap"
        >
          {copiedId === id ? (
            <>
              <Check className="w-3.5 h-3.5 text-emerald-400" aria-hidden="true" />
              Copied
            </>
          ) : (
            <>
              <Copy className="w-3.5 h-3.5" aria-hidden="true" />
              Copy
            </>
          )}
        </button>
      </div>
      <pre className="p-4 text-xs leading-6 font-mono text-slate-100 overflow-x-auto">
        <code>{code}</code>
      </pre>
    </div>
  );
}

export function DeployGuideView() {
  const [osTab, setOsTab] = useState<OsTab>('ubuntu');

  return (
    <div className="space-y-8 max-w-4xl">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Deploy and connect token
          </h1>
          <p className="text-sm text-slate-600 leading-relaxed">
            Follow these steps to issue a fresh Telegram token, install dependencies, and run the bot continuously on a VPS.
          </p>
        </div>
        <a
          href="/api/project/archive"
          download="sahil-official-downloader.zip"
          className="inline-flex items-center gap-2 self-start sm:self-auto rounded-lg bg-sky-700 hover:bg-sky-800 px-4 py-2 text-sm font-medium text-white transition-colors whitespace-nowrap shrink-0"
        >
          <Download className="w-4 h-4" aria-hidden="true" />
          Download ZIP
        </a>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-200">
        <section className="p-6 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            01. Rotate and configure your BotFather token
          </h2>
          <ol className="list-decimal list-inside space-y-1.5 text-sm text-slate-600 leading-relaxed">
            <li>
              Open <span className="font-mono text-slate-900">@BotFather</span> in Telegram and run{' '}
              <span className="font-mono text-slate-900">/revoke</span> on your bot so the previously pasted token can no longer be used.
            </li>
            <li>
              Copy the newly generated token and paste it strictly into your private{' '}
              <span className="font-mono text-slate-900">.env</span> file on your server (or{' '}
              <strong>Settings → Secrets</strong> in AI Studio to test live replies here).
            </li>
            <li>
              Run only one polling instance at a time — if both your VPS and the preview run with the same token, Telegram reports a 409 Conflict and the preview pauses automatically.
            </li>
          </ol>
          <CodeBlock id="env" code={ENV_TEMPLATE} label=".env" />
        </section>

        <section className="p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-semibold text-slate-900">
              02. Install Python, FFmpeg, and run locally
            </h2>
            <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-lg">
              {(
                [
                  { id: 'ubuntu', label: 'Ubuntu / Debian' },
                  { id: 'macos', label: 'macOS' },
                  { id: 'windows', label: 'Windows' },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setOsTab(tab.id)}
                  className={`px-3 py-1 text-xs font-medium rounded-md transition-colors whitespace-nowrap cursor-pointer ${
                    osTab === tab.id ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>
          <CodeBlock
            id={`install-${osTab}`}
            code={INSTALL_COMMANDS[osTab]}
            label={osTab === 'windows' ? 'PowerShell' : 'bash'}
          />
        </section>

        <section className="p-6 space-y-4">
          <h2 className="text-base font-semibold text-slate-900">
            03. Production Ubuntu VPS deployment (systemd)
          </h2>
          <p className="text-sm text-slate-600 leading-relaxed">
            Run the bot under a dedicated non-root user with automatic restarts and restricted filesystem write paths.
          </p>
          <CodeBlock
            id="systemd"
            code={SYSTEMD_UNIT}
            label="/etc/systemd/system/sahil-downloader.service"
          />
          <CodeBlock id="enable" code={SYSTEMD_ENABLE} label="Enable and inspect logs" />
        </section>

        <section className="p-6 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            04. Large files (&gt; 50 MB), tests, and updates
          </h2>
          <p className="text-sm text-slate-600 leading-relaxed">
            Telegram&apos;s default cloud Bot API limits bot uploads to 50 MB (capped at 49 MB by default for safety).
            To support files up to 2,000 MB, run the official self-hosted Telegram Bot API Server locally and set{' '}
            <span className="font-mono text-slate-900">LOCAL_BOT_API_URL=http://127.0.0.1:8081</span> and{' '}
            <span className="font-mono text-slate-900">MAX_FILE_SIZE_MB=500</span> in <span className="font-mono text-slate-900">.env</span>.
          </p>
          <CodeBlock id="maint" code={MAINTENANCE_COMMANDS} label="Tests & maintenance" />
          <p className="text-xs text-slate-500 pt-1">
            Use only for authorized, publicly accessible, non-DRM content and respect copyright and platform terms.
          </p>
        </section>
      </div>
    </div>
  );
}
