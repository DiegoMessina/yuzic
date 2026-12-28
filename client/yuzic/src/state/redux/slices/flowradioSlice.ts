import { createSlice, PayloadAction } from '@reduxjs/toolkit';
import { removeServer } from '@/state/redux/slices/serversSlice';

/**
 * FlowRadio per ogni server musicale (Navidrome). Il servizio FlowRadio non ha password
 * (sta nella rete di casa o dietro una VPN, come da progetto), quindi qui non c'è nessuna
 * credenziale da mettere nel keystore: l'indirizzo e l'esito dell'ultima prova di connessione.
 */
export interface FlowradioConnection {
  serverUrl: string;
  /** L'ultima prova di connessione a GET /stato è riuscita. */
  isConnected: boolean;
}

interface FlowradioState {
  byServer: Record<string, FlowradioConnection>;
  /** La coda mostra quanto ogni brano somiglia a quello di partenza. Vale per tutti i server. */
  mostraSomiglianza: boolean;
  /** La coda mostra quanto ogni brano è più energico o più tranquillo di quello di partenza. */
  mostraEnergia: boolean;
}

export const emptyConnection: FlowradioConnection = { serverUrl: '', isConnected: false };

const initialState: FlowradioState = { byServer: {}, mostraSomiglianza: true, mostraEnergia: true };

function getOrCreate(state: FlowradioState, serverId: string): FlowradioConnection {
  if (!state.byServer[serverId]) state.byServer[serverId] = { ...emptyConnection };
  return state.byServer[serverId];
}

type ServerRef = { serverId: string };

const flowradioSlice = createSlice({
  name: 'flowradio',
  initialState,
  reducers: {
    /** Cambiare l'indirizzo invalida la prova di connessione fatta con quello vecchio. */
    setFlowradioServerUrl(state, action: PayloadAction<ServerRef & { value: string }>) {
      const entry = getOrCreate(state, action.payload.serverId);
      entry.serverUrl = action.payload.value;
      entry.isConnected = false;
    },
    setFlowradioConnected(state, action: PayloadAction<ServerRef & { value: boolean }>) {
      getOrCreate(state, action.payload.serverId).isConnected = action.payload.value;
    },
    setMostraSomiglianza(state, action: PayloadAction<boolean>) {
      state.mostraSomiglianza = action.payload;
    },
    setMostraEnergia(state, action: PayloadAction<boolean>) {
      state.mostraEnergia = action.payload;
    },
    disconnectFlowradio(state, action: PayloadAction<ServerRef>) {
      state.byServer[action.payload.serverId] = { ...emptyConnection };
    },
  },
  // Un server rimosso dall'utente si dimentica anche qui.
  extraReducers: builder => {
    builder.addCase(removeServer, (state, action) => {
      delete state.byServer[action.payload];
    });
  },
});

export const {
  setFlowradioServerUrl,
  setFlowradioConnected,
  setMostraSomiglianza,
  setMostraEnergia,
  disconnectFlowradio,
} = flowradioSlice.actions;

export default flowradioSlice.reducer;
