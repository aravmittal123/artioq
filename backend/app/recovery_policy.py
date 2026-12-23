"""Deterministic safety decisions for customer turns."""
import re
import unicodedata
from enum import StrEnum


class TurnDecision(StrEnum):
    STOP_CONTACT = 'STOP_CONTACT'
    CONFIRMED = 'CONFIRMED'
    CONTINUE = 'CONTINUE'


STOP_PHRASES = frozenset({
    'stop', 'unsubscribe', 'stop messaging me', 'do not contact me',
    "don't contact me", 'message mat karo', 'mujhe message mat karo',
    'stop bhejna band karo', 'message bhejna band karo', 'messages bhejna band karo',
    'मैसेज मत करो', 'संदेश मत भेजो', 'मुझे संदेश मत भेजो',
    'செய்தி அனுப்ப வேண்டாம்', 'எனக்கு செய்தி அனுப்ப வேண்டாம்',
})
CONFIRM_PHRASES = frozenset({
    'yes', 'yes confirm', 'confirm', 'haan', 'han', 'हाँ', 'हां',
    'हाँ पक्का', 'ஆமாம்', 'ஆம்', 'உறுதி செய்கிறேன்',
    'yes, correct', 'yes correct', 'हाँ, सही है', 'हाँ सही है',
    'haan sahi hai', 'haan, sahi hai', 'ஆம், சரி', 'ஆமாம், சரி',
})


def decide_turn(text: str, *, state: str, current_revision: int,
                presented_revision: int | None) -> TurnDecision:
    """Require an explicit reply tied to the proposal the customer saw."""
    normalized = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    normalized = re.sub(r'\s+', ' ', normalized).strip(' .!?।')
    if normalized in STOP_PHRASES:
        return TurnDecision.STOP_CONTACT
    if (state == 'AWAITING_CONFIRMATION' and presented_revision == current_revision
            and normalized in CONFIRM_PHRASES):
        return TurnDecision.CONFIRMED
    return TurnDecision.CONTINUE
