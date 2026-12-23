"""Probe the configured provider using fixed synthetic text."""
import asyncio

from app.config import settings
from app.nvidia import NvidiaProvider


async def main():
    config = settings()
    provider = NvidiaProvider(config.nvidia_api_key.get_secret_value(), config.nvidia_model)
    examples = (
        ('en', 'Could you send me a payment link for this delivery?', 'prepaid'),
        ('hi', 'कृपया मेरा पता बदलें।', 'address_update'),
        ('hinglish', 'Kal nahi, parso shaam ko bhejna.', 'reattempt'),
        ('ta', 'நாளை காலை கொண்டு வாருங்கள்.', 'reattempt'),
    )
    for language, text, expected in examples:
        result, remote = await provider.interpret_synthetic(text)
        print(language, 'provider' if remote else 'fallback', result.primary,
              'match' if result.primary == expected else 'mismatch')


if __name__ == '__main__':
    asyncio.run(main())
