# Servizio FlowRadio (Python)

Struttura prevista (contratti e firme in `docs/FlowRadio_divisione_sviluppo.pdf`). Le iniziali sono
il proprietario di ciascun file: P Paolo, D Diego, L Luigi, S Salvatore.

```
flowradio/
  dominio/      analisi.py D · tipi.py L · errori.py L
  porte/        L (catalogo.py, repository.py, estrattore.py)
  nucleo/       indice.py D · ricerca.py D · percorso.py S · tristezza.py L · pipeline/ D
  adattatori/   subsonic.py P · catalogo_memoria.py P · sqlite.py D · repository_memoria.py D
                essentia.py D · estrattore_finto.py D
  lavoro/       processo.py L
  api/          app.py S · schemi.py S
  configurazione.py L · avvio.py L
tests/          ognuno i test dei propri file
```

Test, dalla cartella `servizio/`:

```
pip install -e ".[test]"
pytest
```

Lo stesso controllo gira su GitHub a ogni push che tocca `servizio/` (workflow «Servizio»).
