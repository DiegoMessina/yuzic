import React, { useEffect, useRef, useState } from 'react';
import { View, StyleSheet } from 'react-native';
import { useTranslation } from 'react-i18next';
import { Cast, ListMusic } from 'lucide-react-native';
import { usePlaybackSink } from '@/features/player/PlaybackSinkContext';
import { usePlayingActions, usePlayingState } from '@/features/playback/PlayingContext';
import type { Direzione } from '@/providers/integration/flowradio/flowradioClient';
import { useIsFlowradioConfigured } from '@/state/redux/selectors/flowradioSelectors';
import SpinningLoaderCircle from '@/components/SpinningLoaderCircle';
import Touchable from '@/components/Touchable';
import { controlSize, hitSlopFor, iconSize, onDark, spacing, stateLayer } from '@/constants/design';
import { useRadius } from '@/features/theme/useRadius';
import { useIconSize } from '@/features/theme/useIconSize';
import { ASPETTO } from './origineAspetto';
import Pulsazione from './Pulsazione';

type BottomControlsProps = {
  mode: 'player' | 'queue';
  setMode: (mode: 'player' | 'queue') => void;
  onOpenOutputSheet: () => void;
};

/** The size these two are drawn at. Below the 68pt play button and above
 *  nothing, they are the player's quietest controls — but a 24pt glyph with
 *  6pt of padding gave the active one a background barely larger than the
 *  icon, which read as a highlight that had slipped rather than as a control
 *  that was on. `hitSlopFor` takes the finger the rest of the way. */
const BUTTON_SIZE = controlSize.playerSecondary;

/** I tasti che trasformano il resto della coda in un percorso: tra cast e coda, solo con FlowRadio configurato. */
const TASTI_PERCORSO: { direzione: Direzione; etichetta: string }[] = [
  { direzione: 'tranquillo', etichetta: 'a11y.player.calmer' },
  { direzione: 'energico', etichetta: 'a11y.player.moreEnergetic' },
];

/** Per quanto il tasto resta acceso dopo che il percorso è entrato in coda. */
const CONFERMA_MS = 1500;

/**
 * The player's two secondary destinations: where the sound goes, and what is
 * coming next.
 *
 * The sleep timer used to appear here as a third button, but only while a
 * timer was running — so this row changed shape underneath the finger, and a
 * control the user could not reach until after they had already found the
 * feature elsewhere is not a control. Setting it belongs to the track's
 * options (the `⋯` this screen already has); a running timer says so in the
 * player's header, next to that `⋯`, where it is visible without taking a
 * place in the transport.
 */
const BottomControls: React.FC<BottomControlsProps> = ({ mode, setMode, onOpenOutputSheet }) => {
  const { t } = useTranslation();
  const { sink } = usePlaybackSink();
  const rad = useRadius();
  const iconeScalate = useIconSize();
  // Lit for any output that isn't this phone — the button opens the picker
  // for all of them, so it answers "is the sound somewhere else?".
  const isCasting = sink.kind !== 'local';
  const flowradioConfigured = useIsFlowradioConfigured();
  const { playPercorso } = usePlayingActions();
  const { findingSimilar } = usePlayingState();
  const [inAttesa, setInAttesa] = useState<Direzione | null>(null);
  const [applicato, setApplicato] = useState<Direzione | null>(null);
  // Un ref oltre allo stato: due tocchi possono arrivare prima che i tasti si disabilitino.
  const occupato = useRef(false);
  // Anche mentre la voce FlowRadio cerca i simili: la sua risposta cancellerebbe il percorso.
  const fermi = inAttesa !== null || findingSimilar;
  const showingQueue = mode === 'queue';

  useEffect(() => {
    if (!applicato) return;
    const timer = setTimeout(() => setApplicato(null), CONFERMA_MS);
    return () => clearTimeout(timer);
  }, [applicato]);

  // One way of saying "on" for both. The queue toggle used to get a filled
  // background and the cast button only a colour change, so a pair of controls
  // drawn side by side answered the same question two different ways.
  const buttonStyle = (active: boolean) => [
    styles.button,
    { borderRadius: rad.pillFor(BUTTON_SIZE) },
    active && styles.buttonActive,
  ];

  const premiPercorso = async (direzione: Direzione) => {
    if (occupato.current) return;
    occupato.current = true;
    setInAttesa(direzione);
    setApplicato(null);
    try {
      if (await playPercorso(direzione)) setApplicato(direzione);
    } finally {
      occupato.current = false;
      setInAttesa(null);
    }
  };

  return (
    <View style={styles.container}>
      <Touchable
        testID="playing-output-toggle"
        accessibilityRole="button"
        accessibilityLabel={t('a11y.player.outputDevice')}
        accessibilityState={{ selected: isCasting }}
        onPress={onOpenOutputSheet}
        style={buttonStyle(isCasting)}
        hitSlop={hitSlopFor(BUTTON_SIZE)}
      >
        <Cast size={iconSize.header} color={isCasting ? onDark.text : onDark.subtext} />
      </Touchable>

      {flowradioConfigured && TASTI_PERCORSO.map(({ direzione, etichetta }) => {
        const { Icona, colore } = ASPETTO[direzione];
        const acceso = applicato === direzione;
        return (
        <Touchable
          key={direzione}
          testID={`playing-percorso-${direzione}`}
          accessibilityRole="button"
          accessibilityLabel={t(etichetta)}
          accessibilityState={{ busy: inAttesa === direzione, disabled: fermi, selected: acceso }}
          disabled={fermi}
          onPress={() => { void premiPercorso(direzione); }}
          style={buttonStyle(acceso)}
          hitSlop={hitSlopFor(BUTTON_SIZE)}
        >
          {inAttesa === direzione
            ? <SpinningLoaderCircle size={iconeScalate.row} color={onDark.subtext} />
            : (
              <Pulsazione attiva={acceso}>
                <Icona size={iconSize.header} color={acceso ? colore : onDark.subtext} />
              </Pulsazione>
            )}
        </Touchable>
        );
      })}

      <Touchable
        testID="playing-queue-toggle"
        accessibilityRole="button"
        accessibilityLabel={t('a11y.player.queue')}
        accessibilityState={{ selected: showingQueue }}
        onPress={() => setMode(showingQueue ? 'player' : 'queue')}
        style={buttonStyle(showingQueue)}
        hitSlop={hitSlopFor(BUTTON_SIZE)}
      >
        <ListMusic size={iconSize.header} color={showingQueue ? onDark.text : onDark.subtext} />
      </Touchable>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    alignItems: 'center',
    // Pinned to opposite edges, these two read as a pair of glyphs that got
    // left behind rather than as a row of controls — the gap between them is
    // most of the screen and holds nothing. Centred as a cluster they read as
    // what they are: the player's two secondary destinations, one step below
    // the transport row above them.
    justifyContent: 'center',
    gap: spacing.generous,
    flex: 1,
  },
  button: {
    width: BUTTON_SIZE,
    height: BUTTON_SIZE,
    alignItems: 'center',
    justifyContent: 'center',
  },
  buttonActive: {
    backgroundColor: stateLayer.rippleDark,
  },
});

export default BottomControls;
