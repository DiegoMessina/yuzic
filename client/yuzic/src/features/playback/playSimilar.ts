import type { PlayerBackend } from '@/features/player/backend';
import type { MediaItem } from '@/features/player/mediaItem';
import type { Song } from '@/domain/entities/Song';
import type { LocalId } from '@/domain/identity/LocalId';
import type { ShuffleMode } from '@/domain/playback/PlaybackModes';
import type { PlayableResource } from './playableResource';
import { nuovoLotto } from './origineFlowRadio';
import type { QueueSegment } from './playingQueue';
import type { QueueFillProvider } from './queueProviders';
import shuffleArray from './shuffleArray';

/** Brani simili chiesti per la voce FlowRadio. */
const BRANI_SIMILI = 20;

/**
 * Entro quanti secondi dalla fine un brano fermo conta come finito e non in pausa. La posizione
 * arriva dal player circa una volta al secondo, quindi l'ultima nota può essere un po' prima della
 * fine. Più stretto del margine della cronologia: qui una pausa vera va ripresa da dov'era.
 */
const MARGINE_FINE_SEC = 2;

export interface PlaySimilarDeps {
  /** Sostituisce la coda col solo brano scelto e lo fa partire. */
  playSong: (song: Song) => Promise<void>;
  /**
   * I fornitori dell'Autoplay in fila, esclusa la libreria, con chi ha risposto; null se nessuno è
   * configurato.
   */
  relatedTo: (song: Song, count: number, escludi: LocalId[]) => Promise<{ brani: PlayableResource[]; fornitore: QueueFillProvider['id'] } | null>;
  /** I simili dell'adattatore, quando nessun fornitore è configurato. */
  adapterSimilar: (song: Song) => Promise<PlayableResource[]>;
  queue: () => PlayableResource[];
  setQueue: (resources: PlayableResource[]) => void;
  setSegments: (segments: QueueSegment[]) => void;
  currentIndex: () => number;
  setCurrentIndex: (index: number) => void;
  setShuffleMode: (mode: ShuffleMode) => void;
  setOriginalQueue: (resources: PlayableResource[] | null) => void;
  isPlaying: () => boolean;
  /** Riprende il brano in pausa da dov'era. */
  resume: () => Promise<void>;
  /** Suona il server (jukebox): la coda è la sua e non si può sfoltire da qui. */
  remoteOwnsPlayback: () => boolean;
  backend: () => PlayerBackend;
  toMediaItems: (resources: PlayableResource[]) => MediaItem[];
  bumpQueue: () => void;
  /** Il brano di cui si stanno cercando i simili (dock e coda mostrano l'attesa), o null. */
  setFindingSimilarFor: (localId: LocalId | null) => void;
  /** I simili sono in coda: il toast «Playing similar music». */
  onSimilarPlaying: (daFlowRadio: boolean) => void;
  /**
   * Nessun simile per il brano che già suona: resta in coda da solo, e senza un avviso non si
   * capirebbe perché gli altri sono spariti.
   */
  onNessunSimile: () => void;
  logWarning: (message: string, error: unknown) => void;
}

/**
 * La voce «FlowRadio» del menu del brano (e il tocco su un brano della Home).
 *
 * Il brano scelto parte subito, da solo; se è quello già in ascolto continua da dov'è. I simili
 * arrivano dopo (FlowRadio può metterci fino a 10 s) e si accodano senza interrompere quello che
 * suona. Se ha risposto FlowRadio restano nell'ordine ricevuto e la coda prende l'etichetta
 * `flowradio`, così l'Autoplay la allunga con FlowRadio; se hanno risposto i simili di Navidrome
 * sono mescolati e la coda resta normale.
 */
export function createPlaySimilar(deps: PlaySimilarDeps): (song: Song) => Promise<void> {
  /** Solo la richiesta più recente può chiudere l'attesa. */
  let ultima = 0;

  /** Il brano è fermo perché è arrivato alla fine: riprenderlo non farebbe sentire niente. */
  const fermoAllaFine = () => {
    const { position, duration } = deps.backend().getProgress();
    return !deps.isPlaying() && duration > 0 && duration - position <= MARGINE_FINE_SEC;
  };

  /**
   * Lascia in coda solo il brano corrente, senza ricaricarlo: ricaricare la coda lo farebbe
   * ripartire da capo e azzererebbe l'ascolto in corso.
   */
  const tieniSoloCorrente = async (corrente: PlayableResource) => {
    deps.setOriginalQueue(null);
    deps.setShuffleMode('off');
    deps.setQueue([corrente]);
    deps.setSegments([{
      startIndex: 0,
      length: 1,
      source: { kind: 'user', contextId: corrente.song.localId, contextType: 'adhoc' },
    }]);
    deps.setCurrentIndex(0);
    // Dal fondo, così gli indici dei brani ancora da togliere non si spostano. Costa una chiamata
    // al player per brano, come nel percorso; con code di migliaia di brani servirebbe una
    // rimozione a intervalli nel motore.
    const backend = deps.backend();
    const attivo = backend.getActiveMediaItemIndex();
    for (let i = backend.getQueue().length - 1; i >= 0; i--) {
      if (i !== attivo) backend.removeMediaItem(i);
    }
    deps.bumpQueue();
    if (!deps.isPlaying()) await deps.resume();
  };

  /**
   * Fa suonare il brano scelto, da solo in coda. Se era già in ascolto dà i brani sentiti prima di
   * lui, da non riproporre; altrimenti null.
   */
  const avvia = async (song: Song): Promise<LocalId[] | null> => {
    const corrente = deps.queue()[deps.currentIndex()];
    const continua = corrente?.song.localId === song.localId
      && !deps.remoteOwnsPlayback()
      // Dopo il jukebox il player del telefono può avere ancora un altro brano.
      && deps.backend().getActiveMediaItem()?.mediaId === song.localId
      && !fermoAllaFine();
    if (!continua) {
      await deps.playSong(song);
      return null;
    }
    const ascoltati = deps.queue().slice(0, deps.currentIndex()).map(resource => resource.song.localId);
    await tieniSoloCorrente(corrente);
    return ascoltati;
  };

  return async function playSimilar(song: Song) {
    const richiesta = ++ultima;
    // Prima di far partire il brano: al cambio di brano l'Autoplay guarda già questo segnale.
    deps.setFindingSimilarFor(song.localId);
    try {
      const ascoltati = await avvia(song);
      const coda = deps.queue();
      let risposta: Awaited<ReturnType<PlaySimilarDeps['relatedTo']>>;
      let brani: PlayableResource[];
      try {
        risposta = await deps.relatedTo(song, BRANI_SIMILI, ascoltati ?? []);
        brani = risposta ? risposta.brani : await deps.adapterSimilar(song);
      } catch (error) {
        // Nessun fornitore ha risposto: il brano scelto continua da solo, come senza simili.
        deps.logWarning('Play similar failed', error);
        brani = [];
        risposta = null;
      }
      const esclusi = new Set([song.localId, ...(ascoltati ?? [])]);
      const simili = brani.filter(resource => !esclusi.has(resource.song.localId));
      // Se nel frattempo l'ascoltatore ha fatto partire altro (o un'altra radio), i simili
      // appartengono a una coda che non c'è più.
      if (richiesta !== ultima || deps.queue() !== coda) return;
      if (!simili.length) {
        if (ascoltati) deps.onNessunSimile();
        return;
      }

      const daFlowRadio = risposta?.fornitore === 'flowradio';
      const lotto = nuovoLotto();
      const nuovi = daFlowRadio
        ? simili.map(brano => ({ ...brano, flowradio: brano.flowradio && { ...brano.flowradio, lotto } }))
        : shuffleArray(simili);
      const intera = [...coda, ...nuovi];
      deps.setQueue(intera);
      deps.setSegments([{
        startIndex: 0,
        length: intera.length,
        source: daFlowRadio
          ? { kind: 'flowradio', contextId: `flowradio-${song.localId}` }
          : { kind: 'user', contextId: 'similar', contextType: 'adhoc' },
      }]);
      const backend = deps.backend();
      const finitoNellAttesa = !deps.remoteOwnsPlayback() && fermoAllaFine();
      backend.addMediaItems(deps.toMediaItems(nuovi));
      deps.bumpQueue();
      // Il player si è fermato alla fine del brano: accodare non basta a farlo ripartire.
      if (finitoNellAttesa) {
        backend.skipToIndex(coda.length);
        backend.play();
      }
      deps.onSimilarPlaying(daFlowRadio);
    } finally {
      if (richiesta === ultima) deps.setFindingSimilarFor(null);
    }
  };
}
