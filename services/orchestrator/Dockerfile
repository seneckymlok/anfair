# Anfair orchestrator. One image, two process groups (see fly.toml): the API
# with the job worker riding along, and the scheduler on its own machine.
FROM python:3.12-slim

# Bytecode caching is pointless in a container that starts once, and unbuffered
# output is what makes `fly logs` show anything before a crash.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

# Dependencies first: they change far less often than the code, so this layer
# survives most deploys.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Run as a non-root user. Nothing here needs to write to the filesystem.
RUN useradd --create-home --uid 10001 anfair
USER anfair

EXPOSE 8080

# Overridden per process group in fly.toml; this is the sensible default if
# the image is run directly.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
