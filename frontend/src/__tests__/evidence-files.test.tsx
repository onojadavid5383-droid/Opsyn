// ============================================================
// U14 — evidence files in the Deployment drawer: someone allowed (the project's assigned department and people) gets
// a download button per complete file, and the file is handed to the browser under its own name; anyone else sees
// the names and why they can't download; a refusal from the server is said in words.
// ============================================================

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

vi.mock('../api/design.api', () => ({ designApi: { downloadEvidence: vi.fn() } }));
vi.mock('../features/network-map/design/designQueries', () => ({
  useDeployment: () => ({ isLoading: false, data: undefined }),
  useDeploymentAction: () => ({ mutate: vi.fn(), isPending: false, isError: false, error: null }),
  useDesignFeatures: () => ({ data: undefined }),
  useDeploymentQuantities: () => ({ data: undefined }),
}));

import { designApi } from '../api/design.api';
import { EvidenceFiles } from '../features/network-map/design/DeploymentDrawer';

const api = vi.mocked(designApi);
const FILES = [{ id: 'e1', filename: 'meter reading.png', size_bytes: 2048 }, { id: 'e2', filename: 'otdr.pdf', size_bytes: 3 * 1024 * 1024 }];

beforeEach(() => {
  api.downloadEvidence.mockReset();
  URL.createObjectURL = vi.fn(() => 'blob:evidence');
  URL.revokeObjectURL = vi.fn();
});

test('an allowed person downloads a file under its own name', async () => {
  const blob = new Blob(['png']);
  api.downloadEvidence.mockResolvedValue(blob);
  const saved: { href: string; download: string }[] = [];
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saved.push({ href: this.href, download: this.download });
  });
  render(<EvidenceFiles designId="d1" files={FILES} canDownload />);
  expect(screen.getByRole('button', { name: 'Download otdr.pdf' })).toHaveTextContent('Download otdr.pdf (3.0 MB)');
  await userEvent.click(screen.getByRole('button', { name: 'Download meter reading.png' }));
  await waitFor(() => expect(saved).toHaveLength(1));
  expect(api.downloadEvidence).toHaveBeenCalledWith('d1', 'e1');
  expect(URL.createObjectURL).toHaveBeenCalledWith(blob);
  expect(saved[0]).toEqual({ href: 'blob:evidence', download: 'meter reading.png' });
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:evidence');
  click.mockRestore();
});

test('someone not assigned sees the names and why they cannot download', () => {
  render(<EvidenceFiles designId="d1" files={FILES} canDownload={false} />);
  const box = screen.getByRole('group', { name: 'Evidence files' });
  expect(box).toHaveTextContent('meter reading.png (2 KB)');
  expect(box).toHaveTextContent("only the project's assigned department and people can download evidence");
  expect(screen.queryByRole('button')).toBeNull();
});

test('a refusal from the server is said in words', async () => {
  api.downloadEvidence.mockRejectedValue({ response: { status: 403 } });
  render(<EvidenceFiles designId="d1" files={FILES} canDownload />);
  await userEvent.click(screen.getByRole('button', { name: 'Download otdr.pdf' }));
  expect(await screen.findByRole('alert')).toHaveTextContent("Only the project's assigned department and people can download evidence.");
});

test('nothing is shown when there are no complete files', () => {
  const { container } = render(<EvidenceFiles designId="d1" files={[]} canDownload />);
  expect(container).toBeEmptyDOMElement();
});
