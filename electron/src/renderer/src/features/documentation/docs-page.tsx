import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { BookOpenTextIcon, SearchIcon } from 'lucide-react';
import { WorkspaceHeader } from '@/components/app-shell/workspace-header';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { apiJson, describeError } from '@/lib/api/client';
import { cn } from '@/lib/utils';

interface DocItem {
  path: string;
  title: string;
  lang: 'en' | 'uk';
  category: string;
}

interface DocContent {
  path: string;
  title: string;
  content: string;
}

function resolveDocLink(currentPath: string, href: string): string | null {
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(href)) return null;
  const [cleanHref] = href.split('#');
  if (!cleanHref || !cleanHref.endsWith('.md')) return null;
  const baseParts = currentPath.split('/').slice(0, -1);
  for (const part of cleanHref.split('/')) {
    if (!part || part === '.') continue;
    if (part === '..') {
      baseParts.pop();
    } else {
      baseParts.push(part);
    }
  }
  return baseParts.join('/');
}

function renderInline(
  text: string,
  currentPath: string,
  onOpenDoc: (path: string) => void,
): ReactNode[] {
  const nodes: ReactNode[] = [];
  const pattern = /(\[[^\]]+\]\([^)]+\)|`[^`]+`|\*\*[^*]+\*\*)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith('`')) {
      nodes.push(
        <code
          key={key++}
          className="rounded bg-muted px-1.5 py-0.5 font-mono text-[0.85em] text-foreground"
        >
          {token.slice(1, -1)}
        </code>,
      );
    } else if (token.startsWith('**')) {
      nodes.push(
        <strong key={key++} className="font-semibold text-foreground">
          {token.slice(2, -2)}
        </strong>,
      );
    } else {
      const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
      if (linkMatch) {
        const [, label, href] = linkMatch;
        const resolved = resolveDocLink(currentPath, href);
        if (resolved) {
          nodes.push(
            <button
              key={key++}
              type="button"
              onClick={() => onOpenDoc(resolved)}
              className="font-medium text-primary underline underline-offset-4 hover:opacity-80"
            >
              {label}
            </button>,
          );
        } else if (/^https?:\/\//.test(href)) {
          nodes.push(
            <a
              key={key++}
              href={href}
              target="_blank"
              rel="noreferrer"
              className="font-medium text-primary underline underline-offset-4 hover:opacity-80"
            >
              {label}
            </a>,
          );
        } else {
          nodes.push(<span key={key++}>{label}</span>);
        }
      }
    }
    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

function MarkdownView({
  content,
  currentPath,
  onOpenDoc,
}: {
  content: string;
  currentPath: string;
  onOpenDoc: (path: string) => void;
}) {
  const lines = content.split(/\r?\n/);
  const blocks: ReactNode[] = [];
  let i = 0;
  let key = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (line.trim().startsWith('```')) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i++;
      }
      i++;
      blocks.push(
        <pre
          key={key++}
          className="overflow-x-auto rounded-lg border border-border/60 bg-muted/60 p-3 font-mono text-xs leading-relaxed text-foreground"
        >
          <code>{codeLines.join('\n')}</code>
        </pre>,
      );
      continue;
    }

    if (line.trim().startsWith('|') && i + 1 < lines.length && lines[i + 1].includes('---')) {
      const parseRow = (row: string) =>
        row
          .trim()
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((cell) => cell.trim());
      const headers = parseRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        rows.push(parseRow(lines[i]));
        i++;
      }
      blocks.push(
        <div key={key++} className="overflow-x-auto rounded-lg border border-border/60">
          <table className="w-full border-collapse text-left text-sm">
            <thead className="bg-muted/50 text-xs uppercase text-muted-foreground">
              <tr>
                {headers.map((h, idx) => (
                  <th key={idx} className="border-b border-border/60 px-3 py-2 font-medium">
                    {renderInline(h, currentPath, onOpenDoc)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rIdx) => (
                <tr key={rIdx} className="border-b border-border/40 last:border-b-0">
                  {row.map((cell, cIdx) => (
                    <td key={cIdx} className="px-3 py-2 align-top text-foreground/90">
                      {renderInline(cell, currentPath, onOpenDoc)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    if (heading) {
      const level = heading[1].length;
      const text = heading[2].trim();
      const cls =
        level === 1
          ? 'text-2xl font-semibold tracking-tight text-foreground pt-1'
          : level === 2
            ? 'text-lg font-semibold text-foreground pt-3 border-b border-border/50 pb-1'
            : 'text-base font-semibold text-foreground pt-2';
      blocks.push(
        <div key={key++} className={cls}>
          {renderInline(text, currentPath, onOpenDoc)}
        </div>,
      );
      i++;
      continue;
    }

    if (line.trim().startsWith('>')) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i++;
      }
      blocks.push(
        <blockquote
          key={key++}
          className="border-l-2 border-primary/60 bg-muted/30 py-1.5 pl-3 pr-2 text-sm text-muted-foreground"
        >
          {renderInline(quoteLines.join(' '), currentPath, onOpenDoc)}
        </blockquote>,
      );
      continue;
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*]\s+/, ''));
        i++;
      }
      blocks.push(
        <ul key={key++} className="list-disc space-y-1 pl-5 text-sm leading-relaxed text-foreground/90">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, currentPath, onOpenDoc)}</li>
          ))}
        </ul>,
      );
      continue;
    }

    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ''));
        i++;
      }
      blocks.push(
        <ol key={key++} className="list-decimal space-y-1 pl-5 text-sm leading-relaxed text-foreground/90">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item, currentPath, onOpenDoc)}</li>
          ))}
        </ol>,
      );
      continue;
    }

    if (!line.trim() || line.trim() === '---') {
      if (line.trim() === '---') {
        blocks.push(<hr key={key++} className="border-border/50" />);
      }
      i++;
      continue;
    }

    blocks.push(
      <p key={key++} className="text-sm leading-relaxed text-foreground/90">
        {renderInline(line, currentPath, onOpenDoc)}
      </p>,
    );
    i++;
  }

  return <div className="space-y-3">{blocks}</div>;
}

export function DocsPage() {
  const { t, i18n } = useTranslation();
  const defaultLang: 'en' | 'uk' = i18n.language?.startsWith('uk') ? 'uk' : 'en';
  const [lang, setLang] = useState<'en' | 'uk'>(defaultLang);
  const [selectedPath, setSelectedPath] = useState<string>(
    defaultLang === 'uk' ? 'uk/README.md' : 'README.md',
  );
  const [search, setSearch] = useState('');

  useEffect(() => {
    setSelectedPath((prev) => {
      if (lang === 'uk' && !prev.startsWith('uk/')) return 'uk/README.md';
      if (lang === 'en' && prev.startsWith('uk/')) return 'README.md';
      return prev;
    });
  }, [lang]);

  const docsList = useQuery({
    queryKey: ['docs-list', lang],
    queryFn: ({ signal }) => apiJson<{ items: DocItem[] }>(`/api/docs?lang=${lang}`, { signal }),
    staleTime: 60_000,
  });

  const docContent = useQuery({
    queryKey: ['docs-content', selectedPath],
    queryFn: ({ signal }) =>
      apiJson<DocContent>(`/api/docs/content?path=${encodeURIComponent(selectedPath)}`, { signal }),
    staleTime: 60_000,
  });

  const filteredItems = useMemo(() => {
    const items = docsList.data?.items ?? [];
    const q = search.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.path.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q),
    );
  }, [docsList.data?.items, search]);

  const handleOpenDoc = (path: string) => {
    setLang(path.startsWith('uk/') ? 'uk' : 'en');
    setSelectedPath(path);
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <WorkspaceHeader>
        <h1 className="text-sm font-semibold text-foreground">{t('docs.title')}</h1>
      </WorkspaceHeader>
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 p-4 md:grid-cols-[280px_1fr]">
        <aside className="flex min-h-0 flex-col gap-3 rounded-xl border border-border/60 bg-card/50 p-3">
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              size="sm"
              variant={lang === 'uk' ? 'default' : 'outline'}
              className="flex-1"
              onClick={() => setLang('uk')}
            >
              {t('docs.languageUk')}
            </Button>
            <Button
              type="button"
              size="sm"
              variant={lang === 'en' ? 'default' : 'outline'}
              className="flex-1"
              onClick={() => setLang('en')}
            >
              {t('docs.languageEn')}
            </Button>
          </div>
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute left-2.5 top-2.5 size-3.5 text-muted-foreground" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t('docs.search')}
              className="h-8 pl-8 text-xs"
              aria-label={t('docs.search')}
            />
          </div>
          <div className="min-h-0 flex-1 space-y-1 overflow-y-auto pr-1">
            {filteredItems.map((item) => (
              <button
                key={item.path}
                type="button"
                onClick={() => setSelectedPath(item.path)}
                className={cn(
                  'flex w-full flex-col rounded-lg px-2.5 py-1.5 text-left transition-colors',
                  selectedPath === item.path
                    ? 'bg-primary/12 text-foreground'
                    : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground',
                )}
              >
                <span className="truncate text-xs font-medium">{item.title}</span>
                <span className="truncate font-mono text-[10px] opacity-70">{item.path}</span>
              </button>
            ))}
          </div>
        </aside>

        <main className="min-h-0 overflow-y-auto rounded-xl border border-border/60 bg-card/40 p-6">
          {docContent.isPending ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <BookOpenTextIcon className="size-4 animate-pulse" />
              <span>{t('docs.loading')}</span>
            </div>
          ) : docContent.isError ? (
            <p className="text-sm text-destructive">
              {t('docs.error')}: {describeError(docContent.error)}
            </p>
          ) : docContent.data ? (
            <MarkdownView
              content={docContent.data.content}
              currentPath={docContent.data.path}
              onOpenDoc={handleOpenDoc}
            />
          ) : null}
        </main>
      </div>
    </div>
  );
}
