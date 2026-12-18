import { useEffect, useMemo, useState } from 'react';
import { Check, Copy, Download, FileCode2, FolderOpen, Search } from 'lucide-react';
import { formatBytes, type BotFileEntry } from '../types';
import { copyToClipboard } from '../utils/clipboard';

interface ProjectFilesViewProps {
  files: BotFileEntry[];
  loading: boolean;
  error: string | null;
}

export function ProjectFilesView({ files, loading, error }: ProjectFilesViewProps) {
  const [search, setSearch] = useState('');
  const [selectedPath, setSelectedPath] = useState<string>('main.py');
  const [content, setContent] = useState<string>('');
  const [activeMeta, setActiveMeta] = useState<BotFileEntry | null>(null);
  const [fileLoading, setFileLoading] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return files;
    return files.filter(
      (f) => f.path.toLowerCase().includes(q) || f.summary.toLowerCase().includes(q),
    );
  }, [files, search]);

  const grouped = useMemo(() => {
    const map = new Map<string, BotFileEntry[]>();
    for (const file of filtered) {
      const list = map.get(file.folder) ?? [];
      list.push(file);
      map.set(file.folder, list);
    }
    return Array.from(map.entries());
  }, [filtered]);

  useEffect(() => {
    if (!selectedPath) return;
    let cancelled = false;
    setFileLoading(true);
    setFileError(null);
    setCopied(false);

    fetch(`/api/project/file?path=${encodeURIComponent(selectedPath)}`)
      .then(async (res) => {
        if (!res.ok) throw new Error('Could not load file contents.');
        return (await res.json()) as { meta: BotFileEntry; content: string };
      })
      .then((data) => {
        if (cancelled) return;
        setActiveMeta(data.meta);
        setContent(data.content);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setFileError(err instanceof Error ? err.message : 'Failed to load file.');
      })
      .finally(() => {
        if (!cancelled) setFileLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedPath]);

  const handleCopy = async () => {
    if (!content) return;
    const ok = await copyToClipboard(content);
    if (ok) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    }
  };

  if (loading && files.length === 0) {
    return <div className="h-96 rounded-xl border border-slate-200 bg-white animate-pulse" />;
  }

  if (error && files.length === 0) {
    return (
      <div className="rounded-xl border border-red-200 bg-white p-6 text-sm text-red-700">
        {error}
      </div>
    );
  }

  const lines = content ? content.split('\n') : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Project files</h1>
          <p className="text-sm text-slate-600 tabular-nums">
            {files.length} files inside <span className="font-mono text-slate-800">bot/</span> · ready for local or VPS execution
          </p>
        </div>
        <a
          href="/api/project/archive"
          download="sahil-official-downloader.zip"
          className="inline-flex items-center gap-2 self-start sm:self-auto rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
        >
          <Download className="w-4 h-4" aria-hidden="true" />
          Download all as ZIP
        </a>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden grid grid-cols-1 lg:grid-cols-12 min-h-[600px]">
        {/* File tree */}
        <aside className="lg:col-span-4 xl:col-span-3 border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col">
          <div className="p-3 border-b border-slate-200">
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter files…"
                aria-label="Filter project files"
                className="w-full rounded-lg border border-slate-200 bg-slate-50 pl-9 pr-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:bg-white focus:border-sky-600 focus:outline-none"
              />
            </div>
          </div>

          <div className="overflow-y-auto max-h-[300px] lg:max-h-[620px] p-2 space-y-3">
            {grouped.length === 0 ? (
              <p className="px-3 py-6 text-xs text-slate-500 text-center">
                No files match “{search}”.
              </p>
            ) : (
              grouped.map(([folder, items]) => (
                <div key={folder} className="space-y-0.5">
                  <p className="px-2.5 py-1 text-xs font-medium text-slate-500 flex items-center gap-1.5">
                    <FolderOpen className="w-3.5 h-3.5 text-slate-400" aria-hidden="true" />
                    {folder === 'Root' ? 'sahil-official-downloader' : `${folder}/`}
                  </p>
                  {items.map((item) => {
                    const active = item.path === selectedPath;
                    const shortName = item.path.includes('/') ? item.path.split('/').pop() : item.path;
                    return (
                      <button
                        key={item.path}
                        type="button"
                        onClick={() => setSelectedPath(item.path)}
                        className={`w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition-colors cursor-pointer ${
                          active
                            ? 'bg-sky-50 text-sky-900 font-semibold'
                            : 'text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        <span className="inline-flex items-center gap-1.5 min-w-0">
                          <FileCode2 className="w-3.5 h-3.5 shrink-0 text-slate-400" aria-hidden="true" />
                          <span className="font-mono truncate">{shortName}</span>
                        </span>
                        <span className="text-[11px] font-mono text-slate-400 tabular-nums shrink-0">
                          {item.lines}L
                        </span>
                      </button>
                    );
                  })}
                </div>
              ))
            )}
          </div>
        </aside>

        {/* Code viewer */}
        <div className="lg:col-span-8 xl:col-span-9 flex flex-col min-w-0">
          <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 bg-slate-50/70">
            <div className="min-w-0">
              <p className="text-sm font-mono font-medium text-slate-900 truncate">
                {activeMeta?.path ?? selectedPath}
              </p>
              {activeMeta && (
                <p className="text-xs text-slate-500 mt-0.5 tabular-nums">
                  {activeMeta.summary} · {activeMeta.lines} lines · {formatBytes(activeMeta.sizeBytes)}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => void handleCopy()}
              disabled={!content}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-slate-800 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-700" aria-hidden="true" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" aria-hidden="true" />
                  Copy file
                </>
              )}
            </button>
          </div>

          <div className="flex-1 overflow-auto bg-slate-950 text-slate-100 max-h-[620px]">
            {fileLoading ? (
              <div className="p-6 text-xs font-mono text-slate-400">Loading {selectedPath}…</div>
            ) : fileError ? (
              <div className="p-6 text-xs text-red-300">{fileError}</div>
            ) : (
              <pre className="p-4 text-xs leading-6 font-mono">
                <code>
                  {lines.map((line, index) => (
                    <div key={index} className="table-row">
                      <span className="table-cell select-none pr-4 text-right text-slate-500 tabular-nums w-10">
                        {index + 1}
                      </span>
                      <span className="table-cell whitespace-pre">{line || ' '}</span>
                    </div>
                  ))}
                </code>
              </pre>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
