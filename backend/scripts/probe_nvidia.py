"""Probe the configured provider using fixed synthetic text."""
import asyncio

from app.config import settings
from app.nvidia import NvidiaProvider
from app.recovery_intent import interpret


async def main():
    config = settings()
    provider = NvidiaProvider(config.nvidia_api_key.get_secret_value(), config.nvidia_model)
    examples = (
        ('en', 'Could you send me a payment link for this delivery?', 'prepaid'),
        ('hi', 'कृपया मेरा पता बदलें।', 'address_update'),
        ('hinglish', 'Kal nahi, parso shaam ko bhejna.', 'reattempt'),
        ('ta', 'நாளை காலை கொண்டு வாருங்கள்.', 'reattempt'),
        ('en', 'Could I settle the amount digitally before the courier comes back?', 'prepaid'),
        ('hi', 'पैकेट को वापस भेज दीजिए, अब ज़रूरत नहीं है।', 'rto'),
        ('hinglish', 'Ghar ki jagah office pe parcel chahiye, shipping details badal do.', 'address_update'),
        ('ta', 'இன்று வீட்டில் யாரும் இல்லை. அடுத்த நாள் மாலையில் கொண்டு வாருங்கள்.', 'reattempt'),
    )
    results = await asyncio.gather(*(provider.interpret_synthetic(text) for _, text, _ in examples))
    local_matches = hybrid_matches = remote_count = 0
    for (language, text, expected), (result, remote) in zip(examples, results, strict=True):
        local_matches += interpret(text).primary == expected
        hybrid_matches += result.primary == expected
        remote_count += remote
        print(language, 'provider' if remote else 'fallback', result.primary,
              'match' if result.primary == expected else 'mismatch')
    print('local matches:', local_matches, 'hybrid matches:', hybrid_matches,
          'valid remote replies:', remote_count, 'synthetic cases:', len(examples))


if __name__ == '__main__':
    asyncio.run(main())
