import React, { useEffect, type ReactNode } from 'react';
import { StyleSheet } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withDelay, withTiming } from 'react-native-reanimated';
import { motion, spacing, stateLayer } from '@/constants/design';
import { useRadius } from '@/features/theme/useRadius';
import { useReducedMotion } from '@/features/theme/useReducedMotion';

type Props = {
  /** Dopo quanti ms si anima la riga; null se non è appena arrivata. */
  ritardo: number | null;
  colore: string;
  children: ReactNode;
};

/** Una riga della coda che, appena arrivata, scivola al suo posto e si accende per un attimo. */
const RigaNuova: React.FC<Props> = ({ ritardo, colore, children }) => {
  const rad = useRadius();
  const reduced = useReducedMotion();
  /** Da 1 (appena arrivata) a 0 (una riga come le altre). */
  const novita = useSharedValue(0);

  useEffect(() => {
    if (ritardo === null) return;
    novita.value = 1;
    novita.value = withDelay(ritardo, withTiming(0, { duration: motion.indeterminate }));
  }, [novita, ritardo]);

  const spostamento = reduced ? 0 : spacing.xl;
  const stileRiga = useAnimatedStyle(() => ({ transform: [{ translateX: novita.value * spostamento }] }));
  const stileLuce = useAnimatedStyle(() => ({ opacity: novita.value * stateLayer.disabledTextOpacity }));

  return (
    <Animated.View style={stileRiga}>
      <Animated.View
        pointerEvents="none"
        style={[StyleSheet.absoluteFill, { backgroundColor: colore, borderRadius: rad.md }, stileLuce]}
      />
      {children}
    </Animated.View>
  );
};

export default RigaNuova;
