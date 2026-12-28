import React, { type ReactNode } from 'react';
import { act, fireEvent, render } from '@testing-library/react-native';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';

import FlowradioView from './';
import serversReducer, { addServer, setActiveServer } from '@/state/redux/slices/serversSlice';
import flowradioReducer, {
  setFlowradioConnected,
  setFlowradioServerUrl,
} from '@/state/redux/slices/flowradioSlice';
import settingsAppearanceReducer from '@/features/settings/appearance/state';

// Solo i confini: la chiamata HTTP, il toast e le traduzioni.
jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), back: jest.fn() }),
}));

jest.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

jest.mock('@/components/toast', () => ({
  notify: { success: jest.fn(), error: jest.fn(), info: jest.fn() },
}));

jest.mock('@/providers/integration/flowradio', () => ({
  testConnection: (...args: unknown[]) => mockTestConnection(...args),
}));

const mockTestConnection = jest.fn();

import { notify } from '@/components/toast';

const SERVER_ID = 'server-1';

function makeStore() {
  const store = configureStore({
    reducer: {
      servers: serversReducer,
      flowradio: flowradioReducer,
      settingsAppearance: settingsAppearanceReducer,
    },
  });
  store.dispatch(addServer({
    id: SERVER_ID,
    type: 'navidrome',
    serverUrl: 'https://music.example',
    username: 'listener',
    isAuthenticated: true,
  }));
  store.dispatch(setActiveServer(SERVER_ID));
  return store;
}

type Store = ReturnType<typeof makeStore>;

async function renderScreen(store: Store) {
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <Provider store={store}>{children}</Provider>
  );
  Wrapper.displayName = 'TestStoreWrapper';
  return render(<FlowradioView />, { wrapper: Wrapper });
}

const connection = (store: Store) => store.getState().flowradio.byServer[SERVER_ID];

describe('FlowradioView', () => {
  beforeEach(() => {
    jest.useFakeTimers();
    mockTestConnection.mockReset().mockResolvedValue({ versione: '0.1.0', brani_analizzati: 1, in_coda: 0 });
    (notify.error as jest.Mock).mockClear();
    (notify.info as jest.Mock).mockClear();
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  it('si collega dopo che l\'indirizzo supera la prova di connessione', async () => {
    const store = makeStore();
    const view = await renderScreen(store);

    await fireEvent.changeText(view.getByPlaceholderText('settings.flowradio.serverUrlPlaceholder'), 'http://nas:8000');
    await act(async () => {
      jest.advanceTimersByTime(500);
    });
    await act(async () => {});

    expect(mockTestConnection).toHaveBeenCalledWith('http://nas:8000');
    expect(connection(store)).toEqual({ serverUrl: 'http://nas:8000', isConnected: true });
  });

  it('resta spento e avvisa se la prova fallisce, senza riprovare all\'infinito', async () => {
    mockTestConnection.mockRejectedValue(new Error('rete'));
    const store = makeStore();
    const view = await renderScreen(store);

    await fireEvent.changeText(view.getByPlaceholderText('settings.flowradio.serverUrlPlaceholder'), 'http://nas:8000');
    await act(async () => {
      jest.advanceTimersByTime(500);
    });
    await act(async () => {});
    await act(async () => {
      jest.advanceTimersByTime(5000);
    });

    expect(connection(store).isConnected).toBe(false);
    expect(notify.error).toHaveBeenCalledWith('settings.flowradio.connectionFailed');
    expect(mockTestConnection).toHaveBeenCalledTimes(1);
  });

  it('un indirizzo vuoto non viene provato', async () => {
    const store = makeStore();
    await renderScreen(store);
    await act(async () => {
      jest.advanceTimersByTime(1000);
    });
    expect(mockTestConnection).not.toHaveBeenCalled();
  });

  it('una prova lenta del vecchio indirizzo non collega quello nuovo', async () => {
    let rispondi: (v: unknown) => void = () => {};
    mockTestConnection.mockImplementationOnce(() => new Promise(r => { rispondi = r; }));
    const store = makeStore();
    store.dispatch(setFlowradioServerUrl({ serverId: SERVER_ID, value: 'http://vecchio:8000' }));
    store.dispatch(setFlowradioConnected({ serverId: SERVER_ID, value: true }));
    const view = await renderScreen(store);

    await fireEvent.press(view.getByLabelText('a11y.common.checkConnection'));
    expect(mockTestConnection).toHaveBeenCalledWith('http://vecchio:8000');
    await fireEvent.changeText(view.getByPlaceholderText('settings.flowradio.serverUrlPlaceholder'), 'http://nuovo:8000');
    await act(async () => { rispondi({ versione: '0.1.0', brani_analizzati: 1, in_coda: 0 }); });

    expect(connection(store)).toEqual({ serverUrl: 'http://nuovo:8000', isConnected: false });
  });

  it('somiglianza ed energia si spengono da qui, solo a servizio collegato', async () => {
    const store = makeStore();
    const view = await renderScreen(store);
    expect(view.queryByLabelText('settings.flowradio.showSimilarity')).toBeNull();

    await act(async () => {
      store.dispatch(setFlowradioServerUrl({ serverId: SERVER_ID, value: 'http://nas:8000' }));
      store.dispatch(setFlowradioConnected({ serverId: SERVER_ID, value: true }));
    });
    await fireEvent(view.getByLabelText('settings.flowradio.showSimilarity'), 'valueChange', false);

    expect(store.getState().flowradio).toMatchObject({ mostraSomiglianza: false, mostraEnergia: true });
    await fireEvent(view.getByLabelText('settings.flowradio.showEnergy'), 'valueChange', false);
    expect(store.getState().flowradio.mostraEnergia).toBe(false);
  });

  it('disconnettere svuota indirizzo e connessione', async () => {
    const store = makeStore();
    store.dispatch(setFlowradioServerUrl({ serverId: SERVER_ID, value: 'http://nas:8000' }));
    store.dispatch(setFlowradioConnected({ serverId: SERVER_ID, value: true }));
    const view = await renderScreen(store);

    await fireEvent.press(view.getByText('settings.flowradio.disconnect'));
    await act(async () => {});

    expect(connection(store)).toEqual({ serverUrl: '', isConnected: false });
    expect(notify.info).toHaveBeenCalledWith('settings.flowradio.disconnected');
  });
});
