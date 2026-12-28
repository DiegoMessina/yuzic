import { filterLibraryItems } from './filterLibraryItems';
import type { LibraryItem } from './librarySort';

const items = [
  { kind: 'album', data: { title: 'Meno per meno', artist: { name: 'Cor Veleno' } } },
  { kind: 'artist', data: { name: 'Brusco' } },
  { kind: 'playlist', data: { title: 'Estàte' } },
] as unknown as LibraryItem[];

const kinds = (query: string) => filterLibraryItems(items, query).map(item => item.kind);

describe('filterLibraryItems', () => {
  it('keeps everything for a blank query', () => {
    expect(filterLibraryItems(items, ' ')).toBe(items);
  });

  it('finds each kind by its own name, ignoring accents', () => {
    expect(kinds('veleno meno')).toEqual(['album']);
    expect(kinds('BRUS')).toEqual(['artist']);
    expect(kinds('estate')).toEqual(['playlist']);
  });
});
