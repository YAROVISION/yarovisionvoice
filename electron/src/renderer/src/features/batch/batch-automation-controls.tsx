import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookmarkPlusIcon,
  CheckCircle2Icon,
  DownloadIcon,
  FileSpreadsheetIcon,
  LoaderCircleIcon,
  SparklesIcon,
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
import {
  DEFAULT_NAMING_TEMPLATE,
  type BatchPreset,
  type BatchRunReport,
} from '@shared/api/batch-automation';
import {
  batchReportDownloadUrl,
  createBatchReport,
  listBatchPresets,
  previewNamingTemplate,
  saveBatchPreset,
} from './batch-automation-client';

export interface BatchAutomationControlsProps {
  projectName: string;
  onProjectNameChange: (name: string) => void;
  namingTemplate: string;
  onNamingTemplateChange: (template: string) => void;
  selectedPresetId: string;
  onSelectPreset: (preset: BatchPreset | null) => void;
  langs: string[];
  voiceId: string;
  preserveBg: boolean;
  disabled?: boolean;
}

export function BatchAutomationControls({
  projectName,
  onProjectNameChange,
  namingTemplate,
  onNamingTemplateChange,
  selectedPresetId,
  onSelectPreset,
  langs,
  voiceId,
  preserveBg,
  disabled = false,
}: BatchAutomationControlsProps) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [presetName, setPresetName] = useState('');
  const [savingPreset, setSavingPreset] = useState(false);
  const [presetError, setPresetError] = useState<string | null>(null);

  const presetsQuery = useQuery({
    queryKey: ['batch-presets'],
    queryFn: ({ signal }) => listBatchPresets(signal),
  });

  const presetOptions = useMemo(() => {
    const base = [{ value: '', label: t('batchAutomation.preset_none') }];
    for (const preset of presetsQuery.data ?? []) {
      base.push({ value: preset.id, label: preset.name });
    }
    return base;
  }, [presetsQuery.data, t]);

  const previewName = useMemo(
    () =>
      previewNamingTemplate(namingTemplate, {
        project: projectName || 'batch',
        speaker: voiceId || 'default',
        lang: langs[0] || 'es',
      }),
    [namingTemplate, projectName, voiceId, langs],
  );

  const handleSavePreset = async () => {
    const trimmed = presetName.trim();
    if (!trimmed || savingPreset) return;
    setSavingPreset(true);
    setPresetError(null);
    try {
      const saved = await saveBatchPreset({
        name: trimmed,
        project_name: projectName.trim() || null,
        target_langs: langs.length ? langs : ['es'],
        voice_id: voiceId || null,
        naming_template: namingTemplate.trim() || DEFAULT_NAMING_TEMPLATE,
        separate_background: preserveBg,
      });
      setPresetName('');
      await client.invalidateQueries({ queryKey: ['batch-presets'] });
      onSelectPreset(saved);
    } catch (cause) {
      setPresetError(describeError(cause));
    } finally {
      setSavingPreset(false);
    }
  };

  return (
    <section className="space-y-3 studio-panel p-3">
      <div className="flex items-center gap-2 text-xs font-medium text-foreground">
        <SparklesIcon aria-hidden="true" className="size-3.5 text-primary" />
        <span>{t('batchAutomation.section_title')}</span>
      </div>

      <div className="space-y-1.5">
        <span className="block text-xs text-muted-foreground">
          {t('batchAutomation.preset_label')}
        </span>
        <SearchableSelect
          ariaLabel={t('batchAutomation.preset_label')}
          menuPortal
          disabled={disabled}
          value={selectedPresetId}
          options={presetOptions}
          onChange={(nextId: string) => {
            const match = (presetsQuery.data ?? []).find((p) => p.id === nextId) ?? null;
            onSelectPreset(match);
          }}
        />
      </div>

      <div className="space-y-1.5">
        <label htmlFor="batch-project-name" className="block text-xs text-muted-foreground">
          {t('batchAutomation.project_name_label')}
        </label>
        <Input
          id="batch-project-name"
          value={projectName}
          disabled={disabled}
          placeholder={t('batchAutomation.project_name_placeholder')}
          onChange={(e) => onProjectNameChange(e.target.value)}
        />
      </div>

      <div className="space-y-1.5">
        <label htmlFor="batch-naming-template" className="block text-xs text-muted-foreground">
          {t('batchAutomation.naming_template_label')}
        </label>
        <Input
          id="batch-naming-template"
          value={namingTemplate}
          disabled={disabled}
          placeholder={DEFAULT_NAMING_TEMPLATE}
          onChange={(e) => onNamingTemplateChange(e.target.value)}
        />
        <p className="truncate text-[11px] text-muted-foreground">
          {t('batchAutomation.naming_preview', { name: previewName })}
        </p>
      </div>

      <div className="flex items-center gap-1.5 pt-1">
        <Input
          value={presetName}
          disabled={disabled || savingPreset}
          placeholder={t('batchAutomation.new_preset_placeholder')}
          aria-label={t('batchAutomation.new_preset_placeholder')}
          onChange={(e) => setPresetName(e.target.value)}
        />
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={disabled || savingPreset || !presetName.trim()}
          aria-label={t('batchAutomation.save_preset')}
          onClick={() => void handleSavePreset()}
        >
          <BookmarkPlusIcon className="size-3.5" />
        </Button>
      </div>

      {presetError && <p className="text-xs text-destructive">{presetError}</p>}
    </section>
  );
}

export interface BatchReportDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  jobIds?: string[];
  projectName?: string;
  presetId?: string;
  namingTemplate?: string;
}

export function BatchReportDialog({
  open,
  onOpenChange,
  jobIds,
  projectName,
  presetId,
  namingTemplate,
}: BatchReportDialogProps) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<BatchRunReport | null>(null);

  const handleGenerate = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const created = await createBatchReport({
        job_ids: jobIds?.length ? jobIds : null,
        project_name: projectName?.trim() || null,
        preset_id: presetId || null,
        naming_template: namingTemplate?.trim() || null,
      });
      setReport(created);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) {
          setError(null);
          setReport(null);
        }
        onOpenChange(nextOpen);
      }}
    >
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FileSpreadsheetIcon aria-hidden="true" className="size-4 text-primary" />
            <span>{t('batchAutomation.report_title')}</span>
          </DialogTitle>
          <DialogDescription>{t('batchAutomation.report_description')}</DialogDescription>
        </DialogHeader>

        <div className="space-y-3 text-sm">
          {error && (
            <div
              role="alert"
              className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-xs text-destructive"
            >
              {error}
            </div>
          )}

          {report && (
            <div className="space-y-3 rounded-md border border-border/60 bg-card/60 p-3">
              <div className="flex items-center gap-2 font-medium text-primary">
                <CheckCircle2Icon aria-hidden="true" className="size-4" />
                <span>{t('batchAutomation.report_ready')}</span>
              </div>
              <p className="text-xs text-muted-foreground">
                {t('batchAutomation.report_summary', {
                  total: report.summary.total,
                  done: report.summary.done,
                  failed: report.summary.failed,
                })}
              </p>
              <div className="flex flex-wrap gap-2">
                {(['json', 'csv', 'html'] as const).map((fmt) => {
                  const url = report.download_urls[fmt];
                  if (!url) return null;
                  return (
                    <a
                      key={fmt}
                      href={batchReportDownloadUrl(url)}
                      download={`batch_report.${fmt}`}
                      className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background px-3 py-1.5 text-xs font-medium hover:bg-muted"
                    >
                      <DownloadIcon aria-hidden="true" className="size-3.5" />
                      <span>{fmt.toUpperCase()}</span>
                    </a>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t('common.close')}
          </Button>
          <Button type="button" disabled={busy} onClick={() => void handleGenerate()}>
            {busy && <LoaderCircleIcon aria-hidden="true" className="mr-1.5 size-4 animate-spin" />}
            {busy ? t('batchAutomation.report_generating') : t('batchAutomation.report_generate')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
