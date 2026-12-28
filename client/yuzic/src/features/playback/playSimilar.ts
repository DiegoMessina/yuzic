import type { Song } from '@/domain/entities/Song';
import type { LocalId } from '@/domain/identity/LocalId';
import type { PlayableResource } from './playableResource';
import { nuovoLotto } from './origineFlowRadio';
import type { QueueSegmentSource } from './playingQueue';
import type { QueueFillProvider } from './queueProviders';
import shuffleArray from './shuffleArray';
import { sostituisciProssimi, type SostituisciProssimiDeps } from './sostituisciProssimi';

/** Brani simili chiesti per la voce FlowRadio. */
const BRANI_SIMILI = 20;

export interface PlaySimilarDeps extends SostituisciProssimiDeps {
  /** Sostituisce la coda col solo brano scelto e lo fa partire. */
  playSong: (song: Song) => Promise<void>;
  isPlaying: () => boolean;
  resume: () => Promise<void>;
  /**
   * I fornitori dell'Autoplay in fila, esclusa la libreria, con chi ha risposto; null se nessuno è
   * configurato.
   */
  relatedTo: (song: Song, count: number, escludi: LocalId[]) => Promise<{ brani: PlayableResource[]; fornitore: QueueFillProvider['id'] } | null>;
  /** I simili dell'adattatore, quando nessun fornitore è configurato. */
  adapterSimilar: (song: Song) => Promise<PlayableResource[]>;
  /** Il brano di cui si stanno cercando i simili (dock e coda mostrano l'attesa), o null. */
  setFindingSimilarFor: (localId: LocalId | null) => void;
  /** I simili sono in coda, trovati da FlowRadio o da un altro fornitore. */
  onSimilarPlaying: (daFlowRadio: boolean) => void;
  /**
   * Nessun simile per il brano che già suona: la coda è rimasta com'era, e senza un avviso il
   * tocco sembrerebbe non aver fatto nulla.
   */
  onCodaInvariata: () => void;
  logWarning: (message: string, error: unknown) => void;
}

/**
 * La voce «FlowRadio» del menu del brano (e il tocco su un brano della Home).
 *
 * Se il brano scelto è quello che già suona, continua da dov'è e cambiano solo i brani dopo di lui;
 * se nessun simile arriva, la coda resta com'era.
 *
 * Altrimenti il brano scelto parte subito, da solo; i simili arrivano dopo (FlowRadio può metterci fino a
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
      const giaInCorso = deps.queue()[deps.currentIndex()]?.song.localId === song.localId;
      if (!giaInCorso) await deps.playSong(song);
      else if (!deps.isPlaying()) await deps.resume();

      const coda = deps.queue();
      const seme = coda[deps.currentIndex()];
      const ascoltati = coda.slice(0, deps.currentIndex()).map(resource => resource.song.localId);
      let risposta: Awaited<ReturnType<PlaySimilarDeps['relatedTo']>>;
      let brani: PlayableResource[];
      try {
        risposta = await deps.relatedTo(song, BRANI_SIMILI, ascoltati);
        brani = risposta ? risposta.brani : await deps.adapterSimilar(song);
      } catch (error) {
        // Nessun fornitore ha risposto: il brano scelto continua, con la coda che aveva.
        deps.logWarning('Play similar failed', error);
        if (giaInCorso && richiesta === ultima) deps.onCodaInvariata();
        return;
      }
      // Se nel frattempo l'ascoltatore ha fatto partire altro (o un'altra radio), i simili
      // appartengono a una coda che non c'è più. Una coda che continua può invece essere cambiata:
      // basta che ci sia ancora il brano di partenza.
      const ancoraSua = giaInCorso ? deps.queue().includes(seme) : deps.queue() === coda;
      if (richiesta !== ultima || !ancoraSua) return;

      // Riletti ora: durante l'attesa il brano può essere avanzato. Un brano non sta due volte in coda.
      const tenuti = new Set(
        deps.queue().slice(0, deps.currentIndex() + 1).map(resource => resource.song.localId)
      );
      const simili = brani.filter(resource => !tenuti.has(resource.song.localId));
      if (!simili.length) {
        if (giaInCorso) deps.onCodaInvariata();
        return;
      }

      const daFlowRadio = risposta?.fornitore === 'flowradio';
      const lotto = nuovoLotto();
      const nuovi = daFlowRadio
        ? simili.map(brano => ({ ...brano, flowradio: brano.flowradio && { ...brano.flowradio, lotto } }))
        : shuffleArray(simili);
      const source: QueueSegmentSource = daFlowRadio
        ? { kind: 'flowradio', contextId: `flowradio-${song.localId}` }
        : { kind: 'user', contextId: 'similar', contextType: 'adhoc' };
      sostituisciProssimi(deps, nuovi, source);
      // Una coda nata dal tocco è tutta della radio, brano scelto compreso; una che continua tiene
      // l'album o la playlist dei brani già ascoltati.
      if (!giaInCorso) deps.setSegments([{ startIndex: 0, length: deps.queue().length, source }]);
      deps.onSimilarPlaying(daFlowRadio);
    } finally {
      if (richiesta === ultima) deps.setFindingSimilarFor(null);
    }
  };
}
