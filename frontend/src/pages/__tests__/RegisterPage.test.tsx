import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import RegisterPage from '../RegisterPage';

/**
 * Render-level safety net for RegisterPage, written before adopting the shared
 * form-field primitives. Pins the tab/mode structure and key fields so the
 * refactor can't silently drop a field or break the server/agent switch.
 */

let mockIsAdmin = true;
let mockPathAdminOnly = false;
jest.mock('../../contexts/AuthContext', () => ({
  useAuth: () => ({
    user: {
      username: 'admin',
      is_admin: mockIsAdmin,
      can_modify_servers: true,
      ui_permissions: {
        register_service: ['all'],
        publish_agent: ['all'],
      },
    },
  }),
}));
jest.mock('../../hooks/useDuplicateCheck', () => ({
  useDuplicateCheck: () => ({
    runCheck: jest.fn(),
    collisionWith: [],
    advisoryMatches: [],
    showModal: false,
    closeModal: jest.fn(),
    reset: jest.fn(),
  }),
}));
jest.mock('../../components/DuplicateCheckModal', () => {
  const M = () => null;
  M.displayName = 'DuplicateCheckModal';
  return M;
});

// Discovery Identity is gated on the egress-auth feature + a gateway, exactly as
// in the edit modal, so both signals are controllable per test.
const mockIsEgressAuthEnabled = jest.fn<Promise<boolean>, []>();
let mockDeploymentMode: 'with-gateway' | 'registry-only' = 'with-gateway';
jest.mock('../../utils/egressAuth', () => ({
  isEgressAuthEnabled: () => mockIsEgressAuthEnabled(),
}));
jest.mock('../../hooks/useRegistryConfig', () => ({
  useRegistryConfig: () => ({
    config: {
      deployment_mode: mockDeploymentMode,
      registration_path_admin_only: mockPathAdminOnly,
    },
    loading: false,
    error: null,
  }),
}));

beforeEach(() => {
  mockIsAdmin = true;
  mockPathAdminOnly = false;
  mockDeploymentMode = 'with-gateway';
  mockIsEgressAuthEnabled.mockReset();
  mockIsEgressAuthEnabled.mockResolvedValue(true);
});

async function renderPage() {
  const result = render(
    <MemoryRouter>
      <RegisterPage />
    </MemoryRouter>,
  );
  // The egress-feature probe resolves after mount; flush it so the gated
  // discovery controls have settled before any assertion.
  await waitFor(() => expect(mockIsEgressAuthEnabled).toHaveBeenCalled());
  return result;
}

describe('RegisterPage', () => {
  it('defaults to the server registration form with its core fields', async () => {
    await renderPage();
    expect(screen.getByText('Server Name *')).toBeInTheDocument();
    expect(screen.getByText('Path *')).toBeInTheDocument();
    expect(screen.getByText('Deployment Type *')).toBeInTheDocument();
  });

  it('switches to the agent form when the Agent tab is selected', async () => {
    await renderPage();
    // Click the Agent registration-type tab.
    fireEvent.click(screen.getByText('A2A Agent'));
    expect(screen.getByText('Agent Name *')).toBeInTheDocument();
  });

  describe('server path follows the name', () => {
    const nameInput = () => screen.getByPlaceholderText('e.g., My Custom Server');
    const pathInput = () => screen.getByPlaceholderText('/my-server') as HTMLInputElement;

    it('updates on every keystroke, not just the first', async () => {
      await renderPage();
      await userEvent.type(nameInput(), 'My Cool Server');
      expect(pathInput().value).toBe('/my-cool-server');
    });

    it('follows a change to the first letter of the name', async () => {
      await renderPage();
      await userEvent.type(nameInput(), 'Weather');
      await userEvent.clear(nameInput());
      await userEvent.type(nameInput(), 'Feather');
      expect(pathInput().value).toBe('/feather');
    });

    it('keeps a hand-edited path when the name changes, and follows again once cleared', async () => {
      await renderPage();
      await userEvent.type(nameInput(), 'Weather');
      await userEvent.clear(pathInput());
      await userEvent.type(pathInput(), '/weather-2');
      await userEvent.type(nameInput(), ' API');
      expect(pathInput().value).toBe('/weather-2');

      await userEvent.clear(pathInput());
      await userEvent.type(nameInput(), 's');
      expect(pathInput().value).toBe('/weather-apis');
    });
  });

  describe('path is admin-only (REGISTRATION_PATH_ADMIN_ONLY)', () => {
    const serverName = () => screen.getByPlaceholderText('e.g., My Custom Server');
    const serverPath = () => screen.getByPlaceholderText('/my-server') as HTMLInputElement;

    it('locks the server path for a non-admin but still derives it from the name', async () => {
      mockIsAdmin = false;
      mockPathAdminOnly = true;
      await renderPage();
      await userEvent.type(serverName(), 'test_bot');
      expect(serverPath().readOnly).toBe(true);
      expect(serverPath().value).toBe('/test-bot');
      expect(screen.getByText('Set from the name. Only administrators can change it.')).toBeInTheDocument();
    });

    it('locks the agent path for a non-admin', async () => {
      mockIsAdmin = false;
      mockPathAdminOnly = true;
      await renderPage();
      fireEvent.click(screen.getByText('A2A Agent'));
      expect((screen.getByPlaceholderText('/my-agent') as HTMLInputElement).readOnly).toBe(true);
    });

    it('leaves the path editable for an admin', async () => {
      mockIsAdmin = true;
      mockPathAdminOnly = true;
      await renderPage();
      expect(serverPath().readOnly).toBe(false);
    });

    it('leaves the path editable for everyone when the setting is off', async () => {
      mockIsAdmin = false;
      mockPathAdminOnly = false;
      await renderPage();
      expect(serverPath().readOnly).toBe(false);
    });
  });

  it('marks the agent path as required, like the server path', async () => {
    await renderPage();
    fireEvent.click(screen.getByText('A2A Agent'));
    expect(screen.getAllByText('Path *')).toHaveLength(1);
    expect((screen.getByPlaceholderText('/my-agent') as HTMLInputElement).required).toBe(true);
  });

  it('keeps the agent path locked but filled from the name for a non-admin', async () => {
    mockIsAdmin = false;
    mockPathAdminOnly = true;
    await renderPage();
    fireEvent.click(screen.getByText('A2A Agent'));
    await userEvent.type(screen.getByPlaceholderText('e.g., My AI Agent'), 'Trip Planner');
    const path = screen.getByPlaceholderText('/my-agent') as HTMLInputElement;
    expect(path.value).toBe('/trip-planner');
    expect(path.readOnly).toBe(true);
  });

  it('makes the agent path follow the name too', async () => {
    await renderPage();
    fireEvent.click(screen.getByText('A2A Agent'));
    await userEvent.type(screen.getByPlaceholderText('e.g., My AI Agent'), 'Trip Planner');
    expect((screen.getByPlaceholderText('/my-agent') as HTMLInputElement).value).toBe('/trip-planner');
  });

  it('offers Quick Form and JSON Upload registration modes', async () => {
    await renderPage();
    expect(screen.getByText('Quick Form')).toBeInTheDocument();
    expect(screen.getByText('JSON Upload')).toBeInTheDocument();
  });

  it('offers OAuth 2.0 but no OAuth 2.1 scheme (discovery is not a scheme)', async () => {
    await renderPage();
    expect(screen.getByText('OAuth 2.0 (client credentials)')).toBeInTheDocument();
    expect(screen.queryByText(/OAuth 2\.1 \(delegated/)).not.toBeInTheDocument();
  });

  it('reveals the OAuth 2.1 discovery config when the discovery toggle is checked', async () => {
    await renderPage();
    const toggle = screen.getByRole('checkbox', {
      name: /Discovery Identity \(OAuth 2\.1\)/,
    });
    fireEvent.click(toggle);
    expect(
      screen.getByRole('heading', { name: 'Discovery Identity (OAuth 2.1)' }),
    ).toBeInTheDocument();
  });

  it('offers no discovery identity when the egress feature is disabled', async () => {
    mockIsEgressAuthEnabled.mockResolvedValue(false);
    await renderPage();
    expect(
      screen.queryByRole('checkbox', { name: /Discovery Identity \(OAuth 2\.1\)/ }),
    ).not.toBeInTheDocument();
  });

  it('offers no discovery identity in registry-only mode', async () => {
    mockDeploymentMode = 'registry-only';
    await renderPage();
    expect(
      screen.queryByRole('checkbox', { name: /Discovery Identity \(OAuth 2\.1\)/ }),
    ).not.toBeInTheDocument();
  });
});
