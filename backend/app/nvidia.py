"""NVIDIA interpretation for a reviewed synthetic evaluation corpus."""
import json
import re
import asyncio

import httpx
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.recovery_intent import Intent, Interpretation, interpret

ENDPOINT = 'https://integrate.api.nvidia.com/v1/chat/completions'


class AdvisoryChoice(BaseModel):
    primary: Intent
    language: Literal['en', 'hi', 'hinglish', 'ta']


def clarification_hint(local: Interpretation) -> str:
    """Serialize only closed vocabulary decisions and presence flags."""
    return json.dumps({
        'language': local.language,
        'possible_intents': [local.primary.value, *(item.value for item in local.secondary)],
        'negated_intents': [item.value for item in local.negated],
        'has_slot': local.slot is not None,
        'has_date': any(value is not None for value in (local.day_offset, local.weekday, local.day_month)),
        'has_pincode': local.pincode is not None,
    }, ensure_ascii=True)


async def suggest_clarification(local: Interpretation, provider: 'NvidiaProvider'):
    """An advisory choice cannot create a proposal or supply action inputs."""
    allowed = {local.primary, *local.secondary} - {Intent.UNKNOWN, Intent.OPT_OUT, *local.negated}
    if len(allowed) < 2:
        return None
    result, remote = await provider.interpret_synthetic(clarification_hint(local), advisory=True)
    if remote and result.primary in allowed:
        return result.primary
    return None


class AddressPart(BaseModel):
    ask: Literal['line1', 'landmark', 'city', 'pincode']


async def suggest_address_part(provider: 'NvidiaProvider', language, message, *, given, missing):
    """Ask the model which one part of the address to ask about next. It sees field names and flags, never the words."""
    allowed = [part for part in ('line1', 'landmark', 'city', 'pincode') if part in missing]
    if len(allowed) < 2:
        return None
    hint = json.dumps({'language': language, 'parts_allowed': allowed, 'parts_given': sorted(set(given) - {'region', 'house'}),
                       'message_has_digits': any(char.isdecimal() for char in message), 'message_words': min(len(message.split()), 20)})
    choice, remote = await provider.interpret_synthetic(hint, advisory=(AddressPart, (
        'A customer is correcting a delivery address, and the last reply could not be read. Choose the one part to ask about next '
        'from parts_allowed. Return one JSON object with that part in ask. Do not invent address details. ')))
    return choice.ask if remote and choice.ask in allowed else None


class NvidiaProvider:
    def __init__(self, key: str, model: str, *, transport=None):
        self.key = key
        self.model = model
        self.transport = transport
        self.last_status = None
        self.usage = {'requests': 0, 'input_tokens': 0, 'output_tokens': 0, 'quota_responses': 0}

    async def interpret_synthetic(self, text: str, *, advisory=False) -> tuple[BaseModel, bool]:
        """Caller supplies a reviewed artificial turn, never live customer text.

        `advisory` may be a (model, instruction) pair for another closed choice.
        """
        safe_text = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[email]', text)
        safe_text = re.sub(r'(?<!\w)\+?\d(?:[ .()-]*\d){6,}(?!\w)', '[number]', safe_text)
        answer, own_instruction = advisory if isinstance(advisory, tuple) else (AdvisoryChoice, None)
        instruction = own_instruction or (
            'Choose one item from possible_intents that is not in negated_intents. '
            'Return one JSON object with the chosen label in primary and the copied language in language. '
            'Set needs_clarification to true. Do not infer fields or actions. '
        ) if advisory else 'Classify the user turn for a parcel delivery workflow. '
        for attempt in range(2 if self.key and self.model else 0):
            try:
                async with httpx.AsyncClient(transport=self.transport, timeout=12,
                                             trust_env=False, follow_redirects=False) as client:
                    self.usage['requests'] += 1
                    response = await client.post(ENDPOINT, headers={'Authorization': f'Bearer {self.key}'},
                        json={
                            'model': self.model,
                            'messages': [
                                {'role': 'system', 'content': (
                                    instruction
                                    + ('' if advisory else 'Return one JSON object matching this schema. '
                                     + json.dumps(Interpretation.model_json_schema()))
                                )},
                                {'role': 'user', 'content': safe_text},
                            ],
                            'temperature': 0,
                            'max_tokens': 128 if advisory else 1024,
                            **({'chat_template_kwargs': {'enable_thinking': False}}
                               if advisory and self.model == 'nvidia/nemotron-3.5-super-vl-120b-a12b' else {}),
                            'stream': False,
                        })
                    self.last_status = response.status_code
                    if response.status_code == 429:
                        self.usage['quota_responses'] += 1
                        break
                    if response.status_code in {500, 502, 503, 504} and attempt == 0:
                        await asyncio.sleep(0.25)
                        continue
                    response.raise_for_status()
                    data = response.json()
                    usage = data.get('usage') or {}
                    for target, source in [('input_tokens', 'prompt_tokens'), ('output_tokens', 'completion_tokens')]:
                        value = usage.get(source)
                        if type(value) is int and value >= 0:
                            self.usage[target] += value
                    content = data['choices'][0]['message']['content']
                    if isinstance(content, str):
                        fence = re.fullmatch(r'```(?:json)?\s*(.*?)\s*```', content.strip(), re.DOTALL)
                        if fence:
                            content = fence[1]
                    if advisory:
                        choice = answer.model_validate_json(content)
                        if own_instruction:
                            return choice, True
                        return Interpretation(primary=choice.primary, secondary=[], negated=[],
                                              language=choice.language, needs_clarification=True), True
                    return Interpretation.model_validate_json(content), True
            except httpx.TransportError as error:
                self.last_status = type(error).__name__
                if attempt == 0:
                    await asyncio.sleep(0.25)
                    continue
                break
            except (httpx.HTTPError, ValidationError, ValueError, KeyError, IndexError, TypeError, AttributeError):
                break
        return interpret(text), False
