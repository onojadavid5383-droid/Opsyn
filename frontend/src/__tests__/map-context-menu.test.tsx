// ============================================================
// The map's right-click menu (MapContextMenu) stays inside the map: opened
// near the bottom or right edge it shifts up / left so every item shows.
// (Its menu behaviour is covered in network-map.test.tsx.)
// ============================================================

import { render, screen } from '@testing-library/react';
import { Plus } from 'lucide-react';
import { MapContextMenu } from '../features/network-map/MapContextMenu';

// jsdom has no layout: give the map 400 x 300 and the menu 200 x 150
beforeEach(() => {
  const box = document.createElement('div');
  Object.defineProperties(box, { clientWidth: { value: 400 }, clientHeight: { value: 300 } });
  Object.defineProperty(HTMLElement.prototype, 'offsetParent', { configurable: true, get: () => box });
  Object.defineProperty(HTMLElement.prototype, 'offsetWidth', { configurable: true, get: () => 200 });
  Object.defineProperty(HTMLElement.prototype, 'offsetHeight', { configurable: true, get: () => 150 });
});
afterEach(() => {
  for (const k of ['offsetParent', 'offsetWidth', 'offsetHeight']) delete (HTMLElement.prototype as unknown as Record<string, unknown>)[k];
});

const actions = [{ id: 'add', label: 'Add a FAT here', icon: Plus, run: () => {} }];

describe('MapContextMenu position', () => {
  it('opens at the click when it fits', () => {
    render(<MapContextMenu title="Here" x={20} y={30} actions={actions} onClose={() => {}} />);
    expect(screen.getByRole('menu')).toHaveStyle({ left: '20px', top: '30px' });
  });

  it('shifts up and left near the bottom-right corner so all of it shows', () => {
    render(<MapContextMenu title="Here" x={350} y={280} actions={actions} onClose={() => {}} />);
    // 400 - 200 - 8 = 192; 300 - 150 - 8 = 142
    expect(screen.getByRole('menu')).toHaveStyle({ left: '192px', top: '142px' });
  });
});
