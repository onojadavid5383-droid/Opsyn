// Stable colours for individual toolbar choices, independent of selection state.
const KEYS = [
  '1x2 FDT', '1x2 dual FDT', '1x4 FDT', '1x4 dual FDT', '1x8 FAT', '1x9 FAT', '1x16 FAT',
  'POP', 'SITE', 'OLT', 'ROOM', 'RACK', 'ROUTER', 'SWITCH', 'WDM', 'ODF',
  'CABINET', 'FDT', 'FAT', 'SPLITTER', 'CLOSURE', 'ENCLOSURE', 'POLE', 'MANHOLE', 'HANDHOLE', 'ONU', 'CUSTOMER_ENDPOINT',
  'BOX_TO_BOX', 'DROP', 'FEEDER', 'PICKUP', 'CLOSURE_FDT', 'DISTRIBUTION', 'INTERNAL',
  'Splitters', 'Cables', 'Core and active equipment', 'Distribution equipment', 'Civil and support structures', 'Customer premises',
  'Select', 'Pan', 'Measure', 'Add a device', 'Move', 'Delete', 'Draw a cable', 'Connect (feeds)', 'Split a cable', 'Extend a cable', 'Redraw a cable', 'Undo', 'Redo',
  'Concrete pole', 'Galvanized pole', 'Wooden pole',
];

export function toolColor(key: string): string {
  const index = KEYS.indexOf(key);
  const hue = index >= 0 ? (index * 137.508) % 360 : [...key].reduce((n, char) => (n * 31 + char.charCodeAt(0)) % 360, 0);
  return `hsl(${hue.toFixed(2)}, 65%, 38%)`;
}
