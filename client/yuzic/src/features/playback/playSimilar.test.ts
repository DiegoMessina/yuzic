import type { PlayerBackend } from '@/features/player/backend';
import type { MediaItem } from '@/features/player/mediaItem';
import type { PlayableResource } from '@/features/playback/playableResource';
import type { Song } from '@/domain/entities/Song';
import { makeLocalId } from '@/domain/identity/LocalId';
import { serverProvenance } from '@/domain/identity/Provenance';
import type { QueueSegment } from './playingQueue';
import { createPlaySimilar, type PlaySimilarDeps } from './playSimilar';

jest.mock('@/features/playback/shuffleArray', () => ({
  // Rovescia invece di mescolare: così si vede se un lotto è stato mescolato o no.
  __esModule: true,
  default: <T,>(items: T[]) => [...items].reverse(),
}));

const provenance = serverProvenance('srv-1');

const song = (nativeId: string): Song => ({
  localId: makeLocalId('song', provenance, nativeId),
  nativeId,
  title: `Brano ${nativeId}`,
} as unknown as Song);

const resource = (nativeId: string): PlayableResource => ({
  song: song(nativeId),
  streamUrl: `https://server.test/stream/${nativeId}`,
});

const ALBUM: QueueSegment['source'] = { kind: 'user', contextId: 'album-1', contextType: 'album' };

type Risposta = Awaited<ReturnType<PlaySimilarDeps['relatedTo']>>;

/** Una coda finta: `playSong` la sostituisce col solo seme, come quella vera. */
function harness(over: Partial<{
  related: (song: Song) => Promise<Risposta>;
  adapterSimilar: PlayableResource[];
  /** Quello che fa l'ascoltatore mentre si aspettano i simili. */
  duranteAttesa: (h: { playSong: (song: Song) => Promise<void> }) => Promise<void>;
  playSongFails: boolean;
  /** Posizione del brano che suona nella coda di partenza, e se è in pausa. */
  index: number;
  inPausa: boolean;
}> = {}) {
  let queue: PlayableResource[] = [resource('vecchio1'), resource('vecchio2')];
  let index = over.index ?? 0;
  let player = queue.map(r => r.song.nativeId);
  let segments: QueueSegment[] = [{ startIndex: 0, length: 2, source: ALBUM }];
  const partiti: string[] = [];
  const ripresi: string[] = [];
  const added: MediaItem[] = [];
  const attesa: (string | null)[] = [];
  const toast: string[] = [];
  const relatedCalls: { song: string; count: number }[] = [];
  const esclusi: string[][] = [];
  let attesaAlPlay: (string | null)[] = [];

  const playSong = async (s: Song) => {
    if (attesaAlPlay.length === 0) attesaAlPlay = [...attesa];
    if (over.playSongFails) throw new Error('no media');
    partiti.push(s.nativeId);
    queue = [resource(s.nativeId)];
    player = [s.nativeId];
    index = 0;
    segments = [{ startIndex: 0, length: 1, source: { kind: 'user', contextId: s.localId, contextType: 'adhoc' } }];
  };

  const deps: PlaySimilarDeps = {
    playSong,
    isPlaying: () => !over.inPausa,
    resume: async () => { ripresi.push('ripreso'); },
    relatedTo: async (s, count, escludi) => {
      esclusi.push(escludi);
      relatedCalls.push({ song: s.nativeId, count });
      await over.duranteAttesa?.({ playSong });
      return over.related ? over.related(s) : null;
    },
    adapterSimilar: async () => over.adapterSimilar ?? [],
    currentIndex: () => index,
    segments: () => segments,
    setShuffleMode: () => {},
    setOriginalQueue: () => {},
    queue: () => queue,
    setQueue: next => { queue = next; },
    setSegments: next => { segments = next; },
    backend: () => ({
      removeMediaItem: (i: number) => { player.splice(i, 1); },
      addMediaItems: (items: MediaItem[]) => {
        added.push(...items);
        player.push(...items.map(item => item.mediaId as string));
      },
    }) as unknown as PlayerBackend,
    toMediaItems: resources => resources.map(r => ({ mediaId: r.song.nativeId }) as unknown as MediaItem),
    bumpQueue: () => {},
    setFindingSimilarFor: id => { attesa.push(id); },
    onSimilarPlaying: daFlowRadio => { toast.push(daFlowRadio ? 'radio' : 'playingSimilar'); },
    onCodaInvariata: () => { toast.push('invariata'); },
    logWarning: () => {},
  };

  return {
    playSimilar: createPlaySimilar(deps),
    queue: () => queue.map(r => r.song.nativeId),
    risorse: () => queue,
    player: () => player,
    partiti,
    ripresi,
    esclusi,
    segments: () => segments,
    added: () => added.map(item => item.mediaId),
    attesa,
    toast,
    relatedCalls,
    get attesaAlPlay() { return attesaAlPlay; },
  };
}

const risposta = (fornitore: NonNullable<Risposta>['fornitore'], ids: string[]): Risposta =>
  ({ fornitore, brani: ids.map(resource) });

describe('voce FlowRadio (playSimilar)', () => {
  it('segnala l\'attesa prima di far partire il seme, così l\'Autoplay non accoda altro', async () => {
    const h = harness();

    await h.playSimilar(song('seme'));

    expect(h.attesaAlPlay).toEqual([song('seme').localId]);
  });

  it('se il seme non può partire l\'errore arriva al chiamante e l\'attesa finisce', async () => {
    const h = harness({ playSongFails: true });

    await expect(h.playSimilar(song('seme'))).rejects.toThrow('no media');
    expect(h.attesa).toEqual([song('seme').localId, null]);
    expect(h.relatedCalls).toEqual([]);
  });

  it('fa partire subito il seme e segnala l\'attesa finché arrivano i simili', async () => {
    let codaDurante: string[] = [];
    let attesaDurante: (string | null)[] = [];
    const h = harness({
      related: async () => risposta('flowradio', ['a']),
      duranteAttesa: async () => { codaDurante = h.queue(); attesaDurante = [...h.attesa]; },
    });

    await h.playSimilar(song('seme'));

    expect(codaDurante).toEqual(['seme']);
    expect(attesaDurante).toEqual([song('seme').localId]);
    expect(h.attesa).toEqual([song('seme').localId, null]);
    expect(h.relatedCalls).toEqual([{ song: 'seme', count: 20 }]);
  });

  it('accoda i brani di FlowRadio nell\'ordine ricevuto, con l\'etichetta flowradio', async () => {
    const h = harness({ related: async () => risposta('flowradio', ['c', 'a', 'b']) });

    await h.playSimilar(song('seme'));

    expect(h.queue()).toEqual(['seme', 'c', 'a', 'b']);
    expect(h.added()).toEqual(['c', 'a', 'b']);
    expect(h.segments()).toEqual([{ startIndex: 0, length: 4, source: { kind: 'flowradio', contextId: expect.any(String) } }]);
    expect(h.toast).toEqual(['radio']);
  });

  it('se risponde Navidrome i brani sono mescolati e la coda ha l\'etichetta normale', async () => {
    const h = harness({ related: async () => risposta('native-similarity', ['c', 'a', 'b']) });

    await h.playSimilar(song('seme'));

    expect(h.queue()).toEqual(['seme', 'b', 'a', 'c']);
    expect(h.segments()).toEqual([{ startIndex: 0, length: 4, source: { kind: 'user', contextId: 'similar', contextType: 'adhoc' } }]);
    expect(h.toast).toEqual(['playingSimilar']);
  });

  it('senza fornitori configurati ripiega sui simili dell\'adattatore, mescolati', async () => {
    const h = harness({ related: async () => null, adapterSimilar: [resource('x'), resource('y')] });

    await h.playSimilar(song('seme'));

    expect(h.queue()).toEqual(['seme', 'y', 'x']);
    expect(h.segments()[0].source.kind).toBe('user');
  });

  it('non rimette in coda il seme se un fornitore lo restituisce', async () => {
    const h = harness({ related: async () => risposta('flowradio', ['seme', 'a']) });

    await h.playSimilar(song('seme'));

    expect(h.queue()).toEqual(['seme', 'a']);
  });

  it('se nessun fornitore risponde il seme suona da solo, senza toast, e l\'attesa finisce', async () => {
    const h = harness({ related: async () => { throw new Error('rete'); } });

    await h.playSimilar(song('seme'));

    expect(h.queue()).toEqual(['seme']);
    expect(h.toast).toEqual([]);
    expect(h.attesa).toEqual([song('seme').localId, null]);
  });

  it('se nessun simile arriva il seme suona da solo, senza toast', async () => {
    const h = harness({ related: async () => risposta('native-similarity', []) });

    await h.playSimilar(song('seme'));

    expect(h.queue()).toEqual(['seme']);
    expect(h.toast).toEqual([]);
  });

  it('se nel frattempo è partito altro, i simili arrivati tardi non toccano la nuova coda', async () => {
    const h = harness({
      related: async () => risposta('flowradio', ['a']),
      duranteAttesa: ({ playSong }) => playSong(song('altro')),
    });

    await h.playSimilar(song('seme'));

    expect(h.queue()).toEqual(['altro']);
    expect(h.added()).toEqual([]);
    expect(h.toast).toEqual([]);
  });

  it('con due richieste sovrapposte l\'attesa resta su quella più recente', async () => {
    let sblocca = () => {};
    const prima = new Promise<void>(resolve => { sblocca = resolve; });
    let chiamate = 0;
    const h = harness({
      related: async () => {
        chiamate += 1;
        if (chiamate === 1) await prima;
        return risposta('flowradio', ['a']);
      },
    });

    const uno = h.playSimilar(song('uno'));
    await h.playSimilar(song('due'));
    sblocca();
    await uno;

    expect(h.queue()).toEqual(['due', 'a']);
    // La prima, finita per ultima, non spegne l'attesa di nessuno: la seconda l'aveva già chiusa.
    expect(h.attesa).toEqual([song('uno').localId, song('due').localId, null]);
  });
});

describe('voce FlowRadio sul brano che già suona', () => {
  it('non lo fa ripartire e cambia solo i brani dopo di lui, anche nel player', async () => {
    const h = harness({ related: async () => risposta('flowradio', ['c', 'a']) });

    await h.playSimilar(song('vecchio1'));

    expect(h.partiti).toEqual([]);
    expect(h.ripresi).toEqual([]);
    expect(h.queue()).toEqual(['vecchio1', 'c', 'a']);
    expect(h.player()).toEqual(['vecchio1', 'c', 'a']);
    expect(h.toast).toEqual(['radio']);
  });

  it('se è in pausa riprende da dov\'era', async () => {
    const h = harness({ inPausa: true, related: async () => risposta('flowradio', ['c']) });

    await h.playSimilar(song('vecchio1'));

    expect(h.partiti).toEqual([]);
    expect(h.ripresi).toEqual(['ripreso']);
  });

  it('tiene i brani già ascoltati col loro album, li esclude dalla richiesta e non li ripete', async () => {
    const h = harness({ index: 1, related: async () => risposta('flowradio', ['vecchio1', 'c']) });

    await h.playSimilar(song('vecchio2'));

    expect(h.esclusi).toEqual([[song('vecchio1').localId]]);
    expect(h.queue()).toEqual(['vecchio1', 'vecchio2', 'c']);
    expect(h.segments()).toEqual([
      { startIndex: 0, length: 2, source: ALBUM },
      { startIndex: 2, length: 1, source: { kind: 'flowradio', contextId: expect.any(String) } },
    ]);
  });

  it.each([
    ['nessuno risponde', async () => { throw new Error('rete'); }],
    ['non ci sono simili', async () => risposta('native-similarity', [])],
  ])('se %s la coda resta com\'era e l\'ascoltatore lo sa', async (_nome, related) => {
    const h = harness({ related });

    await h.playSimilar(song('vecchio1'));

    expect(h.queue()).toEqual(['vecchio1', 'vecchio2']);
    expect(h.toast).toEqual(['invariata']);
  });

  it('segna i brani di FlowRadio con un lotto nuovo a ogni tocco', async () => {
    const radio = (id: string): PlayableResource =>
      ({ ...resource(id), flowradio: { tipo: 'radio', seme: 'Brano vecchio1', somiglianza: 0.9 } });
    const h = harness({ related: async () => ({ fornitore: 'flowradio', brani: [radio('c')] }) });

    await h.playSimilar(song('vecchio1'));
    const primo = h.risorse()[1].flowradio;
    await h.playSimilar(song('vecchio1'));
    const secondo = h.risorse()[1].flowradio;

    expect(primo).toEqual({ tipo: 'radio', seme: 'Brano vecchio1', somiglianza: 0.9, lotto: expect.any(Number) });
    expect(secondo?.lotto).not.toBe(primo?.lotto);
  });
});
