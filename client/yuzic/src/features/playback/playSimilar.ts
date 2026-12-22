import type { PlayerBackend } from '@/features/player/backend';
import type { MediaItem } from '@/features/player/mediaItem';
import type { Song } from '@/domain/entities/Song';
import type { LocalId } from '@/domain/identity/LocalId';
import type { PlayableResource } from './playableResource';
import type { QueueSegment } from './playingQueue';
import type { QueueFillProvider } from './queueProviders';
import shuffleArray from './shuffleArray';

/** Brani simili chiesti per la voce FlowRadio. */
const BRANI_SIMILI = 20;

export interface PlaySimilarDeps {
  /** Sostituisce la coda col solo brano scelto e lo fa partire. */
  playSong: (song: Song) => Promise<void>;
  /**
   * I fornitori dell'Autoplay in fila, esclusa la libreria, con chi ha risposto; null se nessuno è
   * configurato.
   */
  relatedTo: (song: Song, count: number) => Promise<{ brani: PlayableResource[]; fornitore: QueueFillProvider['id'] } | null>;
  /** I simili dell'adattatore, quando nessun fornitore è configurato. */
  adapterSimilar: (song: Song) => Promise<PlayableResource[]>;
  queue: () => PlayableResource[];
  setQueue: (resources: PlayableResource[]) => void;
  setSegments: (segments: QueueSegment[]) => void;
  backend: () => PlayerBackend;
  toMediaItems: (resources: PlayableResource[]) => MediaItem[];
  bumpQueue: () => void;
  /** Il brano di cui si stanno cercando i simili (dock e coda mostrano l'attesa), o null. */
  setFindingSimilarFor: (localId: LocalId | null) => void;
  /** I simili sono in coda: il toast «Playing similar music». */
  onSimilarPlaying: () => void;
  logWarning: (message: string, error: unknown) => void;
}

/**
 * La voce «FlowRadio» del menu del brano (e il tocco su un brano della Home).
 *
 * Il brano scelto parte subito, da solo; i simili arrivano dopo (FlowRadio può metterci fino a
 * 10 s) e si accodano senza interrompere quello che suona. Se ha risposto FlowRadio restano
 * nell'ordine ricevuto e la coda prende l'etichetta `flowradio`, così l'Autoplay la allunga con
 * FlowRadio; se hanno risposto i simili di Navidrome sono mescolati e la coda resta normale.
 */
export function createPlaySimilar(deps: PlaySimilarDeps): (song: Song) => Promise<void> {
  /** Solo la richiesta più recente può chiudere l'attesa. */
  let ultima = 0;

  return async function playSimilar(song: Song) {
    const richiesta = ++ultima;
    // Prima di far partire il brano: al cambio di brano l'Autoplay guarda già questo segnale.
    deps.setFindingSimilarFor(song.localId);
    try {
      await deps.playSong(song);
      const coda = deps.queue();
      let risposta: Awaited<ReturnType<PlaySimilarDeps['relatedTo']>>;
      let brani: PlayableResource[];
      try {
        risposta = await deps.relatedTo(song, BRANI_SIMILI);
        brani = risposta ? risposta.brani : await deps.adapterSimilar(song);
      } catch (error) {
        // Nessun fornitore ha risposto: il brano scelto continua da solo, come senza simili.
        deps.logWarning('Play similar failed', error);
        return;
      }
      const simili = brani.filter(resource => resource.song.nativeId !== song.nativeId);
      // Se nel frattempo l'ascoltatore ha fatto partire altro (o un'altra radio), i simili
      // appartengono a una coda che non c'è più.
      if (!simili.length || deps.queue() !== coda) return;

      const daFlowRadio = risposta?.fornitore === 'flowradio';
      const nuovi = daFlowRadio ? simili : shuffleArray(simili);
      const intera = [...coda, ...nuovi];
      deps.setQueue(intera);
      deps.setSegments([{
        startIndex: 0,
        length: intera.length,
        source: daFlowRadio
          ? { kind: 'flowradio', contextId: `flowradio-${song.localId}` }
          : { kind: 'user', contextId: 'similar', contextType: 'adhoc' },
      }]);
      deps.backend().addMediaItems(deps.toMediaItems(nuovi));
      deps.bumpQueue();
      deps.onSimilarPlaying();
    } finally {
      if (richiesta === ultima) deps.setFindingSimilarFor(null);
    }
  };
}
