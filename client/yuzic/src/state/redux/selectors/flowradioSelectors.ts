import { createSelector } from '@reduxjs/toolkit';
import { useSelector } from 'react-redux';
import type { RootState } from '@/state/redux/store';
import type { FlowradioConnection } from '@/state/redux/slices/flowradioSlice';

const emptyConnection: FlowradioConnection = { serverUrl: '', isConnected: false };

// `?.`: i test che montano solo una parte dello store non hanno queste fette.
const selectFlowradioForActiveServer = createSelector(
  [(s: RootState) => s.flowradio?.byServer, (s: RootState) => s.servers?.activeServerId],
  (byServer, activeServerId): FlowradioConnection =>
    activeServerId ? byServer?.[activeServerId] ?? emptyConnection : emptyConnection,
);

export const selectFlowradioServerUrl = createSelector([selectFlowradioForActiveServer], c => c.serverUrl);
export const selectFlowradioConnected = createSelector([selectFlowradioForActiveServer], c => c.isConnected);

/**
 * FlowRadio è usabile: c'è un indirizzo e l'ultima prova di connessione è riuscita. È la
 * condizione con cui la voce «FlowRadio» del menu sostituisce l'Instant Mix.
 */
export function useIsFlowradioConfigured(): boolean {
  const serverUrl = useSelector(selectFlowradioServerUrl);
  const isConnected = useSelector(selectFlowradioConnected);
  return Boolean(serverUrl.trim() && isConnected);
}
