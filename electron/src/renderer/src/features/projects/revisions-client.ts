import { apiJson } from '@/lib/api/client';
import type {
  ProjectRevisionCreate,
  ProjectRevisionSummary,
  RevisionCompareResult,
  RevisionRestoreResult,
} from '@shared/api/revisions';

export async function listProjectRevisions(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectRevisionSummary[]> {
  return apiJson<ProjectRevisionSummary[]>(
    '/projects/' + encodeURIComponent(projectId) + '/revisions',
    { signal },
  );
}

export async function createProjectRevision(
  projectId: string,
  payload: ProjectRevisionCreate,
): Promise<ProjectRevisionSummary> {
  return apiJson<ProjectRevisionSummary>(
    '/projects/' + encodeURIComponent(projectId) + '/revisions',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  );
}

export async function compareProjectRevisions(
  projectId: string,
  fromId: string,
  toId: string,
): Promise<RevisionCompareResult> {
  const params = new URLSearchParams({ from_id: fromId, to_id: toId });
  return apiJson<RevisionCompareResult>(
    '/projects/' + encodeURIComponent(projectId) + '/revisions/compare?' + params.toString(),
  );
}

export async function restoreProjectRevision(
  projectId: string,
  revisionId: string,
): Promise<RevisionRestoreResult> {
  return apiJson<RevisionRestoreResult>(
    '/projects/' +
      encodeURIComponent(projectId) +
      '/revisions/' +
      encodeURIComponent(revisionId) +
      '/restore',
    { method: 'POST' },
  );
}
