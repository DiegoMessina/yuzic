import type { Song } from '@/domain/entities/Song';
import { createFlowRadioClient, FlowRadioError } from '@/providers/integration/flowradio/flowradioClient';

/**
 * «FlowRadio» al posto dell'Instant Mix (contratti C1 e C8).
 *
 * Chiede al servizio FlowRadio i brani che suonano come `seed` e li trasforma in brani di Yuzic
 * (il servizio restituisce solo gli ID di Navidrome). L'ordine è quello del servizio, per
 * somiglianza decrescente: non si mescola.
 *
 * Restituisce `null` quando FlowRadio non può rispondere (rete, tempo scaduto, brano non
 * analizzato, nessun simile…): è il segnale per il chiamante di ripiegare sull'Instant Mix
 * originale. Una sola regola, come da contratto: tutto ciò che non è una lista di brani fa
 * scattare il ripiego.
 */
export async function flowradioSimilarSongs(opts: {
  serverUrl: string;
  seed: Song;
  /** ID nativi dei brani già in coda: il servizio non deve riproporli (al più 200). */
  queuedNativeIds: string[];
  getSong: (nativeId: string) => Promise<Song | null>;
}): Promise<Song[] | null> {
  const { serverUrl, seed, queuedNativeIds, getSong } = opts;
  try {
    const client = createFlowRadioClient(serverUrl);
    const escludi = queuedNativeIds.filter(id => id !== seed.nativeId);
    const ids = await client.getSimili(seed.nativeId, escludi);

    const risolti = await Promise.allSettled(ids.map(id => getSong(id)));
    const brani = risolti
      .map(r => (r.status === 'fulfilled' ? r.value : null))
      .filter((s): s is Song => s !== null && s.nativeId !== seed.nativeId);
    return brani.length > 0 ? brani : null;
  } catch (e) {
    if (e instanceof FlowRadioError) return null;
    throw e;
  }
}
