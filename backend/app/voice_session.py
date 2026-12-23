"""Transport boundary for a consented voice turn."""
import asyncio
from typing import Protocol
from uuid import UUID

from app.providers import SpeechToTextProvider, TextToSpeechProvider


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
        reply = await self.handle_turn(session_id, transcript)
        return await self.synthesis.synthesize(reply, language)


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
