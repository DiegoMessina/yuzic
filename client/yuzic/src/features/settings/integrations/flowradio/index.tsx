import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useDispatch, useSelector } from 'react-redux';
import { notify } from '@/components/toast';

import SettingsScreen from '../../components/SettingsScreen';
import SettingsCardHeader from '../../components/SettingsCardHeader';
import SettingsAuthCard from '../../components/SettingsAuthCard';
import SettingsToggleGroup from '../../components/SettingsToggleGroup';
import SettingsDisconnectButton from '../../components/SettingsDisconnectButton';
import * as flowradio from '@/providers/integration/flowradio';

import {
  selectFlowradioConnected,
  selectFlowradioServerUrl,
  selectMostraEnergia,
  selectMostraSomiglianza,
} from '@/state/redux/selectors/flowradioSelectors';
import {
  disconnectFlowradio,
  setFlowradioConnected,
  setFlowradioServerUrl,
  setMostraEnergia,
  setMostraSomiglianza,
} from '@/state/redux/slices/flowradioSlice';
import { selectActiveServer } from '@/state/redux/selectors/serversSelectors';

/**
 * Impostazione di FlowRadio: l'indirizzo del servizio e la prova di connessione (GET /stato).
 * Finché la prova non riesce, la voce «FlowRadio» del menu del brano non compare e resta
 * l'Instant Mix originale.
 */
const FlowradioView: React.FC = () => {
  const { t } = useTranslation();
  const dispatch = useDispatch();
  const activeServer = useSelector(selectActiveServer);
  const serverId = activeServer?.id ?? '';

  const serverUrl = useSelector(selectFlowradioServerUrl);
  const isConnected = useSelector(selectFlowradioConnected);
  const mostraEnergia = useSelector(selectMostraEnergia);
  const mostraSomiglianza = useSelector(selectMostraSomiglianza);
  const [isLoading, setIsLoading] = useState(false);
  const ultimoIndirizzo = useRef(serverUrl);
  ultimoIndirizzo.current = serverUrl;

  const prova = useCallback(async (annullata: () => boolean = () => false) => {
    // L'esito vale solo per l'indirizzo provato: se intanto è cambiato, lo si scarta.
    const isCancelled = () => annullata() || ultimoIndirizzo.current !== serverUrl;
    setIsLoading(true);
    try {
      await flowradio.testConnection(serverUrl);
      if (!isCancelled()) dispatch(setFlowradioConnected({ serverId, value: true }));
    } catch {
      if (!isCancelled()) {
        dispatch(setFlowradioConnected({ serverId, value: false }));
        notify.error(t('settings.flowradio.connectionFailed'));
      }
    } finally {
      if (!isCancelled()) setIsLoading(false);
    }
  }, [dispatch, serverId, serverUrl, t]);

  // Dopo che si smette di scrivere l'indirizzo, lo si prova da soli.
  useEffect(() => {
    if (!serverUrl.trim() || isConnected) return;
    let cancelled = false;
    const timeout = setTimeout(() => { void prova(() => cancelled); }, 500);
    return () => { cancelled = true; clearTimeout(timeout); };
    // `prova` cambia con l'indirizzo: basta riprovare quando cambiano indirizzo o esito.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [serverUrl, isConnected]);

  const handlePing = () => {
    if (!serverUrl.trim() || isLoading) return;
    void prova();
  };

  const handleDisconnect = () => {
    dispatch(disconnectFlowradio({ serverId }));
    notify.info(t('settings.flowradio.disconnected'));
  };

  if (!activeServer) return null;

  return (
    <SettingsScreen title={t('settings.flowradio.title')}>
      <SettingsCardHeader subtle title={t('settings.flowradio.credentialsHelper')} />
      <SettingsAuthCard
        fields={[
          {
            label: t('settings.flowradio.serverUrl'),
            value: serverUrl,
            onChangeText: v => dispatch(setFlowradioServerUrl({ serverId, value: v })),
            placeholder: t('settings.flowradio.serverUrlPlaceholder'),
          },
        ]}
        isAuthenticated={isConnected}
        isLoading={isLoading}
        connectivityLabel={t('settings.flowradio.connectivity')}
        onConnectivityPress={handlePing}
      />

      {isConnected && (
        <SettingsToggleGroup
          items={[{
            label: t('settings.flowradio.showSimilarity'),
            subtext: t('settings.flowradio.showSimilaritySubtext'),
            value: mostraSomiglianza,
            onValueChange: v => { dispatch(setMostraSomiglianza(v)); },
          }, {
            label: t('settings.flowradio.showEnergy'),
            subtext: t('settings.flowradio.showEnergySubtext'),
            value: mostraEnergia,
            onValueChange: v => { dispatch(setMostraEnergia(v)); },
          }]}
        />
      )}

      {isConnected && (
        <SettingsDisconnectButton label={t('settings.flowradio.disconnect')} onPress={handleDisconnect} />
      )}
    </SettingsScreen>
  );
};

export default FlowradioView;
