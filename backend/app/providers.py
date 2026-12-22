from typing import Protocol


class TMSProvider(Protocol):
    async def get_shipment(self, tenant_id: str, awb: str) -> dict: ...


class LLMProvider(Protocol):
    async def interpret(self, sanitized_text: str) -> dict: ...


class VoiceProvider(Protocol):
    async def call(self, destination: str, context: dict) -> str: ...


class ServiceabilityProvider(Protocol):
    async def check(self, pincode: str) -> str: ...


class MessagingProvider(Protocol):
    async def send(self, recipient: str, text: str) -> str: ...
