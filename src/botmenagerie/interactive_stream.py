"""Bounded decoder for ordinary interactive SSE. Link selection has its own protocol."""
from __future__ import annotations

import json
import re

from .local_tools import parse_args
from .providers import ProviderError, no_tool_calls
from .request_safety import check_access

MAX_TOTAL = 16_000_000
MAX_EVENTS = 50_000
MAX_FRAGMENTS = 8


def _require(ok):
    if not ok:
        raise ProviderError('Malformed interactive stream')


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        _require(key not in obj)
        obj[key] = value
    return obj


def _nonfinite(_):
    raise ValueError


def _event(raw):
    try:
        event = json.loads(raw, object_pairs_hook=_unique, parse_constant=_nonfinite)
    except (ValueError, RecursionError):
        raise ProviderError('Malformed interactive stream') from None
    _require(no_tool_calls(event) and event.get('error') is None)
    _require(event.get('usage') is None or isinstance(event['usage'], dict))
    return event


def _append(calls, part, allowed, limit):
    _require(isinstance(part, dict) and set(part) <= {'index', 'type', 'id', 'function'})
    index = part.get('index')
    _require(type(index) is int and 0 <= index < limit and part.get('type', 'function') == 'function')
    fn = part.get('function')
    _require(isinstance(fn, dict) and set(fn) <= {'name', 'arguments'})
    if index not in calls:
        name, ident = fn.get('name'), part.get('id')
        _require(isinstance(name, str) and len(name) <= 64 and name in allowed)
        _require(isinstance(ident, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,256}', ident))
        _require(part.get('type') == 'function' and not any(c['id'] == ident for c in calls.values()))
        calls[index] = dict(id=ident, type='function', function=dict(name=name, arguments=''))
    else:
        _require('id' not in part and 'name' not in fn and 'arguments' in fn)
    args = fn.get('arguments', '')
    target = calls[index]['function']
    _require(isinstance(args, str) and len(target['arguments']) + len(args) <= 4000)
    target['arguments'] += args


def _validate(calls):
    """Check every call before executing even the first local tool."""
    _require(set(calls) == set(range(len(calls))))
    ordered = [calls[i] for i in range(len(calls))]
    searches = 0
    for call in ordered:
        fn = call['function']
        try:
            args = parse_args(fn['arguments'])
        except ValueError:
            raise ProviderError('Invalid or unauthorized tool request') from None
        if fn['name'] == 'calculator':
            _require(set(args) == {'expression'} and isinstance(args['expression'], str)
                     and 1 <= len(args['expression']) <= 256)
        else:
            _require(fn['name'] in ('current_time', 'web_search') and not args)
            searches += fn['name'] == 'web_search'
    _require(searches <= 1)
    return ordered


async def read_interactive_stream(lines, available, *, call_limit, preview_limit, progress):
    allowed = {tool['function']['name'] for tool in available}
    parts, calls, usage = [], {}, {}
    finish, done = None, False
    total = events = length = 0
    preview = ''
    async for line in lines:
        check_access()
        _require(isinstance(line, str) and len(line) <= 1_000_005)
        total += len(line) + 1
        _require(total <= MAX_TOTAL)
        if not line or line.startswith(':'):
            continue
        _require(not done and line.startswith('data:'))
        raw = line[5:].strip()
        if raw == '[DONE]':
            done = True
            continue
        events += 1
        _require(events <= MAX_EVENTS and len(raw) <= 1_000_000)
        event = _event(raw)
        if isinstance(event.get('usage'), dict):
            usage = event['usage']
        choices = event.get('choices', [])
        _require(isinstance(choices, list) and len(choices) <= 1)
        if not choices:
            _require(isinstance(event.get('usage'), dict))
            continue
        choice = choices[0]
        _require(finish is None and isinstance(choice, dict) and choice.get('message') is None
                 and 'tool_calls' not in choice and 'function_call' not in choice)
        _require(type(choice.get('index', 0)) is int and choice.get('index', 0) == 0)
        delta = choice.get('delta', {})
        _require(isinstance(delta, dict) and delta.get('role', 'assistant') == 'assistant'
                 and delta.get('function_call') is None and not delta.get('refusal'))
        reason = choice.get('finish_reason')
        _require(reason in (None, 'stop', 'length', 'tool_calls'))
        finish = reason
        if 'tool_calls' in delta:
            fragments = delta['tool_calls']
            _require(allowed and isinstance(fragments, list) and 1 <= len(fragments) <= MAX_FRAGMENTS)
            for part in fragments:
                _append(calls, part, allowed, call_limit)
        content = delta.get('content')
        if content is not None:
            _require(isinstance(content, str))
            length += len(content)
            _require(length <= 500_000)
            parts.append(content)
            if progress is not None and not calls and content and preview_limit == 0:
                # The operator requested a status, without any model text.
                await progress('')
                check_access()
                progress = None
            elif progress is not None and not calls and content and len(preview) < preview_limit:
                preview = (preview + content)[:preview_limit]
                if preview.strip() and not preview.lstrip().startswith(('{', '[', '~~~', '```')):
                    await progress(preview)
                    check_access()
    check_access()
    if not done or finish is None:
        raise ProviderError('Incomplete interactive stream')
    if calls:
        # Some ordinary chat streams mark complete functions with stop. Tool
        # names, argument shapes and IDs still have to pass every check.
        _require(finish in ('tool_calls', 'stop'))
    else:
        _require(finish != 'tool_calls')
    return ''.join(parts), _validate(calls), finish, usage
