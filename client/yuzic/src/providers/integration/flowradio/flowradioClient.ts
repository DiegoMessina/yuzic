import { fetchWithTimeout, RequestTimeoutError } from '@/providers/http/fetchWithTimeout';

/**
 * Client HTTP del servizio FlowRadio (contratti C1 e C8). Lo usano la voce «FlowRadio» del menu
 * del brano (Paolo) e i tasti «più tranquillo / più energico» e il controllo di fine coda
 * (Salvatore).
 *
 * Regola unica per chi lo chiama: tutto ciò che non è una lista di brani fa scattare il ripiego
 * (l'Instant Mix originale). Per questo anche una lista vuota con codice 200 è un errore
 * (`nessun_simile`).
 */

export type CodiceErrore =
  | 'brano_sconosciuto'
  | 'non_analizzabile'
  | 'fascia_vuota'
  | 'analisi_in_corso'
  | 'archivio_non_disponibile'
  | 'nessun_simile'
  | 'rete'
  | 'tempo_scaduto';

export type Direzione = 'tranquillo' | 'energico';

export class FlowRadioError extends Error {
  readonly codice: CodiceErrore;

  constructor(codice: CodiceErrore, motivo?: string) {
    super(motivo ? `${codice}: ${motivo}` : codice);
    this.name = 'FlowRadioError';
    this.codice = codice;
  }
}

/** Tempo massimo di una chiamata (contratto C8). */
export const TEMPO_MAX_MS = 10_000;
/** Brani richiesti per default a /simili e numero massimo di esclusi (contratto C1). */
export const BRANI_DEFAULT = 20;
export const ESCLUSI_MAX = 200;

const CODICI_DEL_SERVIZIO: ReadonlySet<string> = new Set<CodiceErrore>([
  'brano_sconosciuto',
  'non_analizzabile',
  'fascia_vuota',
  'analisi_in_corso',
  'archivio_non_disponibile',
  'nessun_simile',
]);

export interface StatoServizio {
  versione: string;
  brani_analizzati: number;
  in_coda: number;
}

export type FlowRadioClient = ReturnType<typeof createFlowRadioClient>;

export function createFlowRadioClient(indirizzo: string) {
  const base = indirizzo.trim().replace(/\/+$/, '');
  if (!base) throw new FlowRadioError('rete', 'indirizzo di FlowRadio non impostato');

  async function chiama(percorso: string, init: RequestInit = {}): Promise<unknown> {
    let risposta: Response;
    try {
      risposta = await fetchWithTimeout(`${base}${percorso}`, {
        ...init,
        timeoutMs: TEMPO_MAX_MS,
        headers: { Accept: 'application/json', ...(init.headers as Record<string, string> | undefined) },
      });
    } catch (e) {
      if (e instanceof RequestTimeoutError) throw new FlowRadioError('tempo_scaduto');
      throw new FlowRadioError('rete', e instanceof Error ? e.message : undefined);
    }

    let corpo: unknown;
    try {
      corpo = await risposta.json();
    } catch {
      throw new FlowRadioError('rete', `risposta non valida (${risposta.status})`);
    }

    if (!risposta.ok) {
      const { errore, motivo } = (corpo ?? {}) as { errore?: unknown; motivo?: unknown };
      const testo = typeof motivo === 'string' ? motivo : `HTTP ${risposta.status}`;
      if (typeof errore === 'string' && CODICI_DEL_SERVIZIO.has(errore)) {
        throw new FlowRadioError(errore as CodiceErrore, testo);
      }
      throw new FlowRadioError('rete', testo); // codice che il client non conosce
    }
    return corpo;
  }

  function elencoDiBrani(corpo: unknown): string[] {
    const brani = (corpo as { brani?: unknown } | null)?.brani;
    if (!Array.isArray(brani) || !brani.every(b => typeof b === 'string')) {
      throw new FlowRadioError('rete', 'formato della risposta inatteso');
    }
    if (brani.length === 0) throw new FlowRadioError('nessun_simile');
    return brani;
  }

  return {
    /** GET /simili: brani simili al seme, mai quelli in `escludi`. */
    async getSimili(seme: string, escludi: string[], n: number = BRANI_DEFAULT): Promise<string[]> {
      const query = new URLSearchParams({ brano: seme, n: String(n) });
      if (escludi.length > 0) query.set('escludi', escludi.slice(0, ESCLUSI_MAX).join(','));
      return elencoDiBrani(await chiama(`/simili?${query.toString()}`));
    },

    /** POST /percorso: percorso graduale «più tranquillo» o «più energico» a partire dal brano. */
    async getPercorso(brano: string, direzione: Direzione, escludi: string[]): Promise<string[]> {
      return elencoDiBrani(
        await chiama('/percorso', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ brano, direzione, escludi: escludi.slice(0, ESCLUSI_MAX) }),
        }),
      );
    },

    /** GET /stato: per «prova connessione» nelle impostazioni. */
    async getStato(): Promise<StatoServizio> {
      const corpo = (await chiama('/stato')) as Partial<StatoServizio> | null;
      if (!corpo || typeof corpo.versione !== 'string') {
        throw new FlowRadioError('rete', 'formato della risposta inatteso');
      }
      return corpo as StatoServizio;
    },
  };
}

/** Prova di connessione: risolve con lo stato del servizio, altrimenti solleva FlowRadioError. */
export async function testConnection(indirizzo: string): Promise<StatoServizio> {
  return createFlowRadioClient(indirizzo).getStato();
}
