"""Cloudflare request/response adapter for a future approved cloud host.
No live transport or credentials are installed by this repository. The local server
stays loopback-only. A host integration must supply a reviewed Free-plan transport.
"""
import json
from .dialogue_ai import valid_config, validate_request, validate_lines, scene_messages

MODEL = '@cf/openai/gpt-oss-20b'
MAX_REQUEST_BYTES = 12000
MAX_RESPONSE_BYTES = 128 * 1024
MAX_OUTPUT_TOKENS = 700


def build_payload(config, request):
    if not valid_config(config):
        raise ValueError('캐릭터 설정 오류')
    request = validate_request(request)
    payload = {'model': MODEL, 'messages': scene_messages(config, request),
               'stream': False, 'max_tokens': MAX_OUTPUT_TOKENS,
               'response_format': {'type': 'json_object'}}
    if len(json.dumps(payload, ensure_ascii=False).encode('utf-8')) > MAX_REQUEST_BYTES:
        raise ValueError('클라우드 요청 크기 한도 초과. 참고 설정을 줄여 주세요.')
    return payload


def parse_completion(raw, kind):
    if type(raw) is not bytes or len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError('AI 응답 크기 오류')
    data = json.loads(raw)
    if type(data) is not dict or data.get('error'):
        raise ValueError('AI 응답 형식 오류')
    choices = data.get('choices')
    if type(choices) is not list or len(choices) != 1:
        raise ValueError('AI 응답 형식 오류')
    choice = choices[0]
    if type(choice) is not dict or choice.get('finish_reason') != 'stop':
        raise ValueError('AI 응답 미완료')
    message = choice.get('message')
    if type(message) is not dict or message.get('tool_calls') or type(message.get('content')) is not str:
        raise ValueError('AI 응답 형식 오류')
    return {'lines': validate_lines(json.loads(message['content']), kind)}


class CloudProvider:
    """An integration boundary, not an account/transport or deployment setup.

    The caller must provide a reviewed transport that enforces account eligibility,
    free-only limits and secret storage, returning response bytes. Never accept a
    transport, destination or credentials from a browser or a visitor.
    """
    def __init__(self, transport=None):
        self._transport = transport
        self.enabled = callable(transport)

    def generate(self, config, request):
        if not self.enabled:
            raise RuntimeError('클라우드 AI 미연결')
        payload = build_payload(config, request)
        # One call only. No fallback, tool execution, or retry.
        return parse_completion(self._transport(payload), request['kind'])
