import { useCallback, useEffect, useState } from 'react';
import {
  Download,
  FileCode2,
  LayoutDashboard,
  Menu,
  MessageSquare,
  Play,
  Rocket,
  ShieldCheck,
  X,
} from 'lucide-react';
import { AdminAccessView } from './components/AdminAccessView';
import { BotPreviewView } from './components/BotPreviewView';
import { DeployGuideView } from './components/DeployGuideView';
import { OverviewView } from './components/OverviewView';
import { ProjectFilesView } from './components/ProjectFilesView';
import { BOT_AVATAR_SRC, type BotFileEntry, type NavSection, type SystemStatus } from './types';

const NAV_ITEMS: ReadonlyArray<{
  id: NavSection;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'preview', label: 'Bot preview', icon: MessageSquare },
  { id: 'files', label: 'Project files', icon: FileCode2 },
  { id: 'admin', label: 'Admin access', icon: ShieldCheck },
  { id: 'deploy', label: 'Deploy guide', icon: Rocket },
];

export default function App() {
  const [section, setSection] = useState<NavSection>('overview');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [avatarFailed, setAvatarFailed] = useState(false);

  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState<string | null>(null);

  const [files, setFiles] = useState<BotFileEntry[]>([]);
  const [filesLoading, setFilesLoading] = useState(true);
  const [filesError, setFilesError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    setStatusLoading(true);
    setStatusError(null);
    try {
      const res = await fetch('/api/system/status', { cache: 'no-store' });
      if (!res.ok) throw new Error('Server returned an error while checking runtime status.');
      const data = (await res.json()) as SystemStatus;
      setStatus(data);
    } catch (err: unknown) {
      setStatusError(err instanceof Error ? err.message : 'Unable to reach workspace server.');
    } finally {
      setStatusLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
    fetch('/api/project/files', { cache: 'no-store' })
      .then(async (res) => {
        if (!res.ok) throw new Error('Could not load project file list.');
        return (await res.json()) as { files: BotFileEntry[] };
      })
      .then((data) => setFiles(data.files))
      .catch((err: unknown) =>
        setFilesError(err instanceof Error ? err.message : 'Could not load project files.'),
      )
      .finally(() => setFilesLoading(false));
  }, [loadStatus]);

  const activeNav = NAV_ITEMS.find((item) => item.id === section) ?? NAV_ITEMS[0];

  const handleSelectSection = (next: NavSection) => {
    setSection(next);
    setMobileNavOpen(false);
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex">
      {/* Desktop sidebar */}
      <aside className="hidden lg:flex lg:flex-col w-64 shrink-0 border-r border-slate-200 bg-white sticky top-0 h-screen">
        <div className="h-14 px-5 border-b border-slate-200 flex items-center gap-2.5">
          {!avatarFailed ? (
            <img
              src={BOT_AVATAR_SRC}
              alt="SAHIL OFFICIAL DOWNLOADER emblem"
              referrerPolicy="no-referrer"
              onError={() => setAvatarFailed(true)}
              className="w-7 h-7 rounded-md object-cover shrink-0 bg-slate-900"
            />
          ) : (
            <div className="w-7 h-7 rounded-md bg-slate-900 flex items-center justify-center shrink-0">
              <Play className="w-3.5 h-3.5 text-white" aria-hidden="true" />
            </div>
          )}
          <span className="font-display text-sm font-bold tracking-tight text-slate-900 truncate">
            SAHIL DOWNLOADER
          </span>
        </div>

        <nav aria-label="Workspace sections" className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = item.id === section;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleSelectSection(item.id)}
                aria-current={active ? 'page' : undefined}
                className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors whitespace-nowrap cursor-pointer ${
                  active
                    ? 'bg-sky-50 text-sky-900'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                <Icon
                  className={`w-4 h-4 shrink-0 ${active ? 'text-sky-700' : 'text-slate-400'}`}
                  aria-hidden="true"
                />
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-200 text-xs text-slate-500 space-y-1">
          <p className="font-medium text-slate-700">Python · aiogram 3 · yt-dlp</p>
          <p className="font-mono tabular-nums">Admin: @sahilmairvi</p>
        </div>
      </aside>

      {/* Mobile slide-over navigation */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={() => setMobileNavOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[80vw] bg-white border-r border-slate-200 flex flex-col h-full">
            <div className="h-14 px-4 border-b border-slate-200 flex items-center justify-between gap-2">
              <span className="font-display text-sm font-bold tracking-tight text-slate-900 truncate">
                SAHIL DOWNLOADER
              </span>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                aria-label="Close navigation menu"
                className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 cursor-pointer"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
            <nav aria-label="Mobile workspace sections" className="p-3 space-y-1">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = item.id === section;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleSelectSection(item.id)}
                    aria-current={active ? 'page' : undefined}
                    className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors whitespace-nowrap cursor-pointer ${
                      active
                        ? 'bg-sky-50 text-sky-900'
                        : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                    }`}
                  >
                    <Icon
                      className={`w-4 h-4 shrink-0 ${active ? 'text-sky-700' : 'text-slate-400'}`}
                      aria-hidden="true"
                    />
                    {item.label}
                  </button>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main workspace column */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 sticky top-0 z-20 bg-white/95 backdrop-blur-xs border-b border-slate-200 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden p-2 -ml-2 rounded-lg text-slate-600 hover:bg-slate-100 cursor-pointer"
            >
              <Menu className="w-5 h-5" aria-hidden="true" />
            </button>
            <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-sm min-w-0">
              <span className="text-slate-500 truncate hidden sm:inline">
                SAHIL OFFICIAL DOWNLOADER
              </span>
              <span className="text-slate-300 hidden sm:inline" aria-hidden="true">
                /
              </span>
              <span className="font-medium text-slate-900 truncate">{activeNav.label}</span>
            </nav>
          </div>

          <a
            href="/api/project/archive"
            download="sahil-official-downloader.zip"
            className="inline-flex items-center gap-2 rounded-lg bg-sky-700 hover:bg-sky-800 px-3.5 py-2 text-xs sm:text-sm font-medium text-white transition-colors whitespace-nowrap shrink-0"
          >
            <Download className="w-4 h-4" aria-hidden="true" />
            Download Bot ZIP
          </a>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 sm:py-8 max-w-6xl w-full mx-auto">
          {section === 'overview' && (
            <OverviewView
              status={status}
              loading={statusLoading}
              error={statusError}
              onRefresh={() => void loadStatus()}
              onNavigate={handleSelectSection}
            />
          )}
          {section === 'preview' && <BotPreviewView status={status} />}
          {section === 'files' && (
            <ProjectFilesView files={files} loading={filesLoading} error={filesError} />
          )}
          {section === 'admin' && <AdminAccessView status={status} />}
          {section === 'deploy' && <DeployGuideView />}
        </main>
      </div>
    </div>
  );
}
