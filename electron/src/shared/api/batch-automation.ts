export type BatchReportFormat = 'json' | 'csv' | 'html';

export const DEFAULT_NAMING_TEMPLATE = '{project}_{speaker}_{index}';

export interface BatchPresetCreate {
  id?: string | null;
  name: string;
  description?: string | null;
  project_name?: string | null;
  target_langs: string[];
  voice_id?: string | null;
  naming_template?: string;
  separate_background?: boolean;
  watch_rule?: Record<string, unknown> | null;
}

export interface BatchPreset extends BatchPresetCreate {
  id: string;
  naming_template: string;
  separate_background: boolean;
  created_at: number;
  updated_at: number;
}

export interface BatchRunReportRequest {
  job_ids?: string[] | null;
  project_name?: string | null;
  preset_id?: string | null;
  naming_template?: string | null;
}

export interface BatchRunReportItem {
  job_id: string;
  input_name: string;
  output_name: string;
  status: string;
  target_langs: string[];
  voice_id?: string | null;
  duration_s?: number | null;
  error_summary?: string | null;
}

export interface BatchRunReportSummary {
  total: number;
  done: number;
  failed: number;
  cancelled: number;
  running: number;
  pending: number;
  total_duration_s: number;
}

export interface BatchRunReport {
  report_id: string;
  created_at: number;
  project_name: string;
  preset_name?: string | null;
  naming_template: string;
  summary: BatchRunReportSummary;
  items: BatchRunReportItem[];
  download_urls: Record<string, string>;
}

export interface BatchRunReportListItem {
  report_id: string;
  created_at: number;
  project_name: string;
  total: number;
  done: number;
  failed: number;
  download_urls: Record<string, string>;
}
