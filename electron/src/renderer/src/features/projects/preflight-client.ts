import { apiJson } from '@/lib/api/client';
import { translationTargetCode } from '@/lib/translation-targets';
import type { BatchJob } from '@shared/api/batch-types';
import type { PreflightReport, PreflightRequest } from '@shared/api/preflight';
import type { DubSession } from '../dub/dub-session';
import type { Draft, Mode } from '../longform/longform-session';

export async function fetchStoredProjectPreflight(
  projectId: string,
  signal?: AbortSignal,
): Promise<PreflightReport> {
  return apiJson<PreflightReport>('/projects/' + encodeURIComponent(projectId) + '/preflight', {
    signal,
  });
}

export async function runProjectPreflight(
  request: PreflightRequest,
  signal?: AbortSignal,
): Promise<PreflightReport> {
  return apiJson<PreflightReport>('/projects/preflight', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  });
}

export function buildDubPreflightRequest(session: DubSession): PreflightRequest {
  const targetCode = session.target ? translationTargetCode(session.target) : null;
  const projectName =
    session.project?.name ||
    session.filename?.replace(/\\/g, '/').split('/').pop() ||
    undefined;

  return {
    kind: 'dub',
    project_id: session.project?.id ?? null,
    project_name: projectName,
    snapshot: {
      jobId: session.jobId,
      filename: session.filename,
      tracks: session.tracks,
      dubLangCode: targetCode,
      targetCode,
      subtitleOnly: Boolean(session.subtitleOnly),
      phase: session.phase,
      generatedTiming: session.generatedTiming ?? session.timingStrategy,
      voiceMatch: session.voiceMatch,
      cuePlaybackByLang: session.cuePlaybackByLang,
      lastGenerationError: session.lastGenerationError,
      segments: session.segments.map((seg) => ({
        id: seg.id,
        start: seg.start,
        end: seg.end,
        text: seg.text,
        text_original: seg.text_original,
        speaker_id: seg.speaker_id,
        profile_id: seg.profile_id,
        gain: seg.gain,
        translations: seg.translations,
        silentTranslationLanguages: seg.silentTranslationLanguages,
        qc_flagged: seg.qc_flagged,
        qc_measured_start: seg.qc_measured_start,
        qc_measured_end: seg.qc_measured_end,
      })),
    },
  };
}

export function buildLongformPreflightRequest(
  mode: Mode,
  draft: Draft,
  projectName?: string,
  active?: boolean,
): PreflightRequest {
  return {
    kind: mode,
    project_id: draft.projectId ?? null,
    project_name: (projectName || draft.title || '').trim() || undefined,
    snapshot: {
      title: draft.title,
      script: draft.script,
      lines: draft.lines.map((line) => ({
        id: line.id,
        text: line.text,
        character: line.character,
        profileId: line.profileId,
      })),
      cast: draft.cast.map((char) => ({
        id: char.id,
        name: char.name,
        profileId: char.profileId,
      })),
      voiceCast: draft.voiceCast,
      voice: draft.voice,
      output: draft.output,
      outputScript: draft.outputScript,
      outputChapters: draft.outputChapters,
      outputFailedChapters: draft.outputFailedChapters,
      active: Boolean(active),
    },
  };
}

export function buildBatchPreflightRequest(params: {
  jobs: BatchJob[];
  stagedFiles?: string[];
  voiceId?: string;
  targetLangs?: string[];
  projectName?: string;
}): PreflightRequest {
  return {
    kind: 'batch',
    project_name: params.projectName,
    snapshot: {
      job_ids: params.jobs.map((job) => job.id),
      staged_files: params.stagedFiles ?? [],
      voice_id: params.voiceId || undefined,
      target_langs: (params.targetLangs ?? [])
        .map((label) => translationTargetCode(label) || label)
        .filter(Boolean),
    },
  };
}
