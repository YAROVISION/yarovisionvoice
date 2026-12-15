import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock('@tanstack/react-router', () => ({
  Link: ({ children, ...rest }: { children?: unknown }) => <a {...rest}>{children as never}</a>,
}));
vi.mock('./github-star', () => ({ GithubStar: () => null }));

import { SupportShortcut } from './support-shortcut';

afterEach(cleanup);

it('links to the Pro page with the Pro mark and label', () => {
  render(<SupportShortcut />);
  const links = screen.getAllByLabelText('supportPlans.get_pro');
  expect(links.length).toBeGreaterThan(0);
  expect(links[0]).toHaveAttribute('to', '/pro');
  expect(screen.getByText('supportPlans.pro')).toBeTruthy();
});
