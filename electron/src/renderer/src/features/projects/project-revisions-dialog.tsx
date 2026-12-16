import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  GitCompareArrowsIcon,
  HistoryIcon,
  LoaderCircleIcon,
  PlusIcon,
  RotateCcwIcon,
} from 'lucide-react';
// @ts-expect-error Shared JSX component has no declaration file.
import SearchableSelect from '@shared/components/SearchableSelect';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { describeError } from '@/lib/api/client';
import type {
  RevisionCompareResult,
  RevisionKind,
  RevisionRestoreResult,
} from '@shared/api/revisions';
import {
  compareProjectRevisions,
  createProjectRevision,
  listProjectRevisions,
  restoreProjectRevision,
} from './revisions-client';

export interface ProjectRevisionsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectId: string | null;
  projectName: string;
  projectKind: RevisionKind;
  snapshot?: Record<string, unknown> | null;
  onRestored?: (result: RevisionRestoreResult) => void;
}

export function ProjectRevisionsDialog({
  open,
  onOpenChange,
  projectId,
  projectName,
  projectKind,
  snapshot = null,
  onRestored,
}: ProjectRevisionsDialogProps) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [label, setLabel] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fromId, setFromId] = useState('');
  const [toId, setToId] = useState('');
  const [diff, setDiff] = useState<RevisionCompareResult | null>(null);
  const [restoredNotice, setRestoredNotice] = useState<string | null>(null);

  const revisionsQuery = useQuery({
    queryKey: ['project-revisions', projectId],
    enabled: open && Boolean(projectId),
    queryFn: ({ signal }) => listProjectRevisions(projectId!, signal),
  });

  const revisionOptions = useMemo(() => {
    const items = revisionsQuery.data ?? [];
    return items.map((rev) => ({
      value: rev.id,
      label: `v${rev.revision_number}${rev.label ? ` · ${rev.label}` : ''}`,
    }));
  }, [revisionsQuery.data]);

  const handleCreate = async () => {
    if (!projectId || busy) return;
    setBusy(true);
    setError(null);
    setRestoredNotice(null);
    try {
      await createProjectRevision(projectId, {
        kind: projectKind,
        label: label.trim() || null,
        note: note.trim() || null,
        source: 'user',
        snapshot: snapshot ?? null,
      });
      setLabel('');
      setNote('');
      await client.invalidateQueries({ queryKey: ['project-revisions', projectId] });
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  const handleCompare = async () => {
    if (!projectId || !fromId || !toId || busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await compareProjectRevisions(projectId, fromId, toId);
      setDiff(result);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  const handleRestore = async (revisionId: string, revisionNumber: number) => {
    if (!projectId || busy) return;
    setBusy(true);
    setError(null);
    setRestoredNotice(null);
    try {
      const result = await restoreProjectRevision(projectId, revisionId);
      await client.invalidateQueries({ queryKey: ['project-revisions', projectId] });
      await client.invalidateQueries({ queryKey: ['dub-projects'] });
      setRestoredNotice(t('revisions.restored_notice', { version: revisionNumber }));
      onRestored?.(result);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  const revisions = revisionsQuery.data ?? [];

  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) {
          setError(null);
          setDiff(null);
          setRestoredNotice(null);
        }
        onOpenChange(nextOpen);
      }}
    >
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <HistoryIcon aria-hidden="true" className="size-4 text-primary" />
            <span>{t('revisions.title')}</span>
          </DialogTitle>
          <DialogDescription>
            {t('revisions.description', { name: projectName })}
          </DialogDescription>
        </DialogHeader>

        <div className="max-h-[65vh] space-y-4 overflow-y-auto pr-1 text-sm">
          <div className="space-y-2 rounded-md border border-border/60 bg-card/50 p-3">
            <div className="grid gap-2 sm:grid-cols-2">
              <Input
                value={label}
                disabled={busy}
                placeholder={t('revisions.label_placeholder')}
                aria-label={t('revisions.label_placeholder')}
                onChange={(e) => setLabel(e.target.value)}
              />
              <Input
                value={note}
                disabled={busy}
                placeholder={t('revisions.note_placeholder')}
                aria-label={t('revisions.note_placeholder')}
                onChange={(e) => setNote(e.target.value)}
              />
            </div>
            <Button type="button" size="sm" disabled={busy || !projectId} onClick={() => void handleCreate()}>
              {busy ? (
                <LoaderCircleIcon aria-hidden="true" className="mr-1.5 size-3.5 animate-spin" />
              ) : (
                <PlusIcon aria-hidden="true" className="mr-1.5 size-3.5" />
              )}
              {t('revisions.create')}
            </Button>
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-xs text-destructive"
            >
              {error}
            </div>
          )}

          {restoredNotice && (
            <div className="rounded-md border border-primary/40 bg-primary/10 p-3 text-xs text-primary">
              {restoredNotice}
            </div>
          )}

          {revisions.length >= 2 && (
            <div className="space-y-2 rounded-md border border-border/60 bg-card/40 p-3">
              <div className="flex items-center gap-2 text-xs font-medium">
                <GitCompareArrowsIcon aria-hidden="true" className="size-3.5 text-primary" />
                <span>{t('revisions.compare_title')}</span>
              </div>
              <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
                <SearchableSelect
                  ariaLabel={t('revisions.compare_from')}
                  menuPortal
                  value={fromId}
                  options={revisionOptions}
                  onChange={setFromId}
                />
                <SearchableSelect
                  ariaLabel={t('revisions.compare_to')}
                  menuPortal
                  value={toId}
                  options={revisionOptions}
                  onChange={setToId}
                />
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busy || !fromId || !toId || fromId === toId}
                  onClick={() => void handleCompare()}
                >
                  {t('revisions.compare_button')}
                </Button>
              </div>
              {diff && (
                <div className="space-y-1 pt-2 text-xs text-muted-foreground">
                  <p>
                    {t('revisions.compare_summary', {
                      segments: diff.segment_changes.length,
                      metadata: diff.metadata_changes.length,
                      audioAdded: diff.added_audio.length,
                      audioRemoved: diff.removed_audio.length,
                    })}
                  </p>
                  {diff.missing_audio_on_disk.length > 0 && (
                    <p className="text-destructive">
                      {t('revisions.missing_audio', { count: diff.missing_audio_on_disk.length })}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}

          <div className="space-y-2">
            {revisionsQuery.isPending ? (
              <p className="text-xs text-muted-foreground">{t('common.loading')}</p>
            ) : revisions.length === 0 ? (
              <p className="text-xs text-muted-foreground">{t('revisions.empty')}</p>
            ) : (
              revisions.map((rev) => (
                <div
                  key={rev.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border/60 bg-background/60 p-3"
                >
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex items-center gap-2 text-xs font-medium">
                      <span>v{rev.revision_number}</span>
                      {rev.label && <span className="truncate">{rev.label}</span>}
                      <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
                        {t(`revisions.source_${rev.source}`)}
                      </span>
                    </div>
                    {rev.note && <p className="text-xs text-muted-foreground">{rev.note}</p>}
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => void handleRestore(rev.id, rev.revision_number)}
                  >
                    <RotateCcwIcon aria-hidden="true" className="mr-1.5 size-3.5" />
                    {t('revisions.restore')}
                  </Button>
                </div>
              ))
            )}
          </div>
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t('common.close')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
