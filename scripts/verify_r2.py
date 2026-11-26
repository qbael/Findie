"""Read and verify every validated processed object in the transfer inventory."""

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from backend.app.infrastructure.storage import ProcessedStorage
from backend.app.shared.errors import ApiError
from config.backend.settings import get_settings


async def verify(directory):
    inventory = (directory / "r2-inventory.json").read_bytes()
    manifest = json.loads((directory / "manifest.json").read_text())
    if hashlib.sha256(inventory).hexdigest() != manifest["r2_digest"]:
        raise ValueError("The R2 inventory checksum differs from the manifest.")
    rows = json.loads(inventory)
    storage = ProcessedStorage(get_settings())
    for row in rows:
        if storage.bucket != row["bucket"]:
            raise ValueError("R2 must be configured with the original bucket.")
        await storage.read(
            SimpleNamespace(
                bucket=row["bucket"],
                object_key=row["key"],
                byte_size=row["size"],
                sha256=row["sha256"],
            )
        )
    print(f"Verified {len(rows)} processed objects.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    try:
        asyncio.run(verify(parser.parse_args().directory))
    except (ApiError, OSError, ValueError, KeyError):
        raise SystemExit("R2 inventory verification failed.") from None
