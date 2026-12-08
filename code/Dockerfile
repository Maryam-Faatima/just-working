# GreatTest framework image (Phases 0-3 pipeline + local API).
# The target agent and the React frontend are NOT part of this image.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# git is needed because GreatTest clones git URLs (see understand/acquire.py)
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy directories and files (using wildcards so the build succeeds whether
# files are present in the early branch skeleton or populated from develop)
COPY understand/ understand/
COPY testing/ testing/
COPY evidence/ evidence/
COPY schemas/ schemas/
COPY fixtures/ fixtures/
COPY *pipeline.py* *api.py* *phase0_questions.md* ./

# Run as a normal user; outputs/ repos/ uploads/ are created under /app
RUN useradd --create-home greattest \
    && mkdir -p /app/outputs /app/repos /app/uploads \
    && chown -R greattest:greattest /app
USER greattest

# Default entrypoint: runs pipeline.py if present, or falls back to python
ENTRYPOINT ["sh", "-c", "if [ -f pipeline.py ]; then exec python pipeline.py \"$@\"; else exec python \"$@\"; fi", "--"]
CMD ["--help"]
