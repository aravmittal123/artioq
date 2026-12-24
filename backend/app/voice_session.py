"""Transport boundary for a consented voice turn."""
import asyncio
from calendar import month_name
import re
import unicodedata
from typing import Protocol
from uuid import UUID

from app.providers import SpeechToTextProvider, TextToSpeechProvider

TAMIL_DIGITS = ('பூஜ்ஜியம்', 'ஒன்று', 'இரண்டு', 'மூன்று', 'நான்கு', 'ஐந்து',
                'ஆறு', 'ஏழு', 'எட்டு', 'ஒன்பது')
TAMIL_MONTHS = ('ஜனவரி', 'பிப்ரவரி', 'மார்ச்', 'ஏப்ரல்', 'மே', 'ஜூன்',
                'ஜூலை', 'ஆகஸ்ட்', 'செப்டம்பர்', 'அக்டோபர்', 'நவம்பர்', 'டிசம்பர்')

HINDI_MONTHS = ('जनवरी', 'फ़रवरी', 'मार्च', 'अप्रैल', 'मई', 'जून', 'जुलाई', 'अगस्त', 'सितंबर', 'अक्टूबर',
                'नवंबर', 'दिसंबर')


def normalize_transcript(value: str) -> str:
    return ''.join(str(unicodedata.decimal(char)) if char.isdecimal() else char
                   for char in unicodedata.normalize('NFKC', value))


def speech_render(value: str, language: str) -> str:
    if language != 'ta':
        months = HINDI_MONTHS if language == 'hi' else month_name[1:]
        value = re.sub(r'\b(\d{4})-(0[1-9]|1[0-2])-(\d{2})\b',
                       lambda m: f'{int(m[3])} {months[int(m[2]) - 1]}', value)
        return re.sub(r'(?<!\d)[1-9][0-9]{5}(?!\d)', lambda m: ' '.join(m[0]), value)

    def render_date(match):
        year, month, day = (int(part) for part in match.groups())
        return f'{day} {TAMIL_MONTHS[month - 1]} {year}' if 1 <= month <= 12 else match[0]

    value = re.sub(r'\b(\d{4})-(\d{2})-(\d{2})\b', render_date, value)
    value = re.sub(r'\b(\d{1,2}):(\d{2})\b',
                   lambda m: f'{int(m[1])} மணி {int(m[2])} நிமிடம்', value)
    return re.sub(r'(?<!\d)[1-9][0-9]{5}(?!\d)',
                  lambda m: ' '.join(TAMIL_DIGITS[int(digit)] for digit in m[0]), value)


class VoiceTurnHandler(Protocol):
    async def __call__(self, session_id: str, transcript: str) -> str: ...


class VoiceSessionAdapter:
    def __init__(self, speech: SpeechToTextProvider, synthesis: TextToSpeechProvider,
                 handle_turn: VoiceTurnHandler):
        self.speech = speech
        self.synthesis = synthesis
        self.handle_turn = handle_turn

    async def respond(self, session_id: str, audio: bytes, language: str, *,
                      consent: bool, final: bool = False) -> bytes:
        if not consent:
            raise PermissionError('Voice consent is required')
        if not final:
            raise ValueError('A final transcript is required')
        transcript = await self.speech.transcribe(audio, language)
        reply = await self.handle_turn(session_id, normalize_transcript(transcript))
        return await self.synthesis.synthesize(speech_render(reply, language), language)


def customer_voice_session(speech: SpeechToTextProvider, synthesis: TextToSpeechProvider, *,
                           conversation_id: str, token: str,
                           proposal_id: UUID | None) -> VoiceSessionAdapter:
    """Bind a consented call to the customer credential and the offer it presented."""
    from app.recovery import process_voice_turn

    async def handle(session_id: str, transcript: str) -> str:
        if session_id != conversation_id:
            raise PermissionError('Voice session mismatch')
        return await asyncio.to_thread(process_voice_turn, conversation_id, token, proposal_id, transcript)

    return VoiceSessionAdapter(speech, synthesis, handle)
