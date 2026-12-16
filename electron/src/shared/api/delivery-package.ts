import type { PreflightProjectKind, PreflightReport } from './preflight';

export type DeliverySubtitleFormat = 'srt' | 'vtt';
export type DeliveryFileKind = 'audio' | 'subtitles' | 'notes' | 'manifest';

export interface DeliveryPackageFileEntry {
  archive_path: string;
  kind: DeliveryFileKind;
  size_bytes: number;
  sha256: string;
}

export interface DeliveryManifest {
  format: 'yarovision.delivery';
  version: number;
  created_at: number;
  project_id?: string | null;
  project_name: string;
  project_kind: PreflightProjectKind;
  preflight_status: 'passed' | 'warnings' | 'skipped';
  files: DeliveryPackageFileEntry[];
}

export interface DeliveryPackageRequest {
  kind: PreflightProjectKind;
  project_id?: string | null;
  project_name?: string | null;
  snapshot?: Record<string, unknown>;
  include_audio?: boolean;
  subtitle_formats?: DeliverySubtitleFormat[];
  include_notes?: boolean;
  notes?: string | null;
  run_preflight?: boolean;
  allow_warnings?: boolean;
}

export interface DeliveryPackageResponse {
  package_id: string;
  filename: string;
  size_bytes: number;
  download_url: string;
  manifest: DeliveryManifest;
  preflight?: PreflightReport | null;
}

export interface DeliveryPackageListItem {
  package_id: string;
  filename: string;
  size_bytes: number;
  created_at: number;
  project_name: string;
  project_kind: PreflightProjectKind;
  download_url: string;
}
