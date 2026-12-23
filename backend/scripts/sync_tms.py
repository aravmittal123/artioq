"""Run a bounded sync against the explicitly configured Artioq tenant."""
import asyncio
import json

from app.tms import TMSError
from app.tms_sync import sync_configured_tenant


async def main():
    print(json.dumps(await sync_configured_tenant()))


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except TMSError as error:
        raise SystemExit(f'Dellivery sync failed: {error.category}') from None
