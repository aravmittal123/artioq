"""Run a bounded sync against the explicitly configured Artioq tenant."""
import asyncio
import json

from app.config import settings
from app.tms import Gateway, TMSError
from app.tms_sync import PostgresBudget, sync


async def main():
    config = settings()
    if not config.tms_tenant_id:
        raise TMSError('missing_local_tenant')
    key = config.tms_api_key.get_secret_value()
    async with Gateway(key, PostgresBudget(key, config.app_secret_key)) as gateway:
        print(json.dumps(await sync(gateway, config.tms_tenant_id)))


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except TMSError as error:
        raise SystemExit(f'Dellivery sync failed: {error.category}') from None
