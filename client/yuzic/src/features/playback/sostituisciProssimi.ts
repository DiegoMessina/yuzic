import type { PlayerBackend } from '@/features/player/backend';
import type { MediaItem } from '@/features/player/mediaItem';
import type { ShuffleMode } from '@/domain/playback/PlaybackModes';
import type { PlayableResource } from './playableResource';
import { tagSegment, truncateSegments, type QueueSegment, type QueueSegmentSource } from './playingQueue';

export interface SostituisciProssimiDeps {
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
}

/** Mette `brani` al posto di tutto ciò che viene dopo il brano corrente, che continua a suonare. */
export function sostituisciProssimi(
  deps: SostituisciProssimiDeps,
  brani: PlayableResource[],
  source: QueueSegmentSource
): void {
  const coda = deps.queue();
  const inizio = deps.currentIndex() + 1;
  deps.setQueue([...coda.slice(0, inizio), ...brani]);
  deps.setSegments(tagSegment(truncateSegments(deps.segments(), inizio), inizio, brani.length, source));
  // I brani nuovi hanno un loro ordine: l'ordine casuale e la coda da ripristinare erano di quella vecchia.
  deps.setShuffleMode('off');
  deps.setOriginalQueue(null);
  // Tolti uno a uno invece di ricaricare la coda, che interromperebbe il brano corrente.
  // Costa una chiamata al player per brano; con code di migliaia di brani servirebbe
  // una rimozione a intervalli nel motore.
  const backend = deps.backend();
  for (let i = coda.length - 1; i >= inizio; i--) backend.removeMediaItem(i);
  backend.addMediaItems(deps.toMediaItems(brani));
  deps.bumpQueue();
}
