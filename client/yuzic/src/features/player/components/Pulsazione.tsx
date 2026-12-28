import React, { useEffect, type ReactNode } from 'react';
import Animated, { useAnimatedStyle, useSharedValue, withSequence, withTiming } from 'react-native-reanimated';
import { motion } from '@/constants/design';
import { useReducedMotion } from '@/features/theme/useReducedMotion';

/** Ingrandisce per un attimo il contenuto ogni volta che `attiva` diventa vero. */
const Pulsazione: React.FC<{ attiva: boolean; children: ReactNode }> = ({ attiva, children }) => {
  const reduced = useReducedMotion();
  const scala = useSharedValue(1);

  useEffect(() => {
    if (!attiva || reduced) return;
    scala.value = withSequence(
      withTiming(1.4, { duration: motion.quick }),
      withTiming(1, { duration: motion.modeChange }),
    );
  }, [attiva, reduced, scala]);

  const stile = useAnimatedStyle(() => ({ transform: [{ scale: scala.value }] }));
  return <Animated.View style={stile}>{children}</Animated.View>;
};

export default Pulsazione;
