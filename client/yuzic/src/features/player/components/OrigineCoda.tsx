import React from 'react';
import { StyleSheet, View } from 'react-native';
import { useTranslation } from 'react-i18next';
import { Text } from '@/components/Text';
import { onDark, spacing, typography } from '@/constants/design';
import type { OrigineFlowRadio } from '@/features/playback/origineFlowRadio';
import { useIconSize } from '@/features/theme/useIconSize';
import { ASPETTO } from './origineAspetto';
import Pulsazione from './Pulsazione';

type Props = {
  origine: OrigineFlowRadio;
  evidenzia: boolean;
  /** Punti di energia in media dei prossimi brani; null se non si mostrano. */
  energia: number | null;
};

/** Quale frase riassume l'energia della coda. */
const fraseEnergia = (punti: number) => {
  if (punti === 0) return 'playing.flowradio.averageSame';
  return punti < 0 ? 'playing.flowradio.averageCalmer' : 'playing.flowradio.averageMoreEnergetic';
};

/** Dice che la coda l'ha creata FlowRadio, come, da quale brano e quanto ne cambia l'energia. */
const OrigineCoda: React.FC<Props> = ({ origine, evidenzia, energia }) => {
  const { t } = useTranslation();
  const icons = useIconSize();
  const { Icona, colore, frase } = ASPETTO[origine.tipo];
  return (
    <View testID="queue-flowradio-origin" style={styles.riga}>
      <Pulsazione attiva={evidenzia}>
        <Icona size={icons.badge} color={colore} />
      </Pulsazione>
      <View style={styles.testi}>
        <Text style={styles.testo} numberOfLines={2}>{t(frase, { song: origine.seme })}</Text>
        {energia !== null && (
          <Text style={styles.testo}>{t(fraseEnergia(energia), { value: Math.abs(energia) })}</Text>
        )}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  riga: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.tight,
    marginBottom: spacing.md,
  },
  testo: {
    ...typography.caption,
    color: onDark.subtext,
  },
  testi: {
    flexShrink: 1,
  },
});

export default OrigineCoda;
