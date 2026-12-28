import { useEffect, useRef, useState } from 'react';

/** Quanto resta segnato un lotto appena arrivato: abbastanza perché finisca l'ultima riga animata. */
const NOVITA_MS = 2000;

/**
 * Il lotto di brani da animare adesso, o null.
 *
 * La coda resta montata anche nascosta: i brani nuovi si animano quando la si guarda, una volta sola.
 */
export function useLottoNuovo(lotto: number | null, visible: boolean): number | null {
  const ultimoVisto = useRef<number | null>(null);
  const [nuovo, setNuovo] = useState<number | null>(null);

  useEffect(() => {
    if (!visible || lotto === null || lotto === ultimoVisto.current) return;
    ultimoVisto.current = lotto;
    setNuovo(lotto);
    const timer = setTimeout(() => setNuovo(null), NOVITA_MS);
    return () => {
      clearTimeout(timer);
      setNuovo(null);
    };
  }, [visible, lotto]);

  return nuovo;
}
