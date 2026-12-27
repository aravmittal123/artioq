"""Deterministic safety decisions for customer turns."""
import re
import unicodedata
from enum import StrEnum

from app.recovery_language import is_agreement, is_contact_stop


class TurnDecision(StrEnum):
    STOP_CONTACT = 'STOP_CONTACT'
    CONFIRMED = 'CONFIRMED'
    CONTINUE = 'CONTINUE'


STOP_PHRASES = frozenset({
    'stop', 'unsubscribe', 'stop messaging me', 'do not contact me',
    "don't contact me", "don't message me again", 'message mat karo', 'mujhe message mat karo',
    'message mat karna', 'मुझे आगे मैसेज मत करना', 'இனிமேல் எனக்கு மெசேஜ் அனுப்ப வேண்டாம்',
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

NONWRITE_PATTERNS = {
    'close_politely': re.compile(
        r'\b(?:idiots?|go to hell|pagal ho|bekaar ho|dimaag mat khao|stupid|shut up|bastards?|fuck\w*|bullshit|wtf|'
        r'bakwas|saale|kamine|chor ho)\b|बेकार हो|बकवास|चोर हो|कमीने|பயனற்றவர்கள்|முட்டாள்', re.I),
    'no_promise': re.compile(
        r'\b(?:discounts?|refunds?|free (?:delivery|shipping)|cash ?back|compensation|compensate|coupon|'
        r'\d+ ?(?:%|percent) off|(?:rs\.? ?|₹ ?|inr ?)\d+ off|price kam|paise (?:wapas|kam)|chhoot|offer do)\b'
        r'|छूट|रिफंड|डिस्काउंट|मुआवज़ा|मुआवजा|पैसे (?:वापस|कम)|தள்ளுபடி|பணத்தைத் திருப்பி|பணம் திரும்ப|இழப்பீடு', re.I),
    'redirect': re.compile(
        r'\b(?:cricket score|match (?:score|kaun jeeta)|recommend (?:a )?(?:good )?phone|phone batao|'
        r'weather|mausam|tell me a joke|joke sunao|who won|who is the (?:prime minister|president))\b'
        r'|मैच कौन जीता|மேட்ச் யார் ஜெயித்தார்', re.I),
    'human_request': re.compile(
        r'\b(?:talk|speak|connect me|transfer me|put me through) (?:to|with) (?:a |an |the |some |your )?(?:real |live )?'
        r'(?:human|person|agent|executive|representative|someone|somebody|operator|manager|support|customer care|delivery team)\b'
        r'|\b(?:connect|transfer) (?:me )?(?:to|with) (?:\w+ ){0,2}(?:support|care|agent|person|human|team|manager|executive|representative)\b|\bhuman (?:agent|please)\b'
        r'|\b(?:want|need|give me|get me|ask for|let me have) (?:to have )?(?:a |an |some )?(?:real |live )?(?:human|person|agent|representative|executive|operator|manager)\b'
        r'|\b(?:insaan|insan|aadmi|admi|agent|executive|manager|officer|customer care|support|delivery team|kisi) (?:se|ke saath) (?:hi )?(?:meri )?baat (?!ki |ho gayi|hui)'
        r'|(?:इंसान|आदमी|व्यक्ति|एजेंट|अधिकारी|मैनेजर|कस्टमर केयर|डिलीवरी टीम|किसी) (?:से|के साथ) (?:ही )?(?:मेरी )?बात (?!की |हो गई|हुई)'
        r'|(?:மனித|கஸ்டமர் கே|வாடிக்கையாளர் சேவை|ஊழிய|அதிகாரி|ஏஜெ|மேலாள|ஒருவ|யாரிட|யாருட|குழு)\S* (?:நேரடியாக )?பேச|\b(?:manushan|aal|yaar|yaaru|oruthar|agent) ?kitta\w* pesa', re.I),
}


def nonwrite_outcome(text: str) -> str | None:
    for outcome, pattern in NONWRITE_PATTERNS.items():
        if pattern.search(text):
            if outcome == 'redirect' and re.search(r'courier|delivery|driver|डिलीवरी|டெலிவரி', text, re.I):
                continue
            return outcome
    return None


def decide_turn(text: str, *, state: str, current_revision: int,
                presented_revision: int | None, action: str | None = None) -> TurnDecision:
    """Require an explicit reply tied to the proposal the customer saw."""
    normalized = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    normalized = re.sub(r'\s+', ' ', normalized).strip(' .!?।')
    if normalized in STOP_PHRASES or is_contact_stop(text):
        return TurnDecision.STOP_CONTACT
    if (state == 'AWAITING_CONFIRMATION' and presented_revision == current_revision
            and '?' not in text and (normalized in CONFIRM_PHRASES or is_agreement(text, action))):
        return TurnDecision.CONFIRMED
    return TurnDecision.CONTINUE
