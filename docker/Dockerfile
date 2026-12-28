# Contesto di build: servizio/ (vedi docker-compose.yml)
FROM python:3.12-slim

# versione fissata: le più recenti hanno wheel solo per Python 3.14
RUN pip install --no-cache-dir essentia-tensorflow==2.1b6.dev1389

ADD https://essentia.upf.edu/models/feature-extractors/musicnn/msd-musicnn-1.pb \
    https://essentia.upf.edu/models/feature-extractors/musicnn/msd-musicnn-1.json \
    https://essentia.upf.edu/models/classification-heads/deam/deam-msd-musicnn-2.pb \
    https://essentia.upf.edu/models/classification-heads/deam/deam-msd-musicnn-2.json \
    https://essentia.upf.edu/models/classification-heads/mood_sad/mood_sad-msd-musicnn-1.pb \
    https://essentia.upf.edu/models/classification-heads/mood_sad/mood_sad-msd-musicnn-1.json \
    /modelli/

WORKDIR /servizio
COPY pyproject.toml ./
COPY flowradio ./flowradio
RUN pip install --no-cache-dir .

ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "flowradio.avvio"]
