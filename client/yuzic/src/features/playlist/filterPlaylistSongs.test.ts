import type { Song } from '@/domain/entities/Song';
import { filterPlaylistSongs } from './filterPlaylistSongs';

const song = (title: string, artist: string, album = '') =>
  ({ title, artist: { name: artist }, album: { title: album } }) as Song;

const songs = [
  song('Sex on the Beach', 'Tony Effe'),
  song('Ciao fraté', 'Cor Veleno', 'Meno per meno'),
];

const titles = (query: string) => filterPlaylistSongs(songs, query).map(s => s.title);

describe('filterPlaylistSongs', () => {
  it('keeps everything for a blank query', () => {
    expect(filterPlaylistSongs(songs, '   ')).toBe(songs);
  });

  it('ignores case and accents', () => {
    expect(titles('FRATE')).toEqual(['Ciao fraté']);
  });

  it('finds words spread over title, artist and album', () => {
    expect(titles('tony sex')).toEqual(['Sex on the Beach']);
    expect(titles('veleno meno')).toEqual(['Ciao fraté']);
  });

  it('needs every word', () => {
    expect(titles('tony fraté')).toEqual([]);
  });
});
