import reducer, {
  disconnectFlowradio,
  setFlowradioConnected,
  setFlowradioServerUrl,
  setMostraSomiglianza,
} from './flowradioSlice';
import { removeServer } from './serversSlice';

describe('flowradioSlice', () => {
  it('salva l\'indirizzo per server', () => {
    const state = reducer(undefined, setFlowradioServerUrl({ serverId: 's1', value: 'http://nas:8000' }));
    expect(state.byServer.s1).toEqual({ serverUrl: 'http://nas:8000', isConnected: false });
    expect(state.byServer.s2).toBeUndefined();
  });

  it('segna la connessione riuscita', () => {
    const state = reducer(
      reducer(undefined, setFlowradioServerUrl({ serverId: 's1', value: 'http://nas:8000' })),
      setFlowradioConnected({ serverId: 's1', value: true }),
    );
    expect(state.byServer.s1.isConnected).toBe(true);
  });

  it('cambiare l\'indirizzo annulla la connessione già provata', () => {
    const connesso = reducer(
      reducer(undefined, setFlowradioServerUrl({ serverId: 's1', value: 'http://nas:8000' })),
      setFlowradioConnected({ serverId: 's1', value: true }),
    );
    const state = reducer(connesso, setFlowradioServerUrl({ serverId: 's1', value: 'http://altro:8000' }));
    expect(state.byServer.s1).toEqual({ serverUrl: 'http://altro:8000', isConnected: false });
  });

  it('disconnettere svuota indirizzo e connessione', () => {
    const connesso = reducer(
      reducer(undefined, setFlowradioServerUrl({ serverId: 's1', value: 'http://nas:8000' })),
      setFlowradioConnected({ serverId: 's1', value: true }),
    );
    expect(reducer(connesso, disconnectFlowradio({ serverId: 's1' })).byServer.s1)
      .toEqual({ serverUrl: '', isConnected: false });
  });

  it('la somiglianza si mostra finché non la si spegne', () => {
    const iniziale = reducer(undefined, { type: 'avvio' });
    expect(iniziale.mostraSomiglianza).toBe(true);
    expect(reducer(iniziale, setMostraSomiglianza(false)).mostraSomiglianza).toBe(false);
  });

  it('un server rimosso viene dimenticato', () => {
    const state = reducer(
      reducer(undefined, setFlowradioServerUrl({ serverId: 's1', value: 'http://nas:8000' })),
      removeServer('s1'),
    );
    expect(state.byServer.s1).toBeUndefined();
  });
});
