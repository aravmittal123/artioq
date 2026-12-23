"""Transport boundary for a consented voice turn."""
from typing import Protocol

from app.providers import SpeechToTextProvider, TextToSpeechProvider


class VoiceTurnHandler(Protocol):
    async def __call__(self, session_id: str, transcript: str) -> str: ...


class VoiceSessionAdapter:
    def __init__(self, speech: SpeechToTextProvider, synthesis: TextToSpeechProvider,
                 handle_turn: VoiceTurnHandler):
        self.speech = speech
        self.synthesis = synthesis
        self.handle_turn = handle_turn

    async def respond(self, session_id: str, audio: bytes, language: str, *, consent: bool) -> bytes:
        if not consent:
            raise PermissionError('Voice consent is required')
        transcript = await self.speech.transcribe(audio, language)
        reply = await self.handle_turn(session_id, transcript)
        return await self.synthesis.synthesize(reply, language)
