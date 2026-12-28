import type { Direzione, MisureFlowRadio } from '@/providers/integration/flowradio/flowradioClient';

/**
 * Perché FlowRadio ha messo un brano in coda.
 *
 * Sta sul singolo brano e non solo sui segmenti della coda: i segmenti sono intervalli di indici,
 * e un trascinamento o l'ordine casuale li scollegano dai brani che descrivevano.
 */
export interface OrigineFlowRadio extends MisureFlowRadio {
  /** I simili di un brano, oppure un percorso nella direzione del tasto. */
  tipo: 'radio' | Direzione;
  /** Il titolo del brano da cui FlowRadio è partito. */
  seme: string;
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
 * La differenza di energia in punti, da −100 a 100: di quanti posti su cento il brano sta sopra o
 * sotto quello di partenza, con la libreria in fila dal più tranquillo al più energico.
 */
export function puntiEnergia(differenza: number): number {
  return Math.round(differenza * 100) || 0; // `|| 0`: niente «−0»
}

/** I punti di energia in media dei brani che devono ancora suonare e hanno la stessa origine di `mostrata`. */
export function energiaMedia(
  origini: (OrigineFlowRadio | null)[],
  currentIndex: number,
  mostrata: OrigineFlowRadio
): number | null {
  const differenze = origini.slice(currentIndex + 1).flatMap(origine =>
    origine && origine.lotto === mostrata.lotto && origine.seme === mostrata.seme
      && origine.differenzaEnergia !== undefined ? [origine.differenzaEnergia] : []);
  if (!differenze.length) return null;
  return puntiEnergia(differenze.reduce((somma, d) => somma + d, 0) / differenze.length);
}

/**
 * Il coseno come percentuale da mostrare accanto al brano.
 *
 * Il servizio sbianca gli embedding: su 5926 brani veri due a caso stanno intorno a 0 (può essere
 * negativo), i primi venti simili di solito fra 0,32 e 0,48, la stessa canzone rimasterizzata 0,74.
 */
export function percentualeSomiglianza(coseno: number): number {
  // TODO(human): scegliere la scala. Ora è il coseno così com'è, coi negativi a 0.
  return Math.round(Math.max(0, coseno) * 100);
}
