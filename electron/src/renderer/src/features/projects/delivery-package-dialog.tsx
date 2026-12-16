import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { CheckCircle2Icon, DownloadIcon, LoaderCircleIcon, PackageIcon } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { describeError } from '@/lib/api/client';
import type {
  DeliveryPackageRequest,
  DeliveryPackageResponse,
  DeliverySubtitleFormat,
} from '@shared/api/delivery-package';
import { createDeliveryPackage, deliveryPackageDownloadUrl } from './delivery-package-client';

export interface DeliveryPackageDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  projectName: string;
  baseRequest: Omit<
    DeliveryPackageRequest,
    'include_audio' | 'subtitle_formats' | 'include_notes' | 'notes' | 'run_preflight'
  > | null;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DeliveryPackageDialog({
  open,
  onOpenChange,
  projectName,
  baseRequest,
}: DeliveryPackageDialogProps) {
  const { t } = useTranslation();
  const [includeAudio, setIncludeAudio] = useState(true);
  const [includeSrt, setIncludeSrt] = useState(true);
  const [includeVtt, setIncludeVtt] = useState(true);
  const [includeNotes, setIncludeNotes] = useState(true);
  const [runPreflight, setRunPreflight] = useState(true);
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DeliveryPackageResponse | null>(null);

  const handleOpenChange = (nextOpen: boolean) => {
    if (!nextOpen) {
      setError(null);
      setResult(null);
    }
    onOpenChange(nextOpen);
  };

  const handleExport = async () => {
    if (!baseRequest || busy) return;
    setBusy(true);
    setError(null);
    setResult(null);
    const subtitleFormats: DeliverySubtitleFormat[] = [];
    if (includeSrt) subtitleFormats.push('srt');
    if (includeVtt) subtitleFormats.push('vtt');

    try {
      const response = await createDeliveryPackage({
        ...baseRequest,
        include_audio: includeAudio,
        subtitle_formats: subtitleFormats,
        include_notes: includeNotes,
        notes: notes.trim() || null,
        run_preflight: runPreflight,
        allow_warnings: true,
      });
      setResult(response);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <PackageIcon aria-hidden="true" className="size-4 text-primary" />
            <span>{t('delivery.title')}</span>
          </DialogTitle>
          <DialogDescription>
            {t('delivery.description', { name: projectName })}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={includeAudio}
              onChange={(e) => setIncludeAudio(e.target.checked)}
            />
            <span>{t('delivery.include_audio')}</span>
          </label>
          <div className="flex flex-wrap gap-4">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={includeSrt}
                onChange={(e) => setIncludeSrt(e.target.checked)}
              />
              <span>{t('delivery.include_srt')}</span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={includeVtt}
                onChange={(e) => setIncludeVtt(e.target.checked)}
              />
              <span>{t('delivery.include_vtt')}</span>
            </label>
          </div>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={includeNotes}
              onChange={(e) => setIncludeNotes(e.target.checked)}
            />
            <span>{t('delivery.include_notes')}</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={runPreflight}
              onChange={(e) => setRunPreflight(e.target.checked)}
            />
            <span>{t('delivery.run_preflight')}</span>
          </label>

          {includeNotes && (
            <div className="space-y-1">
              <label htmlFor="delivery-notes" className="block text-xs text-muted-foreground">
                {t('delivery.notes_label')}
              </label>
              <textarea
                id="delivery-notes"
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder={t('delivery.notes_placeholder')}
                className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
              />
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-xs text-destructive"
            >
              {error}
            </div>
          )}

          {result && (
            <div className="space-y-2 rounded-md border border-border/60 bg-card/60 p-3">
              <div className="flex items-center gap-2 font-medium text-primary">
                <CheckCircle2Icon aria-hidden="true" className="size-4" />
                <span>{t('delivery.ready', { name: result.filename })}</span>
              </div>
              <p className="text-xs text-muted-foreground">
                {t('delivery.summary', {
                  count: result.manifest.files.length,
                  size: formatBytes(result.size_bytes),
                })}
              </p>
              <a
                href={deliveryPackageDownloadUrl(result.download_url)}
                download={result.filename}
                className="inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:opacity-90"
              >
                <DownloadIcon aria-hidden="true" className="size-3.5" />
                <span>{t('delivery.download')}</span>
              </a>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => handleOpenChange(false)}>
            {t('common.close')}
          </Button>
          <Button
            type="button"
            disabled={busy || !baseRequest || (!includeAudio && !includeSrt && !includeVtt && !includeNotes)}
            onClick={() => void handleExport()}
          >
            {busy && <LoaderCircleIcon aria-hidden="true" className="mr-1.5 size-4 animate-spin" />}
            {busy ? t('delivery.building') : t('delivery.build')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
