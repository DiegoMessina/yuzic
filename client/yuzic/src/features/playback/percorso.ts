import type { PlayerBackend } from '@/features/player/backend';
import type { MediaItem } from '@/features/player/mediaItem';
import type { Song } from '@/domain/entities/Song';
import type { ShuffleMode } from '@/domain/playback/PlaybackModes';
import {
  FlowRadioError,
  TEMPO_MAX_MS,
  type Direzione,
} from '@/providers/integration/flowradio/flowradioClient';
import { playableOnly, type PlayableResource } from './playableResource';
import { tagSegment, truncateSegments, type QueueSegment } from './playingQueue';

interface PercorsoDeps {
  /** I brani del percorso, nell'ordine del servizio; un errore se FlowRadio non ne ha. */
  chiediPercorso: (brano: string, direzione: Direzione, escludi: string[]) => Promise<Song[]>;
  resolvePlayableSong: (song: Song) => PlayableResource | null;
  currentIndex: () => number;
  queue: () => PlayableResource[];
  setQueue: (resources: PlayableResource[]) => void;
  segments: () => QueueSegment[];
  setSegments: (segments: QueueSegment[]) => void;
  setShuffleMode: (mode: ShuffleMode) => void;
  setOriginalQueue: (resources: PlayableResource[] | null) => void;
  backend: () => PlayerBackend;
  toMediaItems: (resources: PlayableResource[]) => MediaItem[];
  bumpQueue: () => void;
  /** Il percorso è in coda. */
  onPercorso: () => void;
  t: (chiave: string) => string;
  notify: { info: (messaggio: string) => void; error: (messaggio: string) => void };
  logWarning: (message: string, error: unknown) => void;
}

/** L'avviso quando non esiste un brano abbastanza più tranquillo o più energico. */
const GIA_AL_LIMITE: Record<Direzione, string> = {
  tranquillo: 'playing.flowradio.alreadyCalmest',
  energico: 'playing.flowradio.alreadyMostEnergetic',
};

/** La promessa, o un errore se non si conclude entro il tempo massimo. */
async function entroTempoMax<T>(promessa: Promise<T>): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      promessa,
      new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new FlowRadioError('tempo_scaduto')), TEMPO_MAX_MS);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

/**
 * I tasti «più tranquillo» e «più energico» del player.
 *
 * La parte non ancora ascoltata della coda diventa un percorso che parte dal brano corrente, che
 * continua a suonare senza interruzioni. In caso di errore la coda non si tocca.
 */
export function createPercorso(deps: PercorsoDeps): (direzione: Direzione) => Promise<void> {
  return async function playPercorso(direzione: Direzione) {
    const seme = deps.queue()[deps.currentIndex()];
    if (!seme) return;

    let brani: PlayableResource[];
    try {
      const escludi = deps.queue().map(resource => resource.song.nativeId);
      // Il tempo massimo vale per tutto: la risposta del servizio e la lettura dei brani dal server.
      const songs = await entroTempoMax(deps.chiediPercorso(seme.song.nativeId, direzione, escludi));
      brani = playableOnly(
        songs
          .map(deps.resolvePlayableSong)
          .filter((resource): resource is PlayableResource => Boolean(resource))
      );
      if (!brani.length) throw new FlowRadioError('nessun_simile');
    } catch (error) {
      if (error instanceof FlowRadioError && error.codice === 'fascia_vuota') {
        deps.notify.info(deps.t(GIA_AL_LIMITE[direzione]));
        return;
      }
      deps.logWarning('Percorso failed', error);
      deps.notify.error(deps.t('playing.flowradio.unavailable'));
      return;
    }

    const coda = deps.queue();
    // L'ascoltatore ha fatto partire altro: il percorso appartiene a una coda che non c'è più.
    // Si cerca proprio quella voce, non lo stesso brano, che può stare anche nella coda nuova.
    if (!coda.includes(seme)) return;

    // Riletto ora: durante l'attesa il brano può essere avanzato.
    const inizio = deps.currentIndex() + 1;
    deps.setQueue([...coda.slice(0, inizio), ...brani]);
    deps.setSegments(tagSegment(truncateSegments(deps.segments(), inizio), inizio, brani.length, {
      kind: 'percorso',
      contextId: `percorso-${seme.song.localId}`,
    }));
    // Il percorso ha un suo ordine: l'ordine casuale e la coda da ripristinare erano di quella vecchia.
    deps.setShuffleMode('off');
    deps.setOriginalQueue(null);
    // Tolti uno a uno invece di ricaricare la coda, che interromperebbe il brano corrente.
    // Costa una chiamata al player per brano; con code di migliaia di brani servirebbe
    // una rimozione a intervalli nel motore.
    const backend = deps.backend();
    for (let i = coda.length - 1; i >= inizio; i--) backend.removeMediaItem(i);
    backend.addMediaItems(deps.toMediaItems(brani));
    deps.bumpQueue();
    deps.onPercorso();
  };
}
