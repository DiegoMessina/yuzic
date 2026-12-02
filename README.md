# FlowRadio (Progetto SAPD, Gruppo 14)

FlowRadio aggiunge a una libreria musicale privata servita da Navidrome due funzioni costruite
sull'analisi del suono: una radio di brani simili al brano in ascolto e due tasti, «più tranquillo»
e «più energico», che spostano la coda in modo graduale lungo l'energia percepita.

## Struttura del repository

| Cartella | Contenuto | Proprietario |
|---|---|---|
| `client/yuzic/` | Il client Yuzic (fork di [yuzicapp/yuzic](https://github.com/yuzicapp/yuzic), React Native/Expo) con le modifiche per FlowRadio | Paolo (voce FlowRadio, client HTTP, impostazioni), Salvatore (tasti, fine coda) |
| `servizio/` | Il servizio FlowRadio in Python (FastAPI, Essentia, SQLite, NumPy) | vedi [`servizio/README.md`](servizio/README.md) |
| `docker/` | Immagine del servizio e `docker-compose.yml` con Navidrome | Paolo |
| `valutazione/` | Metriche di gradualità, taratura di τ, prova d'ascolto | Luigi |
| `docs/` | Divisione del lavoro e contratti C0–C8 | tutti |
| `.github/workflows/` | Build iOS non firmata di Yuzic (avvio manuale) | Diego |

Navidrome non è in questo repository: si usa così com'è, nella sua immagine Docker.

Chi lavora dove, i rami e le regole per ridurre i conflitti: [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Licenza

Yuzic è distribuito con licenza GPL-3.0, e il repository la mantiene (`LICENSE`).
