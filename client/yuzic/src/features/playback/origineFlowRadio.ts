import type { Direzione } from '@/providers/integration/flowradio/flowradioClient';

/**
 * Perché FlowRadio ha messo un brano in coda.
 *
 * Sta sul singolo brano e non solo sui segmenti della coda: i segmenti sono intervalli di indici,
 * e un trascinamento o l'ordine casuale li scollegano dai brani che descrivevano.
 */
export interface OrigineFlowRadio {
  /** I simili di un brano, oppure un percorso nella direzione del tasto. */
  tipo: 'radio' | Direzione;
  /** Il titolo del brano da cui FlowRadio è partito. */
  seme: string;
  /** Coseno fra gli embedding del brano e del seme; assente con un servizio che non lo manda. */
  somiglianza?: number;
  /**
   * Quale tocco dell'ascoltatore l'ha aggiunto: la coda anima ogni lotto una volta sola. Assente
   * negli allungamenti dell'Autoplay, che nessuno ha chiesto in quel momento.
   */
  lotto?: number;
}

let ultimoLotto = 0;

/** Il numero di un nuovo lotto: uno per ogni tocco andato a buon fine. */
export const nuovoLotto = (): number => ++ultimoLotto;

/**
 * L'origine da mostrare per la coda: quella del primo brano di FlowRadio dal corrente in poi.
 * Il brano di partenza non ne ha una sua, ma quello che lo segue sì.
 */
export function origineDaMostrare(
  origini: (OrigineFlowRadio | null)[],
  currentIndex: number
): OrigineFlowRadio | null {
  return origini.slice(Math.max(currentIndex, 0)).find(origine => origine !== null) ?? null;
}

/**
 * Il coseno come percentuale da mostrare accanto al brano.
 *
 * Su 5926 brani veri: due a caso hanno coseno mediano 0,40 (può essere negativo), i primi venti
 * simili di solito fra 0,80 e 0,97.
 */
export function percentualeSomiglianza(coseno: number): number {
  // TODO(human): scegliere la scala. Ora è il coseno così com'è, coi negativi a 0.
  return Math.round(Math.max(0, coseno) * 100);
}
