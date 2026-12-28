import React from 'react';
import { StyleSheet, View } from 'react-native';
import { useTranslation } from 'react-i18next';
import { Text } from '@/components/Text';
import { flowradioColor, onDark, spacing, typography } from '@/constants/design';

/** Con il segno sempre scritto: «+12», «−12», «0». */
const conSegno = (punti: number) => `${punti > 0 ? '+' : punti < 0 ? '−' : ''}${Math.abs(punti)}`;

type Props = {
  /** Quanto somiglia al brano di partenza, da 0 a 100; null se non si mostra. */
  percentuale: number | null;
  /** Punti di energia rispetto al brano di partenza; null se non si mostrano. */
  energia: number | null;
};

/** In fondo a una riga della coda: energia e somiglianza rispetto al brano da cui è partito FlowRadio. */
const MisureBrano: React.FC<Props> = ({ percentuale, energia }) => {
  const { t } = useTranslation();
  if (percentuale === null && energia === null) return null;
  return (
    <View style={styles.colonna}>
      {energia !== null && (
        <Text
          style={[styles.testo, energia !== 0 && {
            color: energia < 0 ? flowradioColor.tranquillo : flowradioColor.energico,
          }]}
          accessibilityLabel={t('playing.flowradio.energy', { value: conSegno(energia) })}
        >
          {conSegno(energia)}
        </Text>
      )}
      {percentuale !== null && (
        <Text style={styles.testo} accessibilityLabel={t('playing.flowradio.similarity', { value: percentuale })}>
          {`${percentuale}%`}
        </Text>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  colonna: {
    alignItems: 'flex-end',
    marginHorizontal: spacing.sm,
  },
  testo: {
    ...typography.caption,
    color: onDark.subtext,
  },
});

export default MisureBrano;
