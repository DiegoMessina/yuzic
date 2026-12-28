import type { Song } from '@/domain/entities/Song';
import { wordMatcher } from '@/components/matchesWords';

/**
 * The playlist's songs that match what was typed in its search field, in
 * playlist order. Every word has to be found in the title, the artist or the
 * album, not necessarily all in the same one. A blank query matches everything.
 */
export function filterPlaylistSongs(songs: Song[], query: string): Song[] {
  const matches = wordMatcher(query);
  if (!matches) return songs;
  return songs.filter(song => matches(song.title, song.artist.name, song.album.title));
}
