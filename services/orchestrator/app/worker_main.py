"""Standalone worker entry point: `python -m app.worker_main`.

For deployments that separate the API from the workers; run the API with
ANFAIR_RUN_WORKER=0 alongside one or more of these.
"""

import asyncio
import logging

from .worker import run_forever

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_forever())
