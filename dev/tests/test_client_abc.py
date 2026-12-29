"""Tests for templates/api_client/client_abc.py (the plugin-managed API client base class every app shares).

Run from the repo root (see dev/README.md):
    uv run --with 'pytest==8.4.2' --with 'responses==0.26.3' --with 'requests==2.32.5' \
        pytest dev/tests -q
"""

from __future__ import annotations

import logging
import sys
from email.utils import format_datetime
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import requests
import responses

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'templates' / 'api_client'))
import client_abc  # noqa: E402
from client_abc import (  # noqa: E402
    ApiKeyHeader,
    ApiKeyQuery,
    AuthError,
    Basic,
    Bearer,
    RequestError,
    EntitlementError,
    NotFoundError,
    OAuth2ClientCredentials,
    RateLimitError,
    ResponseError,
    ClientABC,
    ApiResponse,
    ServerError,
    TransportError,
)

BASE = 'https://api.vendor.test/v1'
KEY = 'sk-secret-key-123456'


class Vendor(ClientABC):
    """A minimal app API client."""

    vendor = 'Vendor'

    def thing(self, thing_id: str) -> dict:
        return self.request('GET', f'/things/{thing_id}', what='the thing').json()


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def client(sleeps: list[float]) -> Vendor:
    return Vendor(BASE, ApiKeyHeader('x-apikey', KEY), sleep=sleeps.append)


@pytest.fixture
def api():
    with responses.RequestsMock() as mock:
        yield mock


# --- basics ----------------------------------------------------------------------------------


def test_success_applies_auth_header_and_joins_base_url(client, api):
    api.get(f'{BASE}/things/1', json={'id': 1})
    assert client.thing('1') == {'id': 1}
    assert api.calls[0].request.headers['x-apikey'] == KEY
    assert api.calls[0].request.headers['Accept'] == 'application/json'


def test_absolute_url_passes_through(client, api):
    api.get('https://other.test/x', json={})
    client.request('GET', 'https://other.test/x', what='x')
    assert api.calls[0].request.url == 'https://other.test/x'


def test_query_key_is_sent_and_never_shown(sleeps, api, caplog):
    client = Vendor(BASE, ApiKeyQuery('apikey', KEY), sleep=sleeps.append)
    api.get(f'{BASE}/things/2', status=400, json={'message': f'bad key {KEY}'})
    with caplog.at_level(logging.DEBUG), pytest.raises(RequestError) as info:
        client.thing('2')
    assert f'apikey={KEY}' in api.calls[0].request.url
    assert KEY not in info.value.message
    assert KEY not in caplog.text
    assert '***' in info.value.message


def test_bearer_and_basic_headers():
    headers: dict = {}
    Bearer('tok-abcdef').apply(headers, {})
    assert headers['Authorization'] == 'Bearer tok-abcdef'
    Basic('user', 'pass-word').apply(headers, {})
    assert headers['Authorization'] == 'Basic dXNlcjpwYXNzLXdvcmQ='


# --- error mapping ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ('status', 'kind'),
    [
        (401, AuthError),
        (403, EntitlementError),
        (404, NotFoundError),
        (400, RequestError),
        (422, RequestError),
    ],
)
def test_status_maps_to_error_type(client, api, status, kind):
    api.get(f'{BASE}/things/3', status=status, json={'error': {'code': 'E1', 'message': 'nope'}})
    with pytest.raises(kind) as info:
        client.thing('3')
    assert info.value.status_code == status
    assert 'when requesting the thing' in info.value.message
    assert 'E1: nope' in info.value.message
    assert len(api.calls) == 1  # 4xx (other than 429) is never retried


def test_allowed_status_is_returned(client, api):
    api.get(f'{BASE}/things/4', status=404, json={})
    response = client.request('GET', '/things/4', what='the thing', allow=(404,))
    assert response.status == 404


def test_error_detail_shapes(client):
    def detail(body: bytes) -> str:
        return client.error_detail(ApiResponse(400, body=body))

    assert detail(b'{"detail": [{"msg": "a"}, {"msg": "b"}]}') == ''  # list of dicts w/o keys
    assert detail(b'{"errors": ["x", "y"]}') == 'x; y'
    assert detail(b'{"error_description": "expired"}') == 'expired'
    assert detail(b'plain text   body') == 'plain text body'


def test_messages_fit_the_exit_budget(client, api):
    api.get(f'{BASE}/things/5', status=400, json={'message': 'x' * 1000})
    with pytest.raises(RequestError) as info:
        client.thing('5')
    assert len(info.value.message) <= client.exit_message_limit
    assert info.value.message.endswith('...')


def test_non_json_body_is_a_response_error(client, api):
    api.get(f'{BASE}/things/6', body='<html>')
    response = client.request('GET', '/things/6', what='the thing')
    with pytest.raises(ResponseError):
        client.json_of(response, 'the thing')


# --- retries -------------------------------------------------------------------------------------


def test_429_retry_after_seconds_then_success(client, api, sleeps):
    api.get(f'{BASE}/things/7', status=429, headers={'Retry-After': '7'})
    api.get(f'{BASE}/things/7', json={'ok': True})
    assert client.thing('7') == {'ok': True}
    assert sleeps == [7.0]


def test_429_retry_after_http_date_is_capped(client, api, sleeps):
    later = format_datetime(datetime.now(UTC) + timedelta(hours=2), usegmt=True)
    api.get(f'{BASE}/things/8', status=429, headers={'Retry-After': later})
    api.get(f'{BASE}/things/8', json={})
    client.thing('8')
    assert sleeps == [client.retry_after_max]


def test_5xx_backoff_then_server_error(client, api, sleeps):
    for _ in range(4):
        api.get(f'{BASE}/things/9', status=503, json={'message': 'busy'})
    with pytest.raises(ServerError) as info:
        client.thing('9')
    assert sleeps == [1.0, 2.0, 4.0]
    assert 'after 4 attempts' in info.value.message
    assert len(api.calls) == 4


def test_429_exhausted_is_rate_limit_error_and_hook_runs(sleeps, api):
    seen = []

    class Hooked(Vendor):
        def on_rate_limit(self, what, response):
            seen.append((what, response.status))

    client = Hooked(BASE, ApiKeyHeader('x-apikey', KEY), sleep=sleeps.append)
    for _ in range(4):
        api.get(f'{BASE}/things/10', status=429)
    with pytest.raises(RateLimitError):
        client.thing('10')
    assert len(seen) == 4


def test_connection_errors_retry_then_transport_error(client, api, sleeps):
    for _ in range(4):
        api.get(f'{BASE}/things/11', body=requests.exceptions.ConnectionError('refused'))
    with pytest.raises(TransportError) as info:
        client.thing('11')
    assert len(sleeps) == 3
    assert 'Could not reach Vendor' in info.value.message


def test_ssl_errors_are_not_retried(client, api, sleeps):
    api.get(f'{BASE}/things/12', body=requests.exceptions.SSLError('bad cert'))
    with pytest.raises(TransportError):
        client.thing('12')
    assert sleeps == []


def test_library_owned_retries_are_not_repeated(sleeps, api):
    class LibraryRetries(Vendor):
        retry_owner = 'library'

    client = LibraryRetries(BASE, sleep=sleeps.append)
    api.get(f'{BASE}/things/13', status=503)
    with pytest.raises(ServerError):
        client.thing('13')
    assert sleeps == []
    assert len(api.calls) == 1


def test_session_retries_are_turned_off():
    session = requests.Session()
    Vendor(BASE, session=session)
    assert all(adapter.max_retries.total == 0 for adapter in session.adapters.values())


def test_tcex_external_session_gets_tc_is_retry(api):
    class FakeExternal(requests.Session):
        too_many_requests_handler = None
        seen: dict = {}

        def request(self, method, url, **kwargs):
            FakeExternal.seen['tc_is_retry'] = kwargs.pop('tc_is_retry', None)
            return super().request(method, url, **kwargs)

    api.get(f'{BASE}/things/14', json={})
    Vendor(BASE, session=FakeExternal()).thing('14')
    assert FakeExternal.seen['tc_is_retry'] is True


# --- token auth -------------------------------------------------------------------------------------


def test_oauth2_fetches_once_refreshes_on_401_and_masks(sleeps, api, caplog):
    auth = OAuth2ClientCredentials(f'{BASE}/oauth/token', 'client', 'client-secret-xyz')
    client = Vendor(BASE, auth, sleep=sleeps.append)
    api.post(f'{BASE}/oauth/token', json={'access_token': 'token-one-aaaa', 'expires_in': 3600})
    api.get(f'{BASE}/things/15', json={'n': 1})
    api.get(f'{BASE}/things/15', status=401)
    api.post(f'{BASE}/oauth/token', json={'access_token': 'token-two-bbbb', 'expires_in': 3600})
    api.get(f'{BASE}/things/15', json={'n': 2})
    assert client.thing('15') == {'n': 1}
    with caplog.at_level(logging.DEBUG):
        assert client.thing('15') == {'n': 2}
    token_calls = [c for c in api.calls if c.request.url.endswith('/oauth/token')]
    assert len(token_calls) == 2
    assert api.calls[-1].request.headers['Authorization'] == 'Bearer token-two-bbbb'
    assert 'Basic ' in token_calls[0].request.headers['Authorization']
    assert 'token-two-bbbb' not in caplog.text
    assert client.redact('x token-one-aaaa client-secret-xyz') == 'x *** ***'


def test_oauth2_second_401_is_auth_error(sleeps, api):
    auth = OAuth2ClientCredentials(f'{BASE}/oauth/token', 'client', 'client-secret-xyz')
    client = Vendor(BASE, auth, sleep=sleeps.append)
    api.post(f'{BASE}/oauth/token', json={'access_token': 'token-aaaa'})
    api.get(f'{BASE}/things/16', status=401)
    api.post(f'{BASE}/oauth/token', json={'access_token': 'token-bbbb'})
    api.get(f'{BASE}/things/16', status=401)
    with pytest.raises(AuthError):
        client.thing('16')


def test_oauth2_missing_token_is_response_error(api):
    client = Vendor(BASE, OAuth2ClientCredentials(f'{BASE}/oauth/token', 'c', 'secret-value'))
    api.post(f'{BASE}/oauth/token', json={'nope': 1})
    with pytest.raises(ResponseError):
        client.thing('17')


# --- library transport (_send override) ------------------------------------------------------------


def test_send_override_gets_the_standard_behavior(sleeps):
    replies = [ApiResponse(500, body=b'{}'), ApiResponse(200, body=b'{"via": "library"}')]

    class LibraryClient(Vendor):
        def _send(self, method, url, **kwargs):
            return replies.pop(0)

    assert LibraryClient(BASE, sleep=sleeps.append).thing('18') == {'via': 'library'}
    assert sleeps == [1.0]


# --- pagination ------------------------------------------------------------------------------------


def test_next_link_pages_with_max_results(client, api):
    api.get(f'{BASE}/list', json={'data': [1, 2], 'links': {'next': f'{BASE}/list?c=2'}})
    api.get(f'{BASE}/list?c=2', json={'data': [3, 4], 'links': {'next': f'{BASE}/list?c=3'}})
    items = list(
        client.items(
            client.paginate_next_link('/list', what='list', items_key='data', max_results=3)
        )
    )
    assert items == [1, 2, 3]
    assert len(api.calls) == 2


def test_cursor_pages_until_empty(client, api):
    api.get(f'{BASE}/stream', json={'items': [1], 'cursor_next': 'c2'})
    api.get(f'{BASE}/stream', json={'items': [2], 'cursor_next': 'c3'})
    api.get(f'{BASE}/stream', json={'items': [], 'cursor_next': 'c4'})
    pages = list(
        client.paginate_cursor(
            '/stream',
            what='stream',
            items_key='items',
            cursor_key='cursor_next',
            cursor_param='cursor',
        )
    )
    assert [p.items for p in pages] == [[1], [2], []]
    assert 'cursor=c2' in api.calls[1].request.url
    assert pages[-1].next is None


def test_offset_pages_stop_on_short_page(client, api):
    api.get(f'{BASE}/rows', json={'rows': [1, 2]})
    api.get(f'{BASE}/rows', json={'rows': [3]})
    items = list(
        client.items(client.paginate_offset('/rows', what='rows', items_key='rows', page_size=2))
    )
    assert items == [1, 2, 3]
    assert 'offset=2' in api.calls[1].request.url


def test_version_constant():
    assert client_abc.CLIENT_ABC_VERSION.count('.') == 2
