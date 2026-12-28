import React from 'react';
import { act, render } from '@testing-library/react-native';
import type { OrigineFlowRadio } from '@/features/playback/origineFlowRadio';

/* eslint-disable no-var -- hoisted for the jest.mock factories below */
var mockOrigini: (OrigineFlowRadio | null)[] = [];
var mockMostra = true;
/* eslint-enable no-var */

const mockSongs = ['a', 'b', 'c'].map(id => ({
  localId: id, nativeId: id, title: `Brano ${id}`, artist: { name: 'Artista' }, album: {}, cover: { kind: 'none' },
}));

jest.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key: string, args?: Record<string, unknown>) => (args ? `${key} ${Object.values(args).join()}` : key) }),
}));
jest.mock('react-redux', () => ({ useSelector: () => mockMostra }));
jest.mock('@/state/redux/selectors/flowradioSelectors', () => ({ selectMostraSomiglianza: jest.fn(), selectMostraEnergia: jest.fn() }));
jest.mock('react-native-safe-area-context', () => ({ useSafeAreaInsets: () => ({ top: 0, bottom: 0 }) }));
jest.mock('react-native-reorderable-list', () => {
  const { FlatList } = jest.requireActual('react-native');
  return { __esModule: true, default: FlatList, reorderItems: jest.fn(), useReorderableDrag: () => jest.fn() };
});
const mockActions = {
  getQueue: () => mockSongs, getOriginiFlowRadio: () => mockOrigini,
  skipTo: jest.fn(), moveTrack: jest.fn(), pauseSong: jest.fn(), resumeSong: jest.fn(), skipToNext: jest.fn(),
};
jest.mock('@/features/playback/PlayingContext', () => ({
  usePlayingState: () => ({ currentSong: mockSongs[0], currentIndex: 0, isPlaying: true, findingSimilar: false }),
  usePlayingActions: () => mockActions,
  usePlayingQueueVersion: () => 1,
}));
jest.mock('@/features/album/useAlbumsById', () => ({ useAlbumsById: () => new Map() }));
jest.mock('@/features/theme/useTheme', () => ({ useTheme: () => ({ colors: {}, isDarkMode: true }) }));
jest.mock('@/features/theme/useRadius', () => ({ useRadius: () => ({ md: 8 }) }));
jest.mock('@/features/theme/useListDensity', () => ({ useListDensity: () => ({ trackRowPadding: 8 }) }));
jest.mock('@/features/theme/useIconSize', () => ({ useIconSize: () => ({ badge: 14 }) }));
jest.mock('@/features/theme/useReducedMotion', () => ({ useReducedMotion: () => true }));
jest.mock('@/components/FavoriteMark', () => () => null);
jest.mock('@/components/MediaImage', () => ({ MediaImage: () => null }));
jest.mock('@/components/SkeletonListRow', () => () => null);
jest.mock('@/components/Text', () => ({ Text: jest.requireActual('react-native').Text }));
// Si guarda quali righe ricevono l'animazione, non i suoi fotogrammi.
jest.mock('./RigaNuova', () => {
  const { View } = jest.requireActual('react-native');
  const RigaNuova = ({ ritardo, children }: { ritardo: number | null; children: React.ReactNode }) => (
    <View testID="riga" accessibilityHint={String(ritardo)}>{children}</View>
  );
  return RigaNuova;
});

import Queue from './Queue';

const calmo = (somiglianza: number, lotto = 1): OrigineFlowRadio => ({ tipo: 'tranquillo', seme: 'Brano a', somiglianza, lotto });
const coda = (visible: boolean) => <Queue onBack={jest.fn()} width={300} visible={visible} />;

describe('la coda e FlowRadio', () => {
  beforeEach(() => {
    jest.useFakeTimers();
    mockOrigini = [null, calmo(0.93), calmo(0.9)];
    mockMostra = true;
  });
  afterEach(() => { jest.useRealTimers(); });

  it('dice da quale brano FlowRadio l\'ha creata e quanto somiglia ogni brano', async () => {
    const view = await render(coda(true));

    expect(view.getByText('playing.flowradio.queueCalmer Brano a')).toBeTruthy();
    expect(view.getByText('93%')).toBeTruthy();
    expect(view.getByText('90%')).toBeTruthy();
    expect(view.queryByText('playing.queue.playingFromQueue')).toBeNull();
  });

  it('dice di quanto cambia l\'energia, brano per brano e in media', async () => {
    mockOrigini = [null, { ...calmo(0.93), differenzaEnergia: -0.12 }, { ...calmo(0.9), differenzaEnergia: -0.28 }];

    const view = await render(coda(true));

    expect(view.getByText('−12')).toBeTruthy();
    expect(view.getByText('−28')).toBeTruthy();
    expect(view.getByText('playing.flowradio.averageCalmer 20')).toBeTruthy();
  });

  it('con l\'impostazione spenta le percentuali spariscono, l\'origine resta', async () => {
    mockMostra = false;

    const view = await render(coda(true));

    expect(view.queryByText('93%')).toBeNull();
    expect(view.getByTestId('queue-flowradio-origin')).toBeTruthy();
  });

  it('una coda normale resta com\'era', async () => {
    mockOrigini = [null, null, null];

    const view = await render(coda(true));

    expect(view.queryByTestId('queue-flowradio-origin')).toBeNull();
    expect(view.getByText('playing.queue.playingFromQueue')).toBeTruthy();
  });

  it('anima i brani nuovi quando la coda si apre, una volta sola', async () => {
    const view = await render(coda(false));
    const ritardi = () => view.getAllByTestId('riga').map(riga => riga.props.accessibilityHint);
    expect(ritardi()).toEqual(['null', 'null', 'null']);

    await view.rerender(coda(true));
    expect(ritardi()).toEqual(['null', '0', '60']);

    await act(async () => { jest.advanceTimersByTime(2000); });
    expect(ritardi()).toEqual(['null', 'null', 'null']);

    await view.rerender(coda(false));
    await view.rerender(coda(true));
    expect(ritardi()).toEqual(['null', 'null', 'null']);
  });
});
