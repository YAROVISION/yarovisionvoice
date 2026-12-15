import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  AlertCircleIcon,
  AlertTriangleIcon,
  CheckCircle2Icon,
  InfoIcon,
  LoaderCircleIcon,
  RefreshCwIcon,
  ShieldCheckIcon,
} from 'lucide-react';
// @ts-expect-error Shared JSX component has no declaration file.
import SearchableSelect from '@shared/components/SearchableSelect';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { cn } from '@/lib/utils';
import {
  PREFLIGHT_CATEGORIES,
  filterPreflightIssues,
  type PreflightAction,
  type PreflightCategory,
  type PreflightCategoryFilter,
  type PreflightIssue,
  type PreflightReport,
  type PreflightSeverityFilter,
} from '@shared/api/preflight';

const CATEGORY_KEYS: Record<PreflightCategory, string> = {
  files: 'preflight.categories.files',
  jobs: 'preflight.categories.jobs',
  voices: 'preflight.categories.voices',
  captions: 'preflight.categories.captions',
  naming: 'preflight.categories.naming',
};

const ACTION_KEYS: Record<PreflightAction, string> = {
  locate: 'preflight.actions.locate',
  regenerate: 'preflight.actions.regenerate',
  reassign_voice: 'preflight.actions.reassign_voice',
  rename: 'preflight.actions.rename',
  retry_job: 'preflight.actions.retry_job',
  relink_media: 'preflight.actions.relink_media',
};

function SeverityIcon({ severity }: { severity: PreflightIssue['severity'] }) {
  if (severity === 'error') {
    return <AlertCircleIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-destructive" />;
  }
  if (severity === 'warning') {
    return (
      <AlertTriangleIcon
        aria-hidden="true"
        className="mt-0.5 size-4 shrink-0 text-[var(--warning-foreground)]"
      />
    );
  }
  return <InfoIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />;
}

function targetSummary(issue: PreflightIssue): string | null {
  const target = issue.target;
  if (!target) return null;
  const parts: string[] = [];
  if (typeof target.index === 'number') parts.push(`#${target.index}`);
  if (target.label) parts.push(target.label);
  if (target.language) parts.push(target.language.toUpperCase());
  if (!parts.length && target.id) parts.push(target.id);
  return parts.length ? parts.join(' · ') : null;
}

export interface ProjectPreflightPanelProps {
  report: PreflightReport | null;
  loading?: boolean;
  error?: string | null;
  onRecheck?: () => void;
  onIssueAction?: (issue: PreflightIssue) => void;
  className?: string;
}

export function ProjectPreflightPanel({
  report,
  loading = false,
  error = null,
  onRecheck,
  onIssueAction,
  className,
}: ProjectPreflightPanelProps) {
  const { t } = useTranslation();
  const [severity, setSeverity] = useState<PreflightSeverityFilter>('all');
  const [category, setCategory] = useState<PreflightCategoryFilter>('all');

  const categoryOptions = useMemo(() => {
    const base = [{ value: 'all', label: t('preflight.filter_all_categories') }];
    if (!report) return base;
    for (const cat of PREFLIGHT_CATEGORIES) {
      base.push({ value: cat, label: t(CATEGORY_KEYS[cat]) });
    }
    return base;
  }, [report, t]);

  const filteredIssues = useMemo(
    () => (report ? filterPreflightIssues(report.issues, { severity, category }) : []),
    [report, severity, category],
  );

  if (loading && !report) {
    return (
      <div
        role="status"
        className={cn(
          'flex items-center justify-center gap-2 rounded-lg border border-border/60 bg-card/60 p-6 text-sm text-muted-foreground',
          className,
        )}
      >
        <LoaderCircleIcon aria-hidden="true" className="size-4 animate-spin" />
        <span>{t('preflight.checking')}</span>
      </div>
    );
  }

  if (error && !report) {
    return (
      <div
        role="alert"
        className={cn(
          'space-y-3 rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm',
          className,
        )}
      >
        <p className="font-medium text-destructive">{error}</p>
        {onRecheck && (
          <Button size="sm" variant="outline" onClick={onRecheck}>
            <RefreshCwIcon />
            {t('preflight.recheck')}
          </Button>
        )}
      </div>
    );
  }

  if (!report) return null;

  const { summary } = report;
  const statusTone = summary.blocking
    ? 'border-destructive/45 bg-destructive/10'
    : summary.ok
      ? 'border-emerald-500/40 bg-emerald-500/10'
      : 'border-amber-500/40 bg-amber-500/10';

  return (
    <div data-slot="project-preflight-panel" className={cn('space-y-3', className)}>
      {error && (
        <p role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
          {error}
        </p>
      )}
      <div className={cn('flex flex-wrap items-center gap-3 rounded-lg border p-3', statusTone)}>
        {summary.blocking ? (
          <AlertCircleIcon aria-hidden="true" className="size-5 shrink-0 text-destructive" />
        ) : summary.ok ? (
          <CheckCircle2Icon aria-hidden="true" className="size-5 shrink-0 text-[var(--success-foreground)]" />
        ) : (
          <AlertTriangleIcon aria-hidden="true" className="size-5 shrink-0 text-[var(--warning-foreground)]" />
        )}
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium">
            {summary.ok
              ? t('preflight.status_ready')
              : summary.blocking
                ? t('preflight.status_blocking')
                : t('preflight.status_warnings')}
          </p>
          <p className="text-xs text-muted-foreground">
            {t('preflight.summary_counts', {
              errors: summary.error_count,
              warnings: summary.warning_count,
            })}
          </p>
        </div>
        {onRecheck && (
          <Button
            size="sm"
            variant="outline"
            disabled={loading}
            onClick={onRecheck}
          >
            <RefreshCwIcon className={loading ? 'animate-spin' : undefined} />
            {t('preflight.recheck')}
          </Button>
        )}
      </div>

      {report.issues.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label={t('preflight.filter_severity')}
            className="inline-flex rounded-lg border border-border/60 bg-muted/30 p-0.5"
          >
            {(['all', 'error', 'warning'] as const).map((level) => (
              <Button
                key={level}
                size="xs"
                variant={severity === level ? 'secondary' : 'ghost'}
                aria-pressed={severity === level}
                onClick={() => setSeverity(level)}
              >
                {level === 'all'
                  ? t('preflight.filter_all')
                  : level === 'error'
                    ? t('preflight.filter_errors')
                    : t('preflight.filter_warnings')}
              </Button>
            ))}
          </div>
          <div className="min-w-44 flex-1 sm:max-w-56">
            <SearchableSelect
              value={category}
              onChange={(next: string) => setCategory((next as PreflightCategoryFilter) || 'all')}
              options={categoryOptions}
              ariaLabel={t('preflight.filter_category')}
              placeholder={t('preflight.filter_all_categories')}
              size="sm"
              menuPortal={true}
            />
          </div>
        </div>
      )}

      {filteredIssues.length === 0 ? (
        <div className="rounded-lg border border-border/50 bg-card/40 px-4 py-6 text-center text-xs text-muted-foreground">
          {report.issues.length === 0 ? t('preflight.no_issues') : t('preflight.no_matching_issues')}
        </div>
      ) : (
        <ul className="max-h-72 space-y-2 overflow-y-auto pr-1">
          {filteredIssues.map((issue) => {
            const meta = targetSummary(issue);
            const actionKey = issue.action ? ACTION_KEYS[issue.action] : ACTION_KEYS.locate;
            return (
              <li
                key={issue.id}
                data-preflight-code={issue.code}
                className="flex items-start gap-2.5 rounded-lg border border-border/60 bg-card/60 p-2.5 text-xs"
              >
                <SeverityIcon severity={issue.severity} />
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded bg-muted/70 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                      {t(CATEGORY_KEYS[issue.category])}
                    </span>
                    {meta && <span className="truncate font-medium text-muted-foreground">{meta}</span>}
                  </div>
                  <p className="text-foreground">{t(issue.message_key, issue.message_params)}</p>
                </div>
                {onIssueAction && (
                  <Button
                    size="xs"
                    variant="outline"
                    className="shrink-0"
                    onClick={() => onIssueAction(issue)}
                  >
                    {t(actionKey)}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

export interface ProjectPreflightDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  report: PreflightReport | null;
  loading?: boolean;
  error?: string | null;
  onRecheck?: () => void;
  onIssueAction?: (issue: PreflightIssue) => void;
  onContinueExport?: () => void;
}

export function ProjectPreflightDialog({
  open,
  onOpenChange,
  title,
  report,
  loading = false,
  error = null,
  onRecheck,
  onIssueAction,
  onContinueExport,
}: ProjectPreflightDialogProps) {
  const { t } = useTranslation();
  const canContinue = Boolean(report && !loading && !report.summary.blocking);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ShieldCheckIcon aria-hidden="true" className="size-4 text-primary" />
            <span>{title || report?.project_name || t('preflight.title')}</span>
          </DialogTitle>
          <DialogDescription>{t('preflight.description')}</DialogDescription>
        </DialogHeader>
        <ProjectPreflightPanel
          report={report}
          loading={loading}
          error={error}
          onRecheck={onRecheck}
          onIssueAction={onIssueAction}
        />
        <DialogFooter className="items-center gap-2 sm:justify-between">
          {report?.summary.blocking ? (
            <p className="text-xs text-destructive">{t('preflight.export_blocked')}</p>
          ) : (
            <span />
          )}
          <div className="flex items-center gap-2">
            <Button variant="ghost" onClick={() => onOpenChange(false)}>
              {t('common.close')}
            </Button>
            {onContinueExport && (
              <Button
                variant={report?.summary.warning_count ? 'secondary' : 'default'}
                disabled={!canContinue}
                onClick={() => {
                  onOpenChange(false);
                  onContinueExport();
                }}
              >
                {report?.summary.warning_count
                  ? t('preflight.continue_anyway')
                  : t('preflight.continue_export')}
              </Button>
            )}
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
