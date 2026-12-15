import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { PreflightIssue, PreflightReport } from '@shared/api/preflight';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock('@shared/components/SearchableSelect', () => ({
  default: ({
    value,
    onChange,
    options,
    ariaLabel,
  }: {
    value: string;
    onChange: (next: string) => void;
    options: Array<{ value: string; label: string }>;
    ariaLabel?: string;
  }) => (
    <div data-testid="category-filter" aria-label={ariaLabel} data-value={value}>
      {options.map((opt) => (
        <button key={opt.value} type="button" onClick={() => onChange(opt.value)}>
          {opt.label}
        </button>
      ))}
    </div>
  ),
}));

import { ProjectPreflightDialog } from './project-preflight-panel';

function makeIssue(overrides: Partial<PreflightIssue> = {}): PreflightIssue {
  return {
    id: 'missing_source_media:1',
    code: 'missing_source_media',
    severity: 'error',
    category: 'files',
    message_key: 'preflight.issues.missing_source_media',
    message_params: { name: 'clip.mp4' },
    target: { kind: 'asset', label: 'clip.mp4' },
    action: 'relink_media',
    ...overrides,
  };
}

function makeReport(overrides: Partial<PreflightReport> = {}): PreflightReport {
  return {
    project_id: 'p1',
    project_kind: 'dub',
    project_name: 'Demo project',
    summary: {
      ok: true,
      blocking: false,
      error_count: 0,
      warning_count: 0,
      info_count: 0,
      checked_at: 1,
    },
    issues: [],
    ...overrides,
  };
}

afterEach(() => {
  cleanup();
});

describe('ProjectPreflightDialog', () => {
  it('allows export when the report is clean', () => {
    const onContinue = vi.fn();
    render(
      <ProjectPreflightDialog
        open={true}
        onOpenChange={vi.fn()}
        report={makeReport()}
        onContinueExport={onContinue}
      />,
    );

    expect(screen.getByText('preflight.status_ready')).toBeInTheDocument();
    expect(screen.getByText('preflight.no_issues')).toBeInTheDocument();

    const exportBtn = screen.getByRole('button', { name: 'preflight.continue_export' });
    expect(exportBtn).toBeEnabled();
    fireEvent.click(exportBtn);
    expect(onContinue).toHaveBeenCalledOnce();
  });

  it('blocks export when errors are present and allows recheck and issue locate', () => {
    const onRecheck = vi.fn();
    const onAction = vi.fn();
    const blockingReport = makeReport({
      summary: {
        ok: false,
        blocking: true,
        error_count: 1,
        warning_count: 1,
        info_count: 0,
        checked_at: 2,
      },
      issues: [
        makeIssue(),
        makeIssue({
          id: 'caption_overlap:s2',
          code: 'caption_overlap',
          severity: 'warning',
          category: 'captions',
          message_key: 'preflight.issues.caption_overlap',
          message_params: { index: 2 },
          target: { kind: 'segment', id: 's2', index: 2 },
          action: 'locate',
        }),
      ],
    });

    render(
      <ProjectPreflightDialog
        open={true}
        onOpenChange={vi.fn()}
        report={blockingReport}
        onRecheck={onRecheck}
        onIssueAction={onAction}
        onContinueExport={vi.fn()}
      />,
    );

    expect(screen.getByText('preflight.status_blocking')).toBeInTheDocument();
    expect(screen.getByText('preflight.export_blocked')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'preflight.continue_anyway' })).toBeDisabled();

    fireEvent.click(screen.getByRole('button', { name: 'preflight.filter_warnings' }));
    expect(screen.queryByText('preflight.issues.missing_source_media')).toBeNull();
    expect(screen.getByText('preflight.issues.caption_overlap')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'preflight.actions.locate' }));
    expect(onAction).toHaveBeenCalledWith(expect.objectContaining({ code: 'caption_overlap' }));

    fireEvent.click(screen.getByRole('button', { name: 'preflight.recheck' }));
    expect(onRecheck).toHaveBeenCalledOnce();
  });

  it('allows export despite warnings when there are no blocking errors', () => {
    const onContinue = vi.fn();
    render(
      <ProjectPreflightDialog
        open={true}
        onOpenChange={vi.fn()}
        report={makeReport({
          summary: {
            ok: false,
            blocking: false,
            error_count: 0,
            warning_count: 1,
            info_count: 0,
            checked_at: 3,
          },
          issues: [
            makeIssue({
              id: 'unsafe_output_name:1',
              code: 'unsafe_output_name',
              severity: 'warning',
              category: 'naming',
              message_key: 'preflight.issues.unsafe_output_name',
              action: 'rename',
            }),
          ],
        })}
        onContinueExport={onContinue}
      />,
    );

    const continueBtn = screen.getByRole('button', { name: 'preflight.continue_anyway' });
    expect(continueBtn).toBeEnabled();
    fireEvent.click(continueBtn);
    expect(onContinue).toHaveBeenCalledOnce();
  });
});
