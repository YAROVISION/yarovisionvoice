import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';

import { SupportShortcut } from './support-shortcut';

afterEach(cleanup);

it('renders nothing when Pro and GitHub star shortcuts are disabled', () => {
  const { container } = render(<SupportShortcut />);
  expect(container.firstChild).toBeNull();
});
