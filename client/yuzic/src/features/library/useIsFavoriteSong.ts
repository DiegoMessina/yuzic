import type { Song } from '@/domain/entities/Song';
import { useStarredSongs } from '@/features/library/useStarredSongs';

/**
 * One set per starred list, shared by every row that asks: building it row by
 * row would walk thousands of favourites for each one on screen.
 */
const idSets = new WeakMap<Song[], Set<string>>();

/** Whether the song with this id, local or the server's own, is a favourite. */
export function useIsFavoriteSong(id: string | undefined): boolean {
  const { songs } = useStarredSongs();
  let ids = idSets.get(songs);
  if (!ids) {
    ids = new Set(songs.flatMap(song => [song.localId, song.nativeId]));
    idSets.set(songs, ids);
  }
  return !!id && ids.has(id);
}
