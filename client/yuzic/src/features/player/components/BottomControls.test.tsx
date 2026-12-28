import React from 'react';
import { act, fireEvent, render } from '@testing-library/react-native';

import type { SleepTimer } from '../sleepTimer';

/* eslint-disable no-var -- hoisted for the jest.mock factory below, which may
   only close over names beginning "mock" */
var mockTimer: SleepTimer = { mode: 'off' };
var mockConfigurato = false;
var mockPlayPercorso = jest.fn();
var mockFindingSimilar = false;
/* eslint-enable no-var */

jest.mock('../sleepTimer', () => ({
  ...jest.requireActual('../sleepTimer'),
  useSleepTimer: () => mockTimer,
}));

jest.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

jest.mock('@/features/theme/useTheme', () => ({
  useTheme: () => ({ colors: { secondary: '#fff', subtext: '#aaa', border: '#333' }, isDarkMode: true }),
}));

jest.mock('@/features/theme/useRadius', () => ({
  useRadius: () => ({ pill: 999, pillFor: (n: number) => n / 2 }),
}));

jest.mock('@/features/player/PlaybackSinkContext', () => ({
  usePlaybackSink: () => ({ sink: { kind: 'local' } }),
}));

jest.mock('@/state/redux/selectors/flowradioSelectors', () => ({
  useIsFlowradioConfigured: () => mockConfigurato,
}));

jest.mock('@/features/playback/PlayingContext', () => ({
  usePlayingActions: () => ({ playPercorso: mockPlayPercorso }),
  usePlayingState: () => ({ findingSimilar: mockFindingSimilar }),
}));

jest.mock('@/features/theme/useReducedMotion', () => ({ useReducedMotion: () => true }));

jest.mock('@/components/SpinningLoaderCircle', () => {
  const { View } = jest.requireActual('react-native');
  const Rotellina = () => <View testID="rotellina" />;
  return Rotellina;
});

import BottomControls from './BottomControls';
import SleepTimerIndicator from './SleepTimerIndicator';

describe('the player and its sleep timer', () => {
  afterEach(() => {
    mockTimer ={ mode: 'off' };
  });

  /**
   * The timer used to appear as a third button in this row, and only once it
   * was already running — a row that changed shape underneath the finger, and
   * a control you could not reach until you had found the feature somewhere
   * else. Setting it belongs to the track's options.
   */
  it('keeps the sleep timer off the control row, even while one is running', async () => {
    mockTimer ={ mode: 'duration', minutes: 15, endsAt: Date.now() + 15 * 60 * 1000 };

    const view = await render(
      <BottomControls mode="player" setMode={jest.fn()} onOpenOutputSheet={jest.fn()} />
    );

    expect(view.queryByTestId('playing-sleep-timer')).toBeNull();
    // The row is still the two destinations it is meant to be.
    expect(view.getByTestId('playing-output-toggle')).toBeTruthy();
    expect(view.getByTestId('playing-queue-toggle')).toBeTruthy();
  });

  it('says nothing in the header when no timer is running', async () => {
    const view = await render(<SleepTimerIndicator onPress={jest.fn()} />);

    expect(view.queryByTestId('playing-sleep-timer-indicator')).toBeNull();
  });

  /** A running timer still has to be visible without opening anything. */
  it('shows a running timer in the header, and opens the sheet from it', async () => {
    mockTimer ={ mode: 'endOfTrack' };
    const onPress = jest.fn();

    const view = await render(<SleepTimerIndicator onPress={onPress} />);

    expect(view.getByTestId('playing-sleep-timer-indicator')).toBeTruthy();
    expect(view.getByText('playing.sleepTimer.endOfTrack')).toBeTruthy();
  });
});

describe('i tasti del percorso', () => {
  const mostra = () => render(
    <BottomControls mode="player" setMode={jest.fn()} onOpenOutputSheet={jest.fn()} />
  );

  beforeEach(() => {
    mockConfigurato = true;
    mockPlayPercorso = jest.fn(async () => true);
    mockFindingSimilar = false;
  });

  it('non compaiono se FlowRadio non è configurato', async () => {
    mockConfigurato = false;

    const view = await mostra();

    expect(view.queryByTestId('playing-percorso-tranquillo')).toBeNull();
    expect(view.queryByTestId('playing-percorso-energico')).toBeNull();
  });

  it('stanno tra cast e coda, prima il più tranquillo', async () => {
    const view = await mostra();

    expect(view.getAllByRole('button').map(tasto => tasto.props.testID)).toEqual([
      'playing-output-toggle',
      'playing-percorso-tranquillo',
      'playing-percorso-energico',
      'playing-queue-toggle',
    ]);
  });

  it('il tasto resta acceso per un momento se il percorso è entrato in coda, non se è fallito', async () => {
    jest.useFakeTimers();
    try {
      const view = await mostra();
      const acceso = () => view.getByTestId('playing-percorso-energico').props.accessibilityState.selected;

      await fireEvent.press(view.getByTestId('playing-percorso-energico'));
      expect(acceso()).toBe(true);
      await act(async () => { jest.advanceTimersByTime(1500); });
      expect(acceso()).toBe(false);

      mockPlayPercorso.mockResolvedValue(false);
      await fireEvent.press(view.getByTestId('playing-percorso-energico'));
      expect(acceso()).toBe(false);
    } finally {
      jest.useRealTimers();
    }
  });

  it('sono fermi mentre la voce FlowRadio cerca i simili', async () => {
    mockFindingSimilar = true;

    const view = await mostra();
    await fireEvent.press(view.getByTestId('playing-percorso-tranquillo'));

    expect(mockPlayPercorso).not.toHaveBeenCalled();
  });

  it.each(['tranquillo', 'energico'] as const)(
    'al tocco di «più %s» la rotellina sta su quel tasto ed entrambi si fermano fino alla risposta',
    async direzione => {
      let rispondi = () => {};
      mockPlayPercorso = jest.fn(() => new Promise<boolean>(resolve => { rispondi = () => resolve(true); }));
      const view = await mostra();
      const tasto = (d: string) => view.getByTestId(`playing-percorso-${d}`);
      const altro = direzione === 'tranquillo' ? 'energico' : 'tranquillo';

      await fireEvent.press(tasto(direzione));

      expect(mockPlayPercorso).toHaveBeenCalledWith(direzione);
      expect(view.getAllByTestId('rotellina')).toHaveLength(1);
      expect(tasto(direzione).props.accessibilityState).toMatchObject({ busy: true, disabled: true });
      expect(tasto(altro).props.accessibilityState).toMatchObject({ busy: false, disabled: true });
      await fireEvent.press(tasto(altro));
      expect(mockPlayPercorso).toHaveBeenCalledTimes(1);

      await act(async () => { rispondi(); });

      expect(view.queryByTestId('rotellina')).toBeNull();
      expect(tasto(altro).props.accessibilityState).toMatchObject({ disabled: false });
      await fireEvent.press(tasto(altro));
      expect(mockPlayPercorso).toHaveBeenLastCalledWith(altro);
    }
  );
});
