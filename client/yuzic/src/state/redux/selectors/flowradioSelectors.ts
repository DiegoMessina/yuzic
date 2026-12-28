import { createSelector } from '@reduxjs/toolkit';
import { useSelector } from 'react-redux';
import type { RootState } from '@/state/redux/store';
import { emptyConnection, type FlowradioConnection } from '@/state/redux/slices/flowradioSlice';

// `?.`: i test che montano solo una parte dello store non hanno queste fette.
const selectFlowradioForActiveServer = createSelector(
  [(s: RootState) => s.flowradio?.byServer, (s: RootState) => s.servers?.activeServerId],
  (byServer, activeServerId): FlowradioConnection =>
    activeServerId ? byServer?.[activeServerId] ?? emptyConnection : emptyConnection,
);

export const selectFlowradioServerUrl = createSelector([selectFlowradioForActiveServer], c => c.serverUrl);
export const selectFlowradioConnected = createSelector([selectFlowradioForActiveServer], c => c.isConnected);

/** Accese finché non le si spegne: chi aggiorna ha uno stato salvato senza queste voci. */
export const selectMostraSomiglianza = (s: RootState): boolean => s.flowradio?.mostraSomiglianza ?? true;
export const selectMostraEnergia = (s: RootState): boolean => s.flowradio?.mostraEnergia ?? true;

/**
 * FlowRadio è usabile: l'ultima prova di connessione è riuscita (cambiare l'indirizzo la
 * invalida). È la condizione con cui la voce «FlowRadio» del menu sostituisce l'Instant Mix.
 */
export function useIsFlowradioConfigured(): boolean {
  return useSelector(selectFlowradioConnected);
}
