import { apiJson } from '@/lib/api/client';
import { beginAppActivity } from '@/lib/app-activity';
export interface EnqueueOptions {
  namingTemplate?: string;
  projectName?: string;
  presetId?: string;
}

export async function enqueueVideos(
  files: File[],
  langs: string[],
  voice: string,
  preserve: boolean,
  onFailure?: (file: File, error: unknown) => void,
  options?: EnqueueOptions,
) {
  const finishActivity = beginAppActivity('batch');
  const failed: File[] = [];
  try {
    for (const file of files) {
      const body = new FormData();
      body.set('video', file);
      body.set('langs', langs.join(','));
      if (voice) body.set('voice_id', voice);
      body.set('preserve_bg', String(preserve));
      if (options?.namingTemplate) body.set('naming_template', options.namingTemplate);
      if (options?.projectName) body.set('project_name', options.projectName);
      if (options?.presetId) body.set('preset_id', options.presetId);
      try {
        await apiJson('/batch/enqueue', { method: 'POST', body });
      } catch (error) {
        failed.push(file);
        onFailure?.(file, error);
      }
    }
    return failed;
  } finally {
    finishActivity();
  }
}
