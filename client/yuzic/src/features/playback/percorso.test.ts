import type { PlayerBackend } from '@/features/player/backend';
import type { MediaItem } from '@/features/player/mediaItem';
import type { PlayableResource } from '@/features/playback/playableResource';
import type { Song } from '@/domain/entities/Song';
import { makeLocalId } from '@/domain/identity/LocalId';
import { serverProvenance } from '@/domain/identity/Provenance';
import { FlowRadioError, TEMPO_MAX_MS, type Direzione } from '@/providers/integration/flowradio/flowradioClient';
import type { QueueSegment } from './playingQueue';
import { createPercorso } from './percorso';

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

/** Una coda di quattro brani di un album, ferma sul secondo; il player finto applica le stesse modifiche. */
function harness(over: Partial<{
  coda: string[];
  chiedi: () => Promise<Song[]>;
  /** Quello che succede alla coda mentre si aspetta la risposta. */
  duranteAttesa: (h: { avanza: () => void; nuovaCoda: (ids: string[]) => void }) => void;
  nonRiproducibili: string[];
}> = {}) {
  let queue = (over.coda ?? ['a', 'b', 'c', 'd']).map(resource);
  let index = Math.min(1, queue.length - 1);
  let segments: QueueSegment[] = [{ startIndex: 0, length: queue.length, source: ALBUM }];
  let shuffleMode = 'smart';
  let originalQueue: PlayableResource[] | null = [...queue];
  let player = queue.map(r => r.song.nativeId);
  const richieste: { brano: string; direzione: Direzione; escludi: string[] }[] = [];
  const esiti: string[] = [];

  const playPercorso = createPercorso({
    chiediPercorso: async (brano, direzione, escludi, onMisure) => {
      onMisure(song('x').localId, { somiglianza: 0.8, differenzaEnergia: -0.1 });
      richieste.push({ brano, direzione, escludi });
      over.duranteAttesa?.({
        avanza: () => { index += 1; },
        nuovaCoda: ids => { queue = ids.map(resource); player = [...ids]; index = 0; },
      });
      return over.chiedi ? over.chiedi() : ['x', 'y', 'z'].map(song);
    },
    resolvePlayableSong: s => (over.nonRiproducibili?.includes(s.nativeId) ? null : resource(s.nativeId)),
    currentIndex: () => index,
    queue: () => queue,
    setQueue: next => { queue = next; },
    segments: () => segments,
    setSegments: next => { segments = next; },
    setShuffleMode: mode => { shuffleMode = mode; },
    setOriginalQueue: next => { originalQueue = next; },
    backend: () => ({
      removeMediaItem: (i: number) => { player.splice(i, 1); },
      addMediaItems: (items: MediaItem[]) => { player.push(...items.map(item => item.mediaId as string)); },
    }) as unknown as PlayerBackend,
    toMediaItems: resources => resources.map(r => ({ mediaId: r.song.nativeId }) as unknown as MediaItem),
    bumpQueue: () => {},
    onPercorso: () => { esiti.push('vibrazione'); },
    t: chiave => chiave,
    notify: {
      info: messaggio => { esiti.push(messaggio); },
      error: messaggio => { esiti.push(messaggio); },
    },
    logWarning: () => {},
  });

  return {
    playPercorso,
    queue: () => queue.map(r => r.song.nativeId),
    risorse: () => queue,
    player: () => player,
    segments: () => segments,
    shuffle: () => ({ shuffleMode, originalQueue }),
    richieste,
    esiti,
  };
}

describe('percorso più tranquillo / più energico', () => {
  it('sostituisce solo la parte non ascoltata, nell\'ordine ricevuto, anche nel player', async () => {
    const h = harness();

    await h.playPercorso('tranquillo');

    expect(h.queue()).toEqual(['a', 'b', 'x', 'y', 'z']);
    expect(h.player()).toEqual(['a', 'b', 'x', 'y', 'z']);
    expect(h.esiti).toEqual(['vibrazione']);
  });

  it('etichetta i brani nuovi come percorso e lascia l\'album a quelli già ascoltati', async () => {
    const h = harness();

    await h.playPercorso('energico');

    expect(h.segments()).toEqual([
      { startIndex: 0, length: 2, source: ALBUM },
      { startIndex: 2, length: 3, source: { kind: 'percorso', contextId: expect.any(String) } },
    ]);
  });

  it('segna ogni brano nuovo con direzione, partenza e misure se il servizio le manda', async () => {
    const h = harness();

    await expect(h.playPercorso('energico')).resolves.toBe(true);

    const [, b, x, y] = h.risorse().map(r => r.flowradio);
    const attesa = { tipo: 'energico', seme: 'Brano b', lotto: expect.any(Number) };
    expect(b).toBeUndefined();
    expect(x).toEqual({ ...attesa, somiglianza: 0.8, differenzaEnergia: -0.1 });
    expect(y).toEqual(attesa);
  });

  it('chiede il percorso dal brano corrente, nella direzione del tasto, senza i brani in coda', async () => {
    const h = harness();

    await h.playPercorso('energico');

    expect(h.richieste).toEqual([{ brano: 'b', direzione: 'energico', escludi: ['a', 'b', 'c', 'd'] }]);
  });

  it('spegne l\'ordine casuale della coda che sostituisce, ma non in caso di errore', async () => {
    const riuscito = harness();
    await riuscito.playPercorso('tranquillo');
    expect(riuscito.shuffle()).toEqual({ shuffleMode: 'off', originalQueue: null });

    const fallito = harness({ chiedi: async () => { throw new FlowRadioError('rete'); } });
    await fallito.playPercorso('tranquillo');
    expect(fallito.shuffle()).toEqual({ shuffleMode: 'smart', originalQueue: expect.any(Array) });
  });

  it.each([
    ['fascia vuota verso il tranquillo', 'tranquillo', new FlowRadioError('fascia_vuota'), 'playing.flowradio.alreadyCalmest'],
    ['fascia vuota verso l\'energico', 'energico', new FlowRadioError('fascia_vuota'), 'playing.flowradio.alreadyMostEnergetic'],
    ['analisi in corso', 'tranquillo', new FlowRadioError('analisi_in_corso'), 'playing.flowradio.unavailable'],
    ['rete', 'energico', new FlowRadioError('rete'), 'playing.flowradio.unavailable'],
    ['errore imprevisto', 'energico', new Error('boh'), 'playing.flowradio.unavailable'],
  ] as const)('%s: un solo avviso e coda invariata', async (_nome, direzione, errore, avviso) => {
    const h = harness({ chiedi: async () => { throw errore; } });

    await expect(h.playPercorso(direzione)).resolves.toBe(false);

    expect(h.queue()).toEqual(['a', 'b', 'c', 'd']);
    expect(h.player()).toEqual(['a', 'b', 'c', 'd']);
    expect(h.segments()).toEqual([{ startIndex: 0, length: 4, source: ALBUM }]);
    expect(h.esiti).toEqual([avviso]);
  });

  it('se nessun brano ricevuto si può riprodurre la coda resta com\'era', async () => {
    const h = harness({ nonRiproducibili: ['x', 'y', 'z'] });

    await h.playPercorso('tranquillo');

    expect(h.queue()).toEqual(['a', 'b', 'c', 'd']);
    expect(h.esiti).toEqual(['playing.flowradio.unavailable']);
  });

  it('dopo 10 secondi rinuncia, e una risposta tardiva non tocca la coda', async () => {
    jest.useFakeTimers();
    try {
      let rispondi: (songs: Song[]) => void = () => {};
      const h = harness({ chiedi: () => new Promise(resolve => { rispondi = resolve; }) });

      const attesa = h.playPercorso('tranquillo');
      await jest.advanceTimersByTimeAsync(TEMPO_MAX_MS);
      await attesa;
      rispondi([song('x')]);
      await jest.advanceTimersByTimeAsync(0);

      expect(h.queue()).toEqual(['a', 'b', 'c', 'd']);
      expect(h.esiti).toEqual(['playing.flowradio.unavailable']);
    } finally {
      jest.useRealTimers();
    }
  });

  it('se nel frattempo il brano è avanzato, sostituisce quello che viene dopo il nuovo brano corrente', async () => {
    const h = harness({ duranteAttesa: ({ avanza }) => avanza() });

    await h.playPercorso('tranquillo');

    expect(h.queue()).toEqual(['a', 'b', 'c', 'x', 'y', 'z']);
    expect(h.player()).toEqual(['a', 'b', 'c', 'x', 'y', 'z']);
  });

  it.each([
    ['', ['m', 'n']],
    [', anche se contiene lo stesso brano', ['a', 'b', 'n']],
  ])('se nel frattempo è partita un\'altra coda%s, il percorso si scarta senza avvisi', async (_nome, nuova) => {
    const h = harness({ duranteAttesa: ({ nuovaCoda }) => nuovaCoda(nuova) });

    await h.playPercorso('tranquillo');

    expect(h.queue()).toEqual(nuova);
    expect(h.player()).toEqual(nuova);
    expect(h.esiti).toEqual([]);
  });
});
