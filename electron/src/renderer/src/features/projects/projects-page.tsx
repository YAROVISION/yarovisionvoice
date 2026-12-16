import { useProjectActions, type ExportRecord, type LibraryRow } from './project-actions';
import { ProjectHandoff } from './project-handoff';
import {
  buildLongformPreflightRequest,
  fetchStoredProjectPreflight,
  runProjectPreflight,
} from './preflight-client';
import { ProjectPreflightDialog } from './project-preflight-panel';
import { DeliveryPackageDialog } from './delivery-package-dialog';
import { ProjectRevisionsDialog } from './project-revisions-dialog';
import type { DeliveryPackageRequest } from '@shared/api/delivery-package';
import type { RevisionKind } from '@shared/api/revisions';
import type { PreflightReport } from '@shared/api/preflight';
import { SecondarySidebar } from '@/components/workspace-sidebar';
import { WorkspaceHeader } from '@/components/app-shell/workspace-header';
import { useLongformSession, type Mode } from '../longform/longform-session';
import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate, useSearch } from '@tanstack/react-router';
import { dubProjectsQuery, longformProjectsQuery } from './project-queries';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  AudioLinesIcon,
  BookOpenIcon,
  DownloadIcon,
  FilmIcon,
  FingerprintIcon,
  FolderOpenIcon,
  MicIcon,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useDeleteProfile } from '@/hooks/use-profiles';
import { apiJson, describeError } from '@/lib/api/client';
import { useProfiles } from '@/hooks/use-profiles';
import { useHistory } from '@/hooks/use-history';
import {
  loadTranscriptions,
  subscribeTranscriptions,
  type TranscriptEntry,
} from '@shared/utils/transcriptionsStore';
import { preferredTranscript } from '@shared/utils/transcriptionFormat';
import { useDubSession } from '../dub/dub-session';
import { useHasStagedDubInputs } from '../dub/dub-input-selection';
import { timestamp } from './project-format';
import { renderRecipe, type RenderRecord } from './render-details';
import { LIBRARY_KINDS, countByFilter, matchesFilter, type Filter } from './library-filter';
import { ProjectsToolbar } from './projects-toolbar';
import { ProjectLibraryRows } from './project-library-rows';
import { ProjectsDeleteDialog } from './projects-delete-dialog';

export function ProjectsPage() {
  const hasStagedInputs = useHasStagedDubInputs();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const projectSearch = useSearch({
    strict: false,
    select: (search) => search.q ?? '',
  });
  const projectSearchSelection = useLocation({
    select: ({ state }) =>
      'projectSearchSelection' in state && typeof state.projectSearchSelection === 'string'
        ? state.projectSearchSelection
        : undefined,
  });
  const client = useQueryClient();
  const session = useDubSession();
  const longform = useLongformSession();
  const profiles = useProfiles();
  const deleteProfile = useDeleteProfile();
  const history = useHistory();
  const [transcripts, setTranscripts] = useState<TranscriptEntry[]>(loadTranscriptions);
  const [rename, setRename] = useState('');
  const searchInput = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState(projectSearch);
  const [filter, setFilter] = useState<Filter>('all');
  const [view, setView] = useState<'grid' | 'list'>('list');
  const [confirm, setConfirm] = useState<{
    id: string;
    kind: 'dub' | Mode;
    action: 'open' | 'rename';
  } | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [deleting, setDeleting] = useState<LibraryRow[] | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deletedCount, setDeletedCount] = useState(0);
  const cancelDelete = useRef<HTMLButtonElement>(null);
  const scrollRef = useRef<HTMLElement>(null);
  const [busy, setBusy] = useState(false);
  const [preflightTarget, setPreflightTarget] = useState<LibraryRow | null>(null);
  const [preflightReport, setPreflightReport] = useState<PreflightReport | null>(null);
  const [preflightLoading, setPreflightLoading] = useState(false);
  const [preflightError, setPreflightError] = useState<string | null>(null);
  const [deliveryTarget, setDeliveryTarget] = useState<{
    name: string;
    request: DeliveryPackageRequest;
  } | null>(null);
  const [revisionsTarget, setRevisionsTarget] = useState<{
    id: string;
    name: string;
    kind: RevisionKind;
    snapshot: Record<string, unknown> | null;
  } | null>(null);
  const pending = useRef(false);
  const projectLoad = useRef<AbortController | null>(null);
  useLayoutEffect(() => () => projectLoad.current?.abort(), []);
  const [error, setError] = useState<string | null>(null);
  const query = useQuery(dubProjectsQuery);
  const books = useQuery(longformProjectsQuery);
  const exports = useQuery({
    queryKey: ['export-history'],
    queryFn: ({ signal }) => apiJson<ExportRecord[]>('/export/history', { signal }),
  });
  const renders = useQuery({
    queryKey: ['longform-jobs'],
    queryFn: ({ signal }) => apiJson<{ jobs: RenderRecord[] }>('/longform/jobs', { signal }),
  });

  useEffect(() => {
    return subscribeTranscriptions(setTranscripts);
  }, []);

  useEffect(() => {
    setSearch(projectSearch);
    setFilter('all');
    setSelected(new Set());
  }, [projectSearch, projectSearchSelection]);

  const { locked, apply, requestDelete, deleteRows, useProfile, reuseTake, reveal } =
    useProjectActions({
      session,
      longform,
      client,
      navigate,
      t,
      confirm,
      rename,
      deleting,
      busy,
      setBusy,
      setError,
      setConfirm,
      setDeleting,
      setDeleteError,
      setDeletedCount,
      setSelected,
      pending,
      projectLoad,
      deleteProfile,
      profiles,
    });

  const rows = useMemo<LibraryRow[]>(() => {
    const result: LibraryRow[] = [];
    for (const project of query.data || []) {
      result.push({
        key: 'dub:' + project.id,
        id: project.id,
        name: project.name,
        kind: 'dub',
        projectKind: 'dub',
        subtitle: t('projects.dub_projects'),
        updatedAt: timestamp(project.updated_at),
      });
    }
    for (const project of books.data || []) {
      result.push({
        key: project.mode + ':' + project.id,
        id: project.id,
        name: project.name,
        kind: project.mode === 'stories' ? 'stories' : 'audiobooks',
        projectKind: project.mode,
        // The type label already says Stories or Audiobooks; no second copy of it.
        subtitle: '',
        updatedAt: timestamp(project.updatedAt),
      });
    }
    for (const profile of profiles.data || []) {
      result.push({
        key: 'profile:' + profile.id,
        id: profile.id,
        name: profile.name,
        kind: 'profiles',
        subtitle: t(
          profile.kind === 'design' ? 'projects.designed_voice' : 'projects.cloned_voice',
        ),
        updatedAt: timestamp(profile.created_at),
        profile,
      });
    }
    for (const transcript of transcripts) {
      result.push({
        key: 'transcript:' + transcript.id,
        id: String(transcript.id),
        name: preferredTranscript(transcript) || t('projects.transcription'),
        kind: 'transcripts',
        subtitle: transcript.language === 'unknown' ? '' : transcript.language,
        updatedAt: timestamp(transcript.timestamp),
        transcript,
      });
    }
    for (const take of history.data || []) {
      result.push({
        key: 'take:' + take.id,
        id: take.id,
        name: take.text || t('projects.generated_audio'),
        kind: 'history',
        subtitle: take.language || take.mode,
        updatedAt: timestamp(take.created_at),
        take,
      });
    }
    for (const record of exports.data || []) {
      result.push({
        key: 'export:' + record.id,
        id: record.id,
        name:
          record.filename || record.destination_path.split(/[\\/]/).pop() || t('projects.export'),
        kind: 'exports',
        subtitle: record.mode || '',
        updatedAt: timestamp(record.created_at),
        export: record,
      });
    }
    for (const render of renders.data?.jobs || []) {
      result.push({
        key: 'render:' + render.job_id,
        id: render.job_id,
        name: render.title || render.output,
        kind: render.type === 'story' ? 'stories' : 'audiobooks',
        subtitle: renderRecipe(render),
        updatedAt: timestamp(render.created_at),
        render,
      });
    }
    return result.sort((a, b) => b.updatedAt - a.updatedAt);
  }, [
    books.data,
    exports.data,
    history.data,
    profiles.data,
    query.data,
    renders.data,
    t,
    transcripts,
  ]);

  const counts = useMemo(() => countByFilter(rows.map((row) => row.kind)), [rows]);
  const visible = rows.filter((row) => {
    if (!matchesFilter(row.kind, filter)) return false;
    const term = search.trim().toLocaleLowerCase();
    return !term || `${row.name} ${row.subtitle}`.toLocaleLowerCase().includes(term);
  });
  const selectedRows = visible.filter((row) => selected.has(row.key));
  const filterItems: {
    id: Filter;
    label: string;
    icon: typeof FolderOpenIcon;
  }[] = [
    { id: 'all', label: t('projects.all_projects'), icon: FolderOpenIcon },
    { id: 'dub', label: t('projects.dub_projects'), icon: FilmIcon },
    { id: 'stories', label: t('projects.stories'), icon: AudioLinesIcon },
    { id: 'audiobooks', label: t('projects.audiobooks'), icon: BookOpenIcon },
    {
      id: 'profiles',
      label: t('projects.voice_profiles'),
      icon: FingerprintIcon,
    },
    { id: 'transcripts', label: t('projects.transcripts'), icon: MicIcon },
    { id: 'history', label: t('projects.history'), icon: AudioLinesIcon },
    { id: 'exports', label: t('projects.exports'), icon: DownloadIcon },
  ];
  const queryError = [
    query.error,
    books.error,
    profiles.error,
    history.error,
    exports.error,
    renders.error,
  ].find(Boolean);
  const failure = error || (queryError ? describeError(queryError) : null);

  const runRowPreflight = async (row: LibraryRow) => {
    if (!row.projectKind) return;
    setPreflightTarget(row);
    setPreflightReport(null);
    setPreflightError(null);
    setPreflightLoading(true);
    try {
      let report: PreflightReport;
      if (row.projectKind === 'dub') {
        report = await fetchStoredProjectPreflight(row.id);
      } else {
        const book = (books.data || []).find(
          (item) => item.id === row.id && item.mode === row.projectKind,
        );
        if (!book) {
          throw new Error(t('common.error'));
        }
        report = await runProjectPreflight(
          buildLongformPreflightRequest(book.mode, book.draft, book.name),
        );
      }
      setPreflightReport(report);
    } catch (cause) {
      setPreflightError(describeError(cause));
    } finally {
      setPreflightLoading(false);
    }
  };
  const openRowDelivery = (row: LibraryRow) => {
    if (!row.projectKind) return;
    if (row.projectKind === 'dub') {
      setDeliveryTarget({
        name: row.name,
        request: { kind: 'dub', project_id: row.id, project_name: row.name },
      });
      return;
    }
    const book = (books.data || []).find(
      (item) => item.id === row.id && item.mode === row.projectKind,
    );
    if (!book) return;
    const preflightReq = buildLongformPreflightRequest(book.mode, book.draft, book.name);
    setDeliveryTarget({
      name: row.name,
      request: {
        kind: book.mode,
        project_id: book.id,
        project_name: book.name,
        snapshot: preflightReq.snapshot,
      },
    });
  };
  const openRowRevisions = (row: LibraryRow) => {
    if (!row.projectKind) return;
    if (row.projectKind === 'dub') {
      setRevisionsTarget({
        id: row.id,
        name: row.name,
        kind: 'dub',
        snapshot: null,
      });
      return;
    }
    const book = (books.data || []).find(
      (item) => item.id === row.id && item.mode === row.projectKind,
    );
    if (!book) return;
    const preflightReq = buildLongformPreflightRequest(book.mode, book.draft, book.name);
    setRevisionsTarget({
      id: book.id,
      name: row.name,
      kind: book.mode,
      snapshot: preflightReq.snapshot,
    });
  };
  const loading =
    query.isPending ||
    books.isPending ||
    profiles.isPending ||
    history.isPending ||
    exports.isPending ||
    renders.isPending;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <WorkspaceHeader>
        <h1 className="text-sm font-medium">{t('projects.title')}</h1>
        <div className="ms-auto">
          <ProjectHandoff
            disabled={locked}
            selection={
              selectedRows.length === 1 && selectedRows[0].projectKind
                ? {
                    id: selectedRows[0].id,
                    kind: selectedRows[0].projectKind,
                    name: selectedRows[0].name,
                  }
                : undefined
            }
          />
        </div>
      </WorkspaceHeader>
      <div className="flex min-h-0 flex-1 @max-[40rem]:flex-col">
        <SecondarySidebar
          title={t('projects.title')}
          icon={FolderOpenIcon}
          variant="navigation"
          className="space-y-1"
        >
          {filterItems.map((item) => {
            const Icon = item.icon;
            return (
              <Fragment key={item.id}>
                {item.id === LIBRARY_KINDS[0] && (
                  <p className="px-2.5 pt-3 pb-1 text-[11px] font-medium text-muted-foreground">
                    {t('projects.library_group')}
                  </p>
                )}
                <Button
                  className="h-9 w-full justify-start gap-2.5 rounded-lg px-2.5 font-normal [&_svg]:text-muted-foreground"
                  variant={filter === item.id ? 'secondary' : 'ghost'}
                  aria-pressed={filter === item.id}
                  onClick={() => {
                    setFilter(item.id);
                    setSelected(new Set());
                  }}
                >
                  <Icon />
                  <span className="min-w-0 flex-1 truncate text-left">{item.label}</span>
                  <span className="rounded-md bg-background/45 px-1.5 py-0.5 text-[11px] tabular-nums text-muted-foreground">
                    {counts[item.id]}
                  </span>
                </Button>
              </Fragment>
            );
          })}
        </SecondarySidebar>
        <section ref={scrollRef} className="min-w-0 flex-1 overflow-y-auto p-6">
          <div className="mx-auto max-w-6xl space-y-5">
            <ProjectsToolbar
              searchInput={searchInput}
              t={t}
              search={search}
              setSearch={setSearch}
              setSelected={setSelected}
              view={view}
              setView={setView}
              visible={visible}
              locked={locked}
              selectedRows={selectedRows}
              requestDelete={requestDelete}
              deletedCount={deletedCount}
              failure={failure}
              error={error}
              setError={setError}
              queryError={queryError}
              query={query}
              books={books}
              profiles={profiles}
              history={history}
              exports={exports}
              renders={renders}
              loading={loading}
              rows={rows}
              filterItems={filterItems}
              filter={filter}
            />
            <ProjectLibraryRows
              visible={visible}
              t={t}
              view={view}
              locked={locked}
              selected={selected}
              setSelected={setSelected}
              setConfirm={setConfirm}
              useProfile={useProfile}
              navigate={navigate}
              reuseTake={reuseTake}
              reveal={reveal}
              setRename={setRename}
              requestDelete={requestDelete}
              confirm={confirm}
              rename={rename}
              apply={apply}
              hasStagedInputs={hasStagedInputs}
              busy={busy}
              scrollRef={scrollRef}
              onPreflight={(row) => void runRowPreflight(row)}
              onDelivery={(row) => openRowDelivery(row)}
              onRevisions={(row) => openRowRevisions(row)}
            />
          </div>
        </section>
      </div>
      <ProjectPreflightDialog
        open={preflightTarget !== null}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) setPreflightTarget(null);
        }}
        title={preflightTarget?.name}
        report={preflightReport}
        loading={preflightLoading}
        error={preflightError}
        onRecheck={preflightTarget ? () => void runRowPreflight(preflightTarget) : undefined}
        onIssueAction={() => {
          if (preflightTarget?.projectKind) {
            setConfirm({
              id: preflightTarget.id,
              kind: preflightTarget.projectKind,
              action: 'open',
            });
          }
          setPreflightTarget(null);
        }}
      />
      <DeliveryPackageDialog
        open={deliveryTarget !== null}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) setDeliveryTarget(null);
        }}
        projectName={deliveryTarget?.name ?? ''}
        baseRequest={deliveryTarget?.request ?? null}
      />
      <ProjectRevisionsDialog
        open={revisionsTarget !== null}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) setRevisionsTarget(null);
        }}
        projectId={revisionsTarget?.id ?? null}
        projectName={revisionsTarget?.name ?? ''}
        projectKind={revisionsTarget?.kind ?? 'dub'}
        snapshot={revisionsTarget?.snapshot ?? null}
      />
      <ProjectsDeleteDialog
        deleting={deleting}
        busy={busy}
        setDeleting={setDeleting}
        cancelDelete={cancelDelete}
        t={t}
        deleteError={deleteError}
        locked={locked}
        deleteRows={deleteRows}
      />
    </div>
  );
}
