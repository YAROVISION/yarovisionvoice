export type PreflightSeverity = 'error' | 'warning' | 'info';
export type PreflightCategory = 'files' | 'jobs' | 'voices' | 'captions' | 'naming';
export type PreflightProjectKind = 'dub' | 'audiobook' | 'stories' | 'batch';
export type PreflightAction =
  | 'locate'
  | 'regenerate'
  | 'reassign_voice'
  | 'rename'
  | 'retry_job'
  | 'relink_media';
export type PreflightTargetKind =
  | 'segment'
  | 'chapter'
  | 'line'
  | 'voice'
  | 'job'
  | 'asset'
  | 'export';

export interface PreflightTarget {
  kind: PreflightTargetKind;
  id?: string | null;
  index?: number | null;
  language?: string | null;
  label?: string | null;
}

export interface PreflightIssue {
  id: string;
  code: string;
  severity: PreflightSeverity;
  category: PreflightCategory;
  message_key: string;
  message_params: Record<string, string | number>;
  target?: PreflightTarget | null;
  action?: PreflightAction | null;
}

export interface PreflightSummary {
  ok: boolean;
  blocking: boolean;
  error_count: number;
  warning_count: number;
  info_count: number;
  checked_at: number;
}

export interface PreflightReport {
  project_id?: string | null;
  project_kind: PreflightProjectKind;
  project_name: string;
  summary: PreflightSummary;
  issues: PreflightIssue[];
}

export interface PreflightRequest {
  kind: PreflightProjectKind;
  project_id?: string | null;
  project_name?: string | null;
  snapshot: Record<string, unknown>;
}

export const PREFLIGHT_CATEGORIES: readonly PreflightCategory[] = [
  'files',
  'jobs',
  'voices',
  'captions',
  'naming',
];

export type PreflightSeverityFilter = 'all' | 'error' | 'warning';
export type PreflightCategoryFilter = 'all' | PreflightCategory;

export function filterPreflightIssues(
  issues: readonly PreflightIssue[],
  filters: {
    severity?: PreflightSeverityFilter;
    category?: PreflightCategoryFilter;
  },
): PreflightIssue[] {
  const severity = filters.severity ?? 'all';
  const category = filters.category ?? 'all';
  return issues.filter((issue) => {
    if (severity !== 'all' && issue.severity !== severity) return false;
    if (category !== 'all' && issue.category !== category) return false;
    return true;
  });
}
