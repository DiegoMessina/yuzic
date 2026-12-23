import type { Song } from '@/domain/entities/Song';

/** Lower case and without accents, so "frate" finds "fraté". */
const fold = (text: string) => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();

/**
 * The playlist's songs that match what was typed in its search field, in
 * playlist order. Every word has to be found in the title, the artist or the
 * album, not necessarily all in the same one. A blank query matches everything.
 */
export function filterPlaylistSongs(songs: Song[], query: string): Song[] {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (words.length === 0) return songs;
  return songs.filter(song => {
    const text = fold(`${song.title} ${song.artist.name} ${song.album.title}`);
    return words.every(word => text.includes(word));
  });
}
