import { apiJson, apiPath } from '@/lib/api/client';
import {
  DEFAULT_NAMING_TEMPLATE,
  type BatchPreset,
  type BatchPresetCreate,
  type BatchRunReport,
  type BatchRunReportListItem,
  type BatchRunReportRequest,
} from '@shared/api/batch-automation';

export async function listBatchPresets(signal?: AbortSignal): Promise<BatchPreset[]> {
  return apiJson<BatchPreset[]>('/batch/presets', { signal });
}

export async function saveBatchPreset(payload: BatchPresetCreate): Promise<BatchPreset> {
  return apiJson<BatchPreset>('/batch/presets', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function deleteBatchPreset(presetId: string): Promise<void> {
  await apiJson('/batch/presets/' + encodeURIComponent(presetId), { method: 'DELETE' });
}

export async function createBatchReport(
  payload: BatchRunReportRequest,
): Promise<BatchRunReport> {
  return apiJson<BatchRunReport>('/batch/reports', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function listBatchReports(signal?: AbortSignal): Promise<BatchRunReportListItem[]> {
  return apiJson<BatchRunReportListItem[]>('/batch/reports', { signal });
}

export function batchReportDownloadUrl(downloadPath: string): string {
  return apiPath(downloadPath);
}

export function previewNamingTemplate(
  template: string,
  opts: { project?: string; speaker?: string; lang?: string; stem?: string } = {},
): string {
  const tpl = template.trim() || DEFAULT_NAMING_TEMPLATE;
  const clean = (val: string | undefined, fallback: string) =>
    (val || '')
      .trim()
      .replace(/[^A-Za-z0-9._-]+/g, '_')
      .replace(/^[._-]+|[._-]+$/g, '') || fallback;

  const rendered = tpl
    .replace(/\{([a-zA-Z0-9_]+)\}/g, (_m, key: string) => {
      if (key === 'project') return clean(opts.project, 'batch');
      if (key === 'speaker') return clean(opts.speaker, 'default');
      if (key === 'lang') return clean(opts.lang, 'es');
      if (key === 'index') return '001';
      if (key === 'stem') return clean(opts.stem, 'video');
      if (key === 'date') return new Date().toISOString().slice(0, 10).replace(/-/g, '');
      return '';
    })
    .replace(/_+/g, '_')
    .replace(/^[._-]+|[._-]+$/g, '');

  return (rendered || 'batch_001') + '.mp4';
}
