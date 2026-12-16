export type RevisionKind = 'dub' | 'audiobook' | 'stories';
export type RevisionSource = 'user' | 'agent' | 'auto_before_restore';

export interface RevisionAudioRef {
  path: string;
  sha256?: string | null;
  exists: boolean;
}

export interface ProjectRevisionCreate {
  kind: RevisionKind;
  label?: string | null;
  note?: string | null;
  source?: RevisionSource;
  snapshot?: Record<string, unknown> | null;
}

export interface ProjectRevisionSummary {
  id: string;
  project_id: string;
  project_kind: RevisionKind;
  revision_number: number;
  label?: string | null;
  note?: string | null;
  source: RevisionSource;
  audio_count: number;
  created_at: number;
}

export interface ProjectRevisionDetail extends ProjectRevisionSummary {
  state: Record<string, unknown>;
  audio_refs: RevisionAudioRef[];
}

export interface RevisionSegmentChange {
  id: string;
  change_type: 'added' | 'removed' | 'modified';
  label?: string | null;
  fields_changed: string[];
}

export interface RevisionCompareResult {
  project_id: string;
  from_revision: ProjectRevisionSummary;
  to_revision: ProjectRevisionSummary;
  metadata_changes: string[];
  segment_changes: RevisionSegmentChange[];
  added_audio: string[];
  removed_audio: string[];
  missing_audio_on_disk: string[];
}

export interface RevisionRestoreResult {
  restored_revision: ProjectRevisionSummary;
  backup_revision?: ProjectRevisionSummary | null;
  state: Record<string, unknown>;
  missing_audio: string[];
}
