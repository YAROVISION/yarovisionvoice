import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
const projects = vi.hoisted(() => ({
  saved: [] as unknown[],
  takes: [] as unknown[],
  dubs: [] as unknown[],
  navigate: vi.fn(),
}));
vi.mock('@/components/bridge', () => ({
  getBridge: () => ({ app: { version: '0.0.0-test', isDev: false } }),
}));

vi.mock('@tanstack/react-router', () => ({
  Link: ({ to, children, ...props }: { to: string; children: ReactNode }) => (
    <a href={to} {...props}>
      {children}
    </a>
  ),
  useNavigate: () => projects.navigate,
}));
vi.mock('@tanstack/react-query', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@tanstack/react-query')>()),
  useQuery: (options: { queryKey?: readonly unknown[] }) => ({
    data:
      options.queryKey?.[0] === 'longform-projects'
        ? projects.saved
        : options.queryKey?.[0] === 'projects'
          ? projects.dubs
          : [],
  }),
}));
vi.mock('@/hooks/use-history', () => ({ useHistory: () => ({ data: projects.takes }) }));
vi.mock('@/hooks/use-profiles', () => ({ useProfiles: () => ({ data: [] }) }));
vi.mock('@/components/app-shell/workspace-header', () => ({
  WorkspaceHeader: ({ children }: { children: ReactNode }) => <header>{children}</header>,
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key: string) => key, i18n: { language: 'en' } }),
}));
import { HomePage } from './home-page';
import en from '@/i18n/locales/en.json';
import { blankLongformDraft, longformSession } from '@/features/longform/longform-session';
import {
  clearDubInputFiles,
  dubInputSelection,
  setDubInputSelection,
} from '@/features/dub/dub-input-selection';

afterEach(() => {
  cleanup();
  localStorage.clear();
  projects.saved = [];
  projects.takes = [];
  projects.dubs = [];
  projects.navigate.mockClear();
  clearDubInputFiles();
  longformSession.setState((state) => ({ ...state, active: null }));
  vi.useRealTimers();
});

it('names the feature Dubbing consistently while preserving the existing route', () => {
  expect(en.dubWorkspace.title).toBe('Dubbing');
  expect(en.nav.dub).toBe('Dubbing');
  render(<HomePage />);
  expect(screen.getByRole('link', { name: /dubWorkspace.title/ })).toHaveAttribute('href', '/dub');
});

it('separates three primary creation actions and describes all ten destinations', () => {
  render(<HomePage />);
  const clone = screen.getByRole('link', { name: /nav.clone/ });
  const primary = clone.parentElement!;
  expect(Array.from(primary.querySelectorAll('a'), (a) => a.getAttribute('href'))).toEqual([
    '/clone',
    '/design',
    '/dub',
  ]);
  expect(document.querySelectorAll('.home-destinations--secondary a')).toHaveLength(7);
  const icons = document.querySelectorAll('svg.home-feature-svg');
  expect(icons).toHaveLength(10);
  icons.forEach((icon) => expect(icon).toHaveAttribute('aria-hidden', 'true'));
  for (const key of ['design', 'dub', 'stories', 'audiobook', 'transcribe']) {
    expect(screen.getByText('homeUi.' + key)).toBeVisible();
  }
  expect(screen.queryByText('demo.dictation_lede')).not.toBeInTheDocument();
  expect(screen.queryByText('dub.supported_formats')).not.toBeInTheDocument();
  expect(screen.queryByText('clone.history_title')).not.toBeInTheDocument();
  expect(screen.queryByText('0')).not.toBeInTheDocument();
});

it.each([true, false])(
  'opens a saved Home project only when longform is idle: active=%s',
  async (active) => {
    const draft = {
      ...blankLongformDraft(),
      title: 'Saved synthetic book',
      script: 'Preserved saved manuscript',
    };
    projects.saved = [
      { id: 'saved', name: 'Saved synthetic book', mode: 'audiobook', updatedAt: 1, draft },
    ];
    longformSession.setState((state) => ({ ...state, active: active ? 'stories' : null }));
    render(<HomePage />);
    fireEvent.click(screen.getByRole('button', { name: /Saved synthetic book/ }));
    if (active) {
      await waitFor(() =>
        expect(screen.getByRole('alert')).toHaveTextContent('audiobook.blocked.busy'),
      );
      expect(projects.navigate).not.toHaveBeenCalled();
      expect(longformSession.state.drafts.audiobook.script).not.toBe('Preserved saved manuscript');
    } else {
      // Opening replaces the working draft, so nothing changes until confirmed.
      expect(await screen.findByText('projectActions.open')).toBeInTheDocument();
      expect(longformSession.state.drafts.audiobook.script).not.toBe('Preserved saved manuscript');
      fireEvent.click(screen.getByRole('button', { name: 'common.confirm' }));
      await waitFor(() => expect(projects.navigate).toHaveBeenCalledWith({ to: '/audiobook' }));
      expect(longformSession.state.drafts.audiobook.script).toBe('Preserved saved manuscript');
    }
  },
);

it('keeps the working draft and stays on Home when the project open is cancelled', async () => {
  const draft = { ...blankLongformDraft(), script: 'Saved manuscript' };
  projects.saved = [{ id: 'saved', name: 'Saved book', mode: 'audiobook', updatedAt: 1, draft }];
  const before = longformSession.state.drafts.audiobook.script;
  render(<HomePage />);
  fireEvent.click(screen.getByRole('button', { name: /Saved book/ }));
  fireEvent.click(await screen.findByRole('button', { name: 'common.cancel' }));
  await waitFor(() => expect(screen.queryByText('projectActions.open')).toBeNull());
  expect(projects.navigate).not.toHaveBeenCalled();
  expect(longformSession.state.drafts.audiobook.script).toBe(before);
});

it('warns before a saved dub replaces staged input and keeps it if canceled', async () => {
  projects.dubs = [{ id: 'saved', name: 'Saved dub', updated_at: 1735689600 }];
  const media = new File(['audio'], 'new.wav', { type: 'audio/wav' });
  setDubInputSelection({ media });
  render(<HomePage />);
  fireEvent.click(screen.getByRole('button', { name: /Saved dub/ }));
  expect(await screen.findByText('projectActions.open_discard_inputs')).toBeInTheDocument();
  expect(dubInputSelection.state.media).toBe(media);
  fireEvent.click(screen.getByRole('button', { name: 'common.cancel' }));
  await waitFor(() => expect(screen.queryByText('projectActions.open_discard_inputs')).toBeNull());
  expect(dubInputSelection.state.media).toBe(media);
  expect(projects.navigate).not.toHaveBeenCalled();
});

it('puts creation first for an empty library and omits the open-source credits block', () => {
  render(<HomePage />);
  expect(screen.getByRole('heading', { name: 'homeUi.startCreating' })).toBeVisible();
  expect(screen.queryByRole('heading', { name: 'homeUi.continueWorking' })).toBeNull();
  expect(screen.queryByRole('heading', { name: 'homeUi.title' })).toBeNull();
  expect(screen.queryByText('homeUi.subtitle')).toBeNull();
});

it.each([
  { mode: 'design', route: '/design' },
  { mode: 'clone', route: '/clone' },
])('resumes the newer $mode take across mixed timestamp formats', async ({ mode, route }) => {
  projects.dubs = [{ id: 'dub', name: 'Older dub', updated_at: 1735689600 }];
  projects.saved = [
    { id: 'book', name: 'Older book', mode: 'audiobook', updatedAt: 1735776000000 },
  ];
  projects.takes = [
    { id: 'old', text: 'Old take', mode, created_at: 1735603200 },
    { id: 'new', text: 'New take', mode, created_at: '2025-01-03T00:00:00Z' },
    { id: 'effect', text: 'Thunder', mode: 'sfx', created_at: '2025-01-04T00:00:00Z' },
    { id: 'conversion', text: 'Converted', mode: 'convert', created_at: '2025-01-05T00:00:00Z' },
  ];
  render(<HomePage />);
  fireEvent.click(screen.getByRole('button', { name: /common.resume.*New take/ }));
  await waitFor(() => expect(projects.navigate).toHaveBeenCalledWith({ to: route }));
});

it('features the newer project once ahead of an older take', () => {
  projects.saved = [
    { id: 'book', name: 'Latest book', mode: 'audiobook', updatedAt: 1735862400000 },
  ];
  projects.takes = [{ id: 'old', text: 'Old take', mode: 'clone', created_at: 1735603200 }];
  render(<HomePage />);
  expect(screen.getByRole('button', { name: /common.resume.*Latest book/ })).toBeVisible();
  expect(screen.getAllByText('Latest book')).toHaveLength(1);
});
