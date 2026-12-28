import type { PlayerBackend } from '@/features/player/backend';
import type { MediaItem } from '@/features/player/mediaItem';
import type { PlayableResource } from '@/features/playback/playableResource';
import type { Song } from '@/domain/entities/Song';
import { makeLocalId, parseLocalId } from '@/domain/identity/LocalId';
import { serverProvenance } from '@/domain/identity/Provenance';
import type { ShuffleMode } from '@/domain/playback/PlaybackModes';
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

const nativeIdOf = (localId: string) => parseLocalId(localId)?.nativeId ?? '';

const resource = (nativeId: string): PlayableResource => ({
  song: song(nativeId),
  streamUrl: `https://server.test/stream/${nativeId}`,
});

type Risposta = Awaited<ReturnType<PlaySimilarDeps['relatedTo']>>;

/** Una coda finta: `playSong` la sostituisce col solo seme, come quella vera; il player ne tiene una copia. */
function harness(over: Partial<{
  related: (song: Song) => Promise<Risposta>;
  adapterSimilar: PlayableResource[];
  /** Quello che fa l'ascoltatore mentre si aspettano i simili. */
  duranteAttesa: (h: { playSong: (song: Song) => Promise<void>; finisceIlBrano: () => void }) => Promise<void>;
  playSongFails: boolean;
  coda: string[];
  indice: number;
  isPlaying: boolean;
  progress: { position: number; duration: number };
  jukebox: boolean;
  /** Quello che ha il player, se diverso dalla coda della sessione. */
  player: { coda: string[]; attivo: number };
}> = {}) {
  let queue: PlayableResource[] = (over.coda ?? ['vecchio1', 'vecchio2']).map(resource);
  let indice = over.indice ?? 0;
  let player = over.player?.coda ?? queue.map(r => r.song.nativeId);
  let attivo = over.player?.attivo ?? indice;
  let isPlaying = over.isPlaying ?? true;
  let progress = over.progress ?? { position: 60, duration: 200 };
  const saltiEPlay: string[] = [];
  let shuffle: ShuffleMode = 'shuffle';
  let originale: PlayableResource[] | null = queue;
  const braniPartiti: string[] = [];
  let numeroRiprese = 0;
  let segments: QueueSegment[] = [];
  const added: MediaItem[] = [];
  const attesa: (string | null)[] = [];
  const toast: string[] = [];
  const relatedCalls: { song: string; count: number }[] = [];
  const esclusi: string[][] = [];
  let attesaAlPlay: (string | null)[] = [];

  const playSong = async (s: Song) => {
    if (attesaAlPlay.length === 0) attesaAlPlay = [...attesa];
    if (over.playSongFails) throw new Error('no media');
    braniPartiti.push(s.nativeId);
    queue = [resource(s.nativeId)];
    player = [s.nativeId];
    attivo = 0;
    indice = 0;
    segments = [{ startIndex: 0, length: 1, source: { kind: 'user', contextId: s.localId, contextType: 'adhoc' } }];
  };

  const deps: PlaySimilarDeps = {
    playSong,
    relatedTo: async (s, count, escludi) => {
      esclusi.push(escludi.map(nativeIdOf));
      relatedCalls.push({ song: s.nativeId, count });
      await over.duranteAttesa?.({
        playSong,
        finisceIlBrano: () => { isPlaying = false; progress = { position: 199.5, duration: 200 }; },
      });
      return over.related ? over.related(s) : null;
    },
    adapterSimilar: async () => over.adapterSimilar ?? [],
    queue: () => queue,
    setQueue: next => { queue = next; },
    setSegments: next => { segments = next; },
    currentIndex: () => indice,
    setCurrentIndex: next => { indice = next; },
    setShuffleMode: next => { shuffle = next; },
    setOriginalQueue: next => { originale = next; },
    isPlaying: () => isPlaying,
    resume: async () => { numeroRiprese += 1; },
    remoteOwnsPlayback: () => over.jukebox ?? false,
    backend: () => ({
      addMediaItems: (items: MediaItem[]) => {
        added.push(...items);
        player.push(...items.map(item => nativeIdOf(item.mediaId as string)));
      },
      removeMediaItem: (index: number) => {
        player.splice(index, 1);
        if (index < attivo) attivo -= 1;
      },
      getQueue: () => player.map(id => ({ mediaId: song(id).localId })),
      getActiveMediaItemIndex: () => attivo,
      getActiveMediaItem: () => ({ mediaId: song(player[attivo]).localId }),
      getProgress: () => ({ buffered: 0, ...progress }),
      skipToIndex: (index: number) => { saltiEPlay.push(`salta ${index}`); },
      play: () => { saltiEPlay.push('play'); },
    }) as unknown as PlayerBackend,
    toMediaItems: resources => resources.map(r => ({ mediaId: r.song.localId }) as unknown as MediaItem),
    bumpQueue: () => {},
    setFindingSimilarFor: id => { attesa.push(id); },
    onSimilarPlaying: daFlowRadio => { toast.push(daFlowRadio ? 'radio' : 'playingSimilar'); },
    onNessunSimile: () => { toast.push('nessun simile'); },
    logWarning: () => {},
  };

  return {
    playSimilar: createPlaySimilar(deps),
    queue: () => queue.map(r => r.song.nativeId),
    risorse: () => queue,
    esclusi,
    segments: () => segments,
    added: () => added.map(item => nativeIdOf(item.mediaId as string)),
    attesa,
    toast,
    relatedCalls,
    braniPartiti,
    player: () => player,
    saltiEPlay,
    indice: () => indice,
    shuffle: () => shuffle,
    originale: () => originale,
    numeroRiprese: () => numeroRiprese,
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

describe('voce FlowRadio sul brano già in ascolto', () => {
  const simili = { related: async () => risposta('flowradio', ['x', 'y']) };

  it('a metà di una coda il brano continua e gli altri lasciano il posto ai simili', async () => {
    const h = harness({ ...simili, coda: ['a', 'b', 'seme', 'c', 'd'], indice: 2 });

    await h.playSimilar(song('seme'));

    expect(h.braniPartiti).toEqual([]);
    expect(h.queue()).toEqual(['seme', 'x', 'y']);
    expect(h.player()).toEqual(['seme', 'x', 'y']);
    expect(h.indice()).toBe(0);
    expect(h.segments()).toEqual([{ startIndex: 0, length: 3, source: { kind: 'flowradio', contextId: expect.any(String) } }]);
    expect(h.attesa).toEqual([song('seme').localId, null]);
    expect(h.toast).toEqual(['radio']);
  });

  it('gli altri brani escono dalla coda subito, prima che arrivino i simili', async () => {
    let durante: string[] = [];
    const h = harness({
      ...simili, coda: ['a', 'seme', 'b'], indice: 1, duranteAttesa: async () => { durante = [...h.player()]; },
    });

    await h.playSimilar(song('seme'));

    expect(durante).toEqual(['seme']);
  });

  it('se sta suonando non tocca la riproduzione, se è in pausa la riprende da dov\'era', async () => {
    const inAscolto = harness({ ...simili, coda: ['seme'], isPlaying: true });
    const inPausa = harness({ ...simili, coda: ['seme'], isPlaying: false });

    await inAscolto.playSimilar(song('seme'));
    await inPausa.playSimilar(song('seme'));

    expect([inAscolto.numeroRiprese(), inPausa.numeroRiprese()]).toEqual([0, 1]);
    expect(inPausa.braniPartiti).toEqual([]);
  });

  it('spegne lo shuffle e la coda da ripristinare', async () => {
    const h = harness({ ...simili, coda: ['seme', 'a'] });

    await h.playSimilar(song('seme'));

    expect(h.shuffle()).toBe('off');
    expect(h.originale()).toBeNull();
  });

  it('se nessun fornitore risponde il brano resta da solo, con l\'etichetta di un brano singolo', async () => {
    const h = harness({ related: async () => { throw new Error('rete'); }, coda: ['a', 'seme', 'b'], indice: 1 });

    await h.playSimilar(song('seme'));

    expect(h.player()).toEqual(['seme']);
    expect(h.segments()).toEqual([{
      startIndex: 0, length: 1, source: { kind: 'user', contextId: song('seme').localId, contextType: 'adhoc' },
    }]);
  });

  it('se il brano è già finito riparte dall\'inizio', async () => {
    const h = harness({ ...simili, coda: ['seme'], isPlaying: false, progress: { position: 199, duration: 200 } });

    await h.playSimilar(song('seme'));

    expect(h.braniPartiti).toEqual(['seme']);
  });

  it('se il brano finisce mentre si aspettano i simili, parte il primo dei simili', async () => {
    const h = harness({ ...simili, coda: ['seme'], duranteAttesa: async ({ finisceIlBrano }) => finisceIlBrano() });

    await h.playSimilar(song('seme'));

    expect(h.saltiEPlay).toEqual(['salta 1', 'play']);
  });

  it('se il brano suona ancora quando arrivano i simili, non lo interrompe', async () => {
    const h = harness({ ...simili, coda: ['seme'] });

    await h.playSimilar(song('seme'));

    expect(h.saltiEPlay).toEqual([]);
  });

  it('se il player ha un altro brano, come dopo il jukebox, il brano scelto viene ricaricato', async () => {
    const h = harness({ ...simili, coda: ['seme'], player: { coda: ['vecchio'], attivo: 0 } });

    await h.playSimilar(song('seme'));

    expect(h.braniPartiti).toEqual(['seme']);
  });

  it('toglie i brani che ha davvero il player, anche se la coda della sessione è diversa', async () => {
    const h = harness({ ...simili, coda: ['seme'], player: { coda: ['a', 'seme', 'b'], attivo: 1 } });

    await h.playSimilar(song('seme'));

    expect(h.player()).toEqual(['seme', 'x', 'y']);
  });

  it('un brano diverso da quello corrente parte dall\'inizio, anche se è in coda', async () => {
    const h = harness({ ...simili, coda: ['a', 'seme'], indice: 0 });

    await h.playSimilar(song('seme'));

    expect(h.braniPartiti).toEqual(['seme']);
    expect(h.queue()).toEqual(['seme', 'x', 'y']);
  });

  it('col jukebox il brano corrente viene rimandato al server', async () => {
    const h = harness({ ...simili, coda: ['a', 'seme'], indice: 1, jukebox: true });

    await h.playSimilar(song('seme'));

    expect(h.braniPartiti).toEqual(['seme']);
    expect(h.numeroRiprese()).toBe(0);
  });

  it('non ripropone i brani già sentiti prima di lui', async () => {
    const h = harness({ related: async () => risposta('flowradio', ['a', 'x']), coda: ['a', 'seme', 'b'], indice: 1 });

    await h.playSimilar(song('seme'));

    expect(h.esclusi).toEqual([['a']]);
    expect(h.queue()).toEqual(['seme', 'x']);
  });

  it.each([
    ['nessuno risponde', async () => { throw new Error('rete'); }],
    ['non ci sono simili', async () => risposta('native-similarity', [])],
  ])('se %s l\'ascoltatore lo sa', async (_nome, related) => {
    const h = harness({ related, coda: ['seme', 'a'] });

    await h.playSimilar(song('seme'));

    expect(h.toast).toEqual(['nessun simile']);
  });

  it('segna i brani di FlowRadio con un lotto nuovo a ogni tocco', async () => {
    const radio = (id: string): PlayableResource =>
      ({ ...resource(id), flowradio: { tipo: 'radio', seme: 'Brano seme', somiglianza: 0.9 } });
    const h = harness({ related: async () => ({ fornitore: 'flowradio', brani: [radio('x')] }), coda: ['seme'] });

    await h.playSimilar(song('seme'));
    const primo = h.risorse()[1].flowradio;
    await h.playSimilar(song('seme'));
    const secondo = h.risorse()[1].flowradio;

    expect(primo).toEqual({ tipo: 'radio', seme: 'Brano seme', somiglianza: 0.9, lotto: expect.any(Number) });
    expect(secondo?.lotto).not.toBe(primo?.lotto);
  });
});
