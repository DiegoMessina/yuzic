import {
  createFlowRadioClient,
  ESCLUSI_MAX,
  FlowRadioError,
  TEMPO_MAX_MS,
  testConnection,
} from './flowradioClient';

const originalFetch = global.fetch;
const URL_BASE = 'http://flowradio.test:8000';

function rispondi(stato: number, corpo: unknown): jest.Mock {
  const mock = jest.fn().mockResolvedValue({
    ok: stato >= 200 && stato < 300,
    status: stato,
    json: async () => corpo,
  });
  global.fetch = mock as unknown as typeof fetch;
  return mock;
}

async function errore(promessa: Promise<unknown>): Promise<FlowRadioError> {
  try {
    await promessa;
  } catch (e) {
    expect(e).toBeInstanceOf(FlowRadioError);
    return e as FlowRadioError;
  }
  throw new Error('doveva fallire');
}

afterEach(() => {
  global.fetch = originalFetch;
  jest.useRealTimers();
});

describe('getSimili', () => {
  it('chiama GET /simili con seme, n ed esclusi e restituisce i brani', async () => {
    const f = rispondi(200, { brani: ['b', 'c'] });
    const client = createFlowRadioClient(`${URL_BASE}/`);

    await expect(client.getSimili('a', ['x', 'y'])).resolves.toEqual([{ id: 'b' }, { id: 'c' }]);

    const [url, init] = f.mock.calls[0];
    const u = new URL(url);
    expect(u.origin + u.pathname).toBe(`${URL_BASE}/simili`);
    expect(u.searchParams.get('brano')).toBe('a');
    expect(u.searchParams.get('n')).toBe('20');
    expect(u.searchParams.get('escludi')).toBe('x,y');
    expect(init.signal).toBeDefined();
  });

  it('abbina a ogni brano la sua somiglianza', async () => {
    rispondi(200, { brani: ['b', 'c'], somiglianze: [0.95, 0.9] });
    await expect(createFlowRadioClient(URL_BASE).getSimili('a', []))
      .resolves.toEqual([{ id: 'b', somiglianza: 0.95 }, { id: 'c', somiglianza: 0.9 }]);
  });

  it('abbina a ogni brano la differenza di energia', async () => {
    rispondi(200, { brani: ['b', 'c'], differenze_energia: [-0.1, 0] });
    await expect(createFlowRadioClient(URL_BASE).getPercorso('a', 'tranquillo', []))
      .resolves.toEqual([{ id: 'b', differenzaEnergia: -0.1 }, { id: 'c', differenzaEnergia: 0 }]);
  });

  it('ignora somiglianze che non corrispondono ai brani, senza perdere i brani', async () => {
    rispondi(200, { brani: ['b', 'c'], somiglianze: [0.95] });
    await expect(createFlowRadioClient(URL_BASE).getSimili('a', [])).resolves.toEqual([{ id: 'b' }, { id: 'c' }]);
  });

  it('senza esclusi non manda il parametro escludi', async () => {
    const f = rispondi(200, { brani: ['b'] });
    await createFlowRadioClient(URL_BASE).getSimili('a', []);
    expect(new URL(f.mock.calls[0][0]).searchParams.has('escludi')).toBe(false);
  });

  it('manda al più 200 esclusi: gli ultimi, i più vicini alla fine della coda', async () => {
    const f = rispondi(200, { brani: ['b'] });
    const tanti = Array.from({ length: 250 }, (_, i) => `id${i}`);
    await createFlowRadioClient(URL_BASE).getSimili('a', tanti);
    const esclusi = new URL(f.mock.calls[0][0]).searchParams.get('escludi')!.split(',');
    expect(esclusi).toHaveLength(ESCLUSI_MAX);
    expect(esclusi[0]).toBe('id50');
    expect(esclusi[ESCLUSI_MAX - 1]).toBe('id249');
  });

  it('una lista vuota con 200 è nessun_simile (una sola regola per il ripiego)', async () => {
    rispondi(200, { brani: [] });
    expect((await errore(createFlowRadioClient(URL_BASE).getSimili('a', []))).codice).toBe('nessun_simile');
  });

  it('un corpo senza elenco di brani è un errore di rete', async () => {
    rispondi(200, { brani: [1, 2] });
    expect((await errore(createFlowRadioClient(URL_BASE).getSimili('a', []))).codice).toBe('rete');
  });
});

describe('getPercorso', () => {
  it('chiama POST /percorso con brano, direzione ed esclusi', async () => {
    const f = rispondi(200, { brani: ['b'] });
    await expect(createFlowRadioClient(URL_BASE).getPercorso('a', 'energico', ['x'])).resolves.toEqual([{ id: 'b' }]);

    const [url, init] = f.mock.calls[0];
    expect(url).toBe(`${URL_BASE}/percorso`);
    expect(init.method).toBe('POST');
    expect(init.headers['Content-Type']).toBe('application/json');
    expect(JSON.parse(init.body)).toEqual({ brano: 'a', direzione: 'energico', escludi: ['x'] });
  });

  it('manda gli ultimi 200 esclusi', async () => {
    const f = rispondi(200, { brani: ['b'] });
    const tanti = Array.from({ length: 250 }, (_, i) => `id${i}`);
    await createFlowRadioClient(URL_BASE).getPercorso('a', 'tranquillo', tanti);
    expect(JSON.parse(f.mock.calls[0][1].body).escludi).toEqual(tanti.slice(-ESCLUSI_MAX));
  });
});

describe('errori del servizio', () => {
  it.each([
    [404, 'brano_sconosciuto'],
    [422, 'non_analizzabile'],
    [422, 'fascia_vuota'],
    [422, 'nessun_simile'],
    [422, 'parametri_non_validi'],
    [503, 'analisi_in_corso'],
    [503, 'archivio_non_disponibile'],
  ])('HTTP %i %s diventa FlowRadioError con lo stesso codice', async (stato, codice) => {
    rispondi(stato, { errore: codice, motivo: 'spiegazione' });
    const e = await errore(createFlowRadioClient(URL_BASE).getPercorso('a', 'tranquillo', []));
    expect(e.codice).toBe(codice);
    expect(e.message).toContain('spiegazione');
  });

  it('un codice sconosciuto o un corpo non JSON diventano «rete»', async () => {
    rispondi(500, { errore: 'boh', motivo: 'x' });
    expect((await errore(createFlowRadioClient(URL_BASE).getSimili('a', []))).codice).toBe('rete');

    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 502,
      json: async () => {
        throw new SyntaxError('non JSON');
      },
    }) as unknown as typeof fetch;
    expect((await errore(createFlowRadioClient(URL_BASE).getSimili('a', []))).codice).toBe('rete');
  });

  it('server irraggiungibile: rete', async () => {
    global.fetch = jest.fn().mockRejectedValue(new TypeError('Network request failed')) as unknown as typeof fetch;
    expect((await errore(createFlowRadioClient(URL_BASE).getSimili('a', []))).codice).toBe('rete');
  });

  it('oltre 10 secondi: tempo_scaduto', async () => {
    jest.useFakeTimers();
    global.fetch = jest.fn(
      (_url: string, init?: RequestInit) =>
        new Promise<Response>((_ok, no) => {
          init?.signal?.addEventListener('abort', () => {
            const e = new Error('Aborted');
            e.name = 'AbortError';
            no(e);
          });
        }),
    ) as unknown as typeof fetch;

    const attesa = errore(createFlowRadioClient(URL_BASE).getSimili('a', []));
    await jest.advanceTimersByTimeAsync(TEMPO_MAX_MS);
    expect((await attesa).codice).toBe('tempo_scaduto');
  });

  it('senza indirizzo non si può creare il client', () => {
    expect(() => createFlowRadioClient('  ')).toThrow(FlowRadioError);
  });
});

describe('prova di connessione', () => {
  it('restituisce lo stato del servizio', async () => {
    const f = rispondi(200, { versione: '0.1.0', brani_analizzati: 812, in_coda: 3 });
    await expect(testConnection(URL_BASE)).resolves.toEqual({ versione: '0.1.0', brani_analizzati: 812, in_coda: 3 });
    expect(f.mock.calls[0][0]).toBe(`${URL_BASE}/stato`);
  });

  it('con un corpo diverso da /stato fallisce', async () => {
    rispondi(200, { ciao: 1 });
    expect((await errore(testConnection(URL_BASE))).codice).toBe('rete');
  });
});
