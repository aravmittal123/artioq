"""NVIDIA interpretation for a reviewed synthetic evaluation corpus."""
import json
import re

import httpx
from pydantic import ValidationError

from app.recovery_intent import Interpretation, interpret

ENDPOINT = 'https://integrate.api.nvidia.com/v1/chat/completions'


class NvidiaProvider:
    def __init__(self, key: str, model: str, *, transport=None):
        self.key = key
        self.model = model
        self.transport = transport

    async def interpret_synthetic(self, text: str) -> tuple[Interpretation, bool]:
        """Caller supplies a reviewed artificial turn, never live customer text."""
        if self.key and self.model:
            try:
                async with httpx.AsyncClient(transport=self.transport, timeout=12,
                                             trust_env=False, follow_redirects=False) as client:
                    response = await client.post(ENDPOINT, headers={'Authorization': f'Bearer {self.key}'},
                        json={
                            'model': self.model,
                            'messages': [
                                {'role': 'system', 'content': (
                                    'Classify the user turn for a parcel delivery workflow. '
                                    'Return one JSON object matching this schema. '
                                    + json.dumps(Interpretation.model_json_schema())
                                )},
                                {'role': 'user', 'content': text},
                            ],
                            'temperature': 0,
                            'max_tokens': 1024,
                            'stream': False,
                        })
                    response.raise_for_status()
                    content = response.json()['choices'][0]['message']['content']
                    if isinstance(content, str):
                        fence = re.fullmatch(r'```(?:json)?\s*(.*?)\s*```', content.strip(), re.DOTALL)
                        if fence:
                            content = fence[1]
                    return Interpretation.model_validate_json(content), True
            except (httpx.HTTPError, ValidationError, ValueError, KeyError, IndexError, TypeError):
                pass
        return interpret(text), False
