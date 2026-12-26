"""The copy-paste agent files must match the real tool endpoints."""
import json
import re
from pathlib import Path

import pytest

from app import voice_tools
from app.main import app
from app.recovery_copy import outcome
from app.sarvam import CALL_REFERENCE
from app.voice_live import SESSION_VARIABLE

ROOT = Path(__file__).resolve().parents[2] / 'artifacts' / 'sarvam'
TOOLS = json.loads((ROOT / 'tool_contracts.json').read_text(encoding='utf-8'))['tools']
MODELS = {'begin': voice_tools.Begin, 'turn': voice_tools.CustomerTurn, 'signal': voice_tools.Signal,
          'result': voice_tools.ToolRequest}


@pytest.mark.parametrize('tool', TOOLS, ids=lambda tool: tool['name'])
def test_tool_contract_matches_the_endpoint(tool):
    path = tool['url'].removeprefix('https://artioq.onrender.com')
    assert 'post' in app.openapi()['paths'][path]
    schema = MODELS[path.rsplit('/', 1)[1]].model_json_schema()
    # Sarvam's variable menu has no call transcript, so the optional field must not be asked for.
    assert set(tool['body']) == set(schema['properties']) - {'transcript'} == set(tool['example_request'])
    assert {name for name, field in tool['body'].items() if field['required']} == set(schema['required'])
    for name, field in tool['body'].items():
        if 'allowed_values' in field:
            assert field['allowed_values'] == schema['properties'][name]['enum']
    MODELS[path.rsplit('/', 1)[1]].model_validate(tool['example_request'])
    voice_tools.ToolReply.model_validate(tool['example_response'])


def test_instructions_name_every_tool_and_no_secret_variable():
    instructions = (ROOT / 'agent_instructions.txt').read_text(encoding='utf-8')
    assert set(re.findall(r'@(\w+)', instructions)) == {tool['name'] for tool in TOOLS}
    names = {item['name'] for item in json.loads((ROOT / 'variables.json').read_text(encoding='utf-8'))['variables']}
    assert names == {CALL_REFERENCE, SESSION_VARIABLE} and not any(name in instructions for name in names)


def test_opt_out_is_allowed_before_begin_call_and_shows_the_real_reply():
    instructions = (ROOT / 'agent_instructions.txt').read_text(encoding='utf-8')
    first, second = re.search(r'^1\. (.*)\n2\. (.*)$', instructions, re.M).groups()
    assert 'do not call @begin_call' in first and 'before anything else' not in second
    [tool] = [item for item in TOOLS if item['name'] == 'end_contact']
    assert tool['example_response']['say'] == outcome('stop', 'en') and tool['example_response']['end_call']
