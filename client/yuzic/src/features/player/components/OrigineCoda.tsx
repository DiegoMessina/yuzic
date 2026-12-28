import React from 'react';
import { StyleSheet, View } from 'react-native';
import { useTranslation } from 'react-i18next';
import { Text } from '@/components/Text';
import { onDark, spacing, typography } from '@/constants/design';
import type { OrigineFlowRadio } from '@/features/playback/origineFlowRadio';
import { useIconSize } from '@/features/theme/useIconSize';
import { ASPETTO } from './origineAspetto';
import Pulsazione from './Pulsazione';

/** Dice che la coda l'ha creata FlowRadio, come e da quale brano. */
const OrigineCoda: React.FC<{ origine: OrigineFlowRadio; evidenzia: boolean }> = ({ origine, evidenzia }) => {
  const { t } = useTranslation();
  const icons = useIconSize();
  const { Icona, colore, frase } = ASPETTO[origine.tipo];
  return (
    <View testID="queue-flowradio-origin" style={styles.riga}>
      <Pulsazione attiva={evidenzia}>
        <Icona size={icons.badge} color={colore} />
      </Pulsazione>
      <Text style={styles.testo} numberOfLines={2}>{t(frase, { song: origine.seme })}</Text>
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
    flexShrink: 1,
  },
});

export default OrigineCoda;
