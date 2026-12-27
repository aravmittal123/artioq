from typing import Protocol

from app.telegram import SentMessage


class TMSProvider(Protocol):
    async def get_shipment(self, tenant_id: str, awb: str) -> dict: ...


class LLMProvider(Protocol):
    async def interpret(self, sanitized_text: str) -> dict: ...


class VoiceProvider(Protocol):
    async def call(self, destination: str, context: dict) -> str: ...


class SpeechToTextProvider(Protocol):
    async def transcribe(self, audio: bytes, language: str) -> str: ...


class TextToSpeechProvider(Protocol):
    async def synthesize(self, text: str, language: str) -> bytes: ...


class TelephonyProvider(VoiceProvider, Protocol):
    async def end(self, session_id: str) -> None: ...


class ServiceabilityProvider(Protocol):
    async def check(self, pincode: str) -> str: ...


class MessagingProvider(Protocol):
    async def send(self, recipient: str, text: str) -> SentMessage: ...
