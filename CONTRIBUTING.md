# Come lavoriamo

La divisione del lavoro è in [`docs/FlowRadio_divisione_sviluppo.pdf`](docs/FlowRadio_divisione_sviluppo.pdf).
Quel documento è la fonte: qui c'è solo come usarlo su GitHub.

## Un ramo per persona

| Ramo | Chi | Che cosa ci va |
|---|---|---|
| `sviluppo/paolo` | Paolo | `servizio/flowradio/adattatori/subsonic.py`, `catalogo_memoria.py`, `docker/`, in Yuzic il client HTTP, la voce FlowRadio e le impostazioni |
| `sviluppo/diego` | Diego | `servizio/flowradio/dominio/analisi.py`, `nucleo/indice.py`, `nucleo/ricerca.py`, `nucleo/pipeline/`, `adattatori/sqlite.py`, `repository_memoria.py`, `essentia.py`, `estrattore_finto.py` |
| `sviluppo/luigi` | Luigi | scheletro: `servizio/flowradio/porte/`, `dominio/tipi.py`, `dominio/errori.py`, `configurazione.py`, `avvio.py`, `lavoro/`, `nucleo/tristezza.py`, configurazione dei test; `valutazione/` |
| `sviluppo/salvatore` | Salvatore | `servizio/flowradio/api/`, `nucleo/percorso.py`; in Yuzic i tasti, `origineCoda.ts`, `fineCoda.ts` |

`master` è il ramo comune. Nessuno ci scrive direttamente: ci si arriva con una pull request.

## Regole per avere pochi conflitti

1. **Ognuno modifica solo i propri file.** Se serve una modifica in un file di un altro, la si chiede
   a lui (o si apre una pull request sul suo ramo). È la regola che rende il merge finale facile:
   due rami che non toccano gli stessi file non vanno in conflitto.
2. **I contratti prima del codice.** Le firme che due persone condividono (C0–C8 nel PDF) si decidono
   nella riunione e finiscono in `servizio/flowradio/porte/` e `dominio/`, scritti da Luigi.
   Dopo, si cambiano solo con l'accordo di entrambi.
3. **Lo scheletro entra presto in `master`.** Appena Luigi ha porte e tipi, li porta in `master`
   con una pull request, e ognuno aggiorna il proprio ramo:
   ```
   git fetch origin
   git merge origin/master        # nel proprio ramo sviluppo/<nome>
   ```
   Aggiornare il proprio ramo da `master` almeno una volta alla settimana evita una sola grande
   fusione alla fine.
4. **File condivisi**: `package.json`/`package-lock.json` di Yuzic e il file delle dipendenze Python.
   Chi aggiunge una dipendenza lo scrive nella descrizione della pull request; in caso di conflitto
   si tengono entrambe le righe e si rigenera il lock (`npm install`).
5. **Nessuna password nel repository.** Credenziali di Navidrome solo nel file `.env`, già ignorato.

## La giornata di merge

Prima della riunione ognuno aggiorna il proprio ramo da `master` e controlla che i propri test passino.
Poi i rami entrano in `master` in quest'ordine, uno alla volta, ciascuno con una pull request
rivista dalla persona dall'altra parte del contratto:

1. `sviluppo/luigi` (scheletro, se non è già entrato)
2. `sviluppo/diego` (dati, indice, pipeline)
3. `sviluppo/paolo` (adattatore, Docker, Yuzic FlowRadio)
4. `sviluppo/salvatore` (API, percorso, Yuzic tasti e fine coda)

Dopo ogni pull request si fanno girare i test di tutti. Se c'è un conflitto, decide il proprietario
del file secondo la tabella sopra.

## Build iOS

`.github/workflows/build-ios-unsigned.yml` (scheda Actions, «Run workflow») costruisce un `.ipa`
non firmato di `client/yuzic` da installare con Sideloadly. Gli altri workflow originali di Yuzic
(rilasci su TestFlight e Play, controlli delle pull request) sono conservati in
`client/yuzic/.github/workflows/` e non sono attivi, perché richiedono le credenziali degli autori
di Yuzic.

## Aggiornamenti da Yuzic originale

Se servisse una correzione di yuzicapp/yuzic:
```
git remote add originale https://github.com/yuzicapp/yuzic
git fetch originale master
git merge -X subtree=client/yuzic originale/master
```
