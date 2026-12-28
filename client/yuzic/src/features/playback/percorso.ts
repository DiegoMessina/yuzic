import type { Song } from '@/domain/entities/Song';
import type { LocalId } from '@/domain/identity/LocalId';
import {
  FlowRadioError,
  TEMPO_MAX_MS,
  type Direzione,
  type MisureFlowRadio,
} from '@/providers/integration/flowradio/flowradioClient';
import { nuovoLotto } from './origineFlowRadio';
import { playableOnly, type PlayableResource } from './playableResource';
import { sostituisciProssimi, type SostituisciProssimiDeps } from './sostituisciProssimi';

interface PercorsoDeps extends SostituisciProssimiDeps {
  /** I brani del percorso, nell'ordine del servizio; un errore se FlowRadio non ne ha. */
  chiediPercorso: (
    brano: string,
    direzione: Direzione,
    escludi: string[],
    onMisure: (id: LocalId, misure: MisureFlowRadio) => void
  ) => Promise<Song[]>;
  resolvePlayableSong: (song: Song) => PlayableResource | null;
  /** Il percorso è in coda. */
  onPercorso: (direzione: Direzione) => void;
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
 * Risponde se il percorso è entrato in coda.
 */
export function createPercorso(deps: PercorsoDeps): (direzione: Direzione) => Promise<boolean> {
  return async function playPercorso(direzione: Direzione) {
    const seme = deps.queue()[deps.currentIndex()];
    if (!seme) return false;

    let brani: PlayableResource[];
    const misure = new Map<LocalId, MisureFlowRadio>();
    try {
      const escludi = deps.queue().map(resource => resource.song.nativeId);
      // Il tempo massimo vale per tutto: la risposta del servizio e la lettura dei brani dal server.
      const songs = await entroTempoMax(deps.chiediPercorso(
        seme.song.nativeId, direzione, escludi, (id, sue) => { misure.set(id, sue); },
      ));
      brani = playableOnly(
        songs
          .map(deps.resolvePlayableSong)
          .filter((resource): resource is PlayableResource => Boolean(resource))
      );
      if (!brani.length) throw new FlowRadioError('nessun_simile');
    } catch (error) {
      if (error instanceof FlowRadioError && error.codice === 'fascia_vuota') {
        deps.notify.info(deps.t(GIA_AL_LIMITE[direzione]));
        return false;
      }
      deps.logWarning('Percorso failed', error);
      deps.notify.error(deps.t('playing.flowradio.unavailable'));
      return false;
    }

    // L'ascoltatore ha fatto partire altro: il percorso appartiene a una coda che non c'è più.
    // Si cerca proprio quella voce, non lo stesso brano, che può stare anche nella coda nuova.
    if (!deps.queue().includes(seme)) return false;

    const lotto = nuovoLotto();
    const annotati = brani.map((brano): PlayableResource => ({
      ...brano,
      flowradio: {
        ...misure.get(brano.song.localId),
        tipo: direzione,
        seme: seme.song.title,
        lotto,
      },
    }));
    sostituisciProssimi(deps, annotati, {
      kind: 'percorso',
      contextId: `percorso-${seme.song.localId}`,
    });
    deps.onPercorso(direzione);
    return true;
  };
}
