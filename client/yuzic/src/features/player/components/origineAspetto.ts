import { Moon, Radio, Zap } from 'lucide-react-native';
import { flowradioColor } from '@/constants/design';
import type { OrigineFlowRadio } from '@/features/playback/origineFlowRadio';

/** Icona, colore e frase di ogni tipo di coda FlowRadio: gli stessi sui tasti del player e nella coda. */
export const ASPETTO: Record<OrigineFlowRadio['tipo'], { Icona: typeof Moon; colore: string; frase: string }> = {
  radio: { Icona: Radio, colore: flowradioColor.radio, frase: 'playing.flowradio.queueRadio' },
  tranquillo: { Icona: Moon, colore: flowradioColor.tranquillo, frase: 'playing.flowradio.queueCalmer' },
  energico: { Icona: Zap, colore: flowradioColor.energico, frase: 'playing.flowradio.queueMoreEnergetic' },
};
