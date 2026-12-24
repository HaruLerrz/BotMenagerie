"""Strict streamed text or ONE read_public_links call. No general tool loop."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import AsyncIterable

from .providers import ProviderError, no_tool_calls
from .request_safety import check_access


def link_tool(count: int) -> dict:
    return {
        'type': 'function',
        'function': {
            'name': 'read_public_links',
            'description': 'Select numbered sources only when the current user explicitly asks to read them now.',
            'parameters': {
                'type': 'object', 'additionalProperties': False, 'required': ['indices'],
                'properties': {'indices': {
                    'type': 'array', 'minItems': 1, 'maxItems': count, 'uniqueItems': True,
                    'items': {'type': 'integer', 'minimum': 1, 'maximum': count},
                }},
            },
        },
    }


def _require(condition):
    if not condition:
        raise ProviderError('Invalid link tool stream')


def _unique(pairs):
    data = {}
    for key, value in pairs:
        _require(key not in data)
        data[key] = value
    return data


def _invalid_number(_):
    raise ValueError


def _object(raw):
    try:
        value = json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_number)
    except (ValueError, RecursionError):
        raise ProviderError('Malformed link tool data') from None
    _require(isinstance(value, dict))
    return value


@dataclass(frozen=True)
class LinkRound:
    text: str = field(repr=False)
    usage: dict = field(repr=False)
    call_id: str | None = field(default=None, repr=False)
    indices: tuple[int, ...] = ()

    def assistant_call(self) -> dict:
        # Rebuild from typed values. Never replay draft prose or arbitrary fields.
        return {'role': 'assistant', 'content': None, 'tool_calls': [{
            'id': self.call_id, 'type': 'function',
            'function': {'name': 'read_public_links',
                         'arguments': json.dumps({'indices': self.indices}, separators=(',', ':'))},
        }]}


class _Selection:
    """Only the first fragment declares the call, independent of event boundaries."""

    def __init__(self):
        self.call_id = None
        self.arguments = ''

    def append(self, part):
        _require(isinstance(part, dict) and set(part) <= {'index', 'id', 'type', 'function'})
        _require(type(part.get('index')) is int and part['index'] == 0)
        _require(part.get('type', 'function') == 'function')
        fn = part.get('function')
        _require(isinstance(fn, dict) and set(fn) <= {'name', 'arguments'})
        if self.call_id is None:
            _require(part.get('type') == 'function' and fn.get('name') == 'read_public_links')
            ident = part.get('id')
            _require(isinstance(ident, str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', ident))
            self.call_id = ident
        else:
            _require('id' not in part and 'name' not in fn and 'arguments' in fn)
        value = fn.get('arguments', '')
        _require(isinstance(value, str) and len(self.arguments) + len(value) <= 4000)
        self.arguments += value

    def indices(self, count):
        data = _object(self.arguments)
        _require(set(data) == {'indices'})
        indices = data['indices']
        _require(isinstance(indices, list) and 1 <= len(indices) <= count)
        _require(all(type(n) is int and 1 <= n <= count for n in indices))
        _require(len(indices) == len(set(indices)))
        return tuple(indices)


async def read_link_stream(lines: AsyncIterable[str], count: int) -> LinkRound:
    """count=0 forbids all calls. Validate before leaving the metered HTTP scope."""
    _require(type(count) is int and 0 <= count <= 8)
    selection = _Selection()
    text, usage = [], {}
    finish = None
    total = events = output = 0
    async for line in lines:
        check_access()
        total += len(line) + 1
        _require(len(line) <= 1_000_005 and total <= 16_000_000)
        if not line or line.startswith(':'):
            continue
        _require(line.startswith('data:'))
        raw = line[5:].strip()
        if raw == '[DONE]':
            check_access()
            if selection.call_id is not None:
                _require(finish == 'tool_calls')
                return LinkRound('', usage, selection.call_id, selection.indices(count))
            answer = ''.join(text)
            _require(finish == 'stop' and answer.strip())
            return LinkRound(answer, usage)
        events += 1
        _require(events <= 50_000 and len(raw) <= 1_000_000)
        data = _object(raw)
        _require(no_tool_calls(data) and data.get('error') is None)
        if isinstance(data.get('usage'), dict):
            usage = data['usage']
        choices = data.get('choices', [])
        _require(isinstance(choices, list) and len(choices) <= 1)
        if not choices:
            _require(isinstance(data.get('usage'), dict))
            continue
        choice = choices[0]
        _require(isinstance(choice, dict) and choice.get('message') is None
                 and 'tool_calls' not in choice and 'function_call' not in choice)
        _require(type(choice.get('index', 0)) is int and choice.get('index', 0) == 0)
        delta = choice.get('delta', {})
        _require(isinstance(delta, dict) and delta.get('role', 'assistant') == 'assistant')
        _require(finish is None or not delta)
        _require(delta.get('function_call') is None and not delta.get('refusal'))
        content = delta.get('content')
        if content is not None:
            _require(isinstance(content, str))
            output += len(content)
            _require(output <= 500_000)
            if content:
                _require(finish is None)
                text.append(content)
        if 'tool_calls' in delta:
            parts = delta['tool_calls']
            _require(count and finish is None and isinstance(parts, list) and 1 <= len(parts) <= 8)
            for part in parts:
                selection.append(part)
        reason = choice.get('finish_reason')
        if reason is not None:
            _require(finish is None and reason in ('stop', 'tool_calls'))
            finish = reason
    raise ProviderError('Incomplete link tool stream')
