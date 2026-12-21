import type { Song } from '@/domain/entities/Song';
import { flowradioSimilarSongs } from './flowradioSimilar';

const originalFetch = global.fetch;
const song = (nativeId: string) => ({ nativeId, title: nativeId } as unknown as Song);

function servizioRisponde(stato: number, corpo: unknown): jest.Mock {
  const mock = jest.fn().mockResolvedValue({ ok: stato < 300, status: stato, json: async () => corpo });
  global.fetch = mock as unknown as typeof fetch;
  return mock;
}

afterEach(() => {
  global.fetch = originalFetch;
});

describe('flowradioSimilarSongs', () => {
  it('restituisce i brani nell\'ordine del servizio, senza mescolarli', async () => {
    servizioRisponde(200, { brani: ['c', 'a', 'b'] });
    const brani = await flowradioSimilarSongs({
      serverUrl: 'http://nas:8000', seed: song('seme'), queuedNativeIds: [],
      getSong: async id => song(id),
    });
    expect(brani!.map(s => s.nativeId)).toEqual(['c', 'a', 'b']);
  });

  it('manda al servizio gli ID in coda, ma non il seme', async () => {
    const f = servizioRisponde(200, { brani: ['x'] });
    await flowradioSimilarSongs({
      serverUrl: 'http://nas:8000', seed: song('seme'), queuedNativeIds: ['seme', 'q1', 'q2'],
      getSong: async id => song(id),
    });
    const u = new URL(f.mock.calls[0][0]);
    expect(u.searchParams.get('brano')).toBe('seme');
    expect(u.searchParams.get('escludi')).toBe('q1,q2');
  });

  it('salta i brani che Navidrome non sa risolvere e il seme eventualmente restituito', async () => {
    servizioRisponde(200, { brani: ['a', 'rotto', 'seme', 'b'] });
    const brani = await flowradioSimilarSongs({
      serverUrl: 'http://nas:8000', seed: song('seme'), queuedNativeIds: [],
      getSong: async id => {
        if (id === 'rotto') throw new Error('404');
        return song(id);
      },
    });
    expect(brani!.map(s => s.nativeId)).toEqual(['a', 'b']);
  });

  it.each([
    ['servizio che dice non_analizzabile', 422, { errore: 'non_analizzabile', motivo: 'x' }],
    ['lista vuota', 200, { brani: [] }],
    ['errore del server', 500, { errore: 'boh' }],
  ])('%s: null, cioè ripiego sull\'Instant Mix', async (_nome, stato, corpo) => {
    servizioRisponde(stato, corpo);
    await expect(flowradioSimilarSongs({
      serverUrl: 'http://nas:8000', seed: song('seme'), queuedNativeIds: [], getSong: async id => song(id),
    })).resolves.toBeNull();
  });

  it('rete spenta: null', async () => {
    global.fetch = jest.fn().mockRejectedValue(new TypeError('Network request failed')) as unknown as typeof fetch;
    await expect(flowradioSimilarSongs({
      serverUrl: 'http://nas:8000', seed: song('seme'), queuedNativeIds: [], getSong: async id => song(id),
    })).resolves.toBeNull();
  });

  it('se nessun brano si riesce a risolvere: null', async () => {
    servizioRisponde(200, { brani: ['a', 'b'] });
    await expect(flowradioSimilarSongs({
      serverUrl: 'http://nas:8000', seed: song('seme'), queuedNativeIds: [], getSong: async () => null,
    })).resolves.toBeNull();
  });
});
