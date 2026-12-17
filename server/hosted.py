"""Host-independent WSGI entry point for the existing BEI-X server.

No hosting account, deployment, external AI endpoint or credentials are configured.
The runtime intentionally requires one Linux/Unix process and durable private disk.
Use a production HTTPS WSGI gateway that provides a trustworthy scheme and peer.
"""
import hashlib
import ipaddress
import os
import re
import sqlite3
import threading
import time
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote
from email.message import Message

from .app import (Handler, Store, Error, require, dumps, MAX_BODY, ROOT,
                  WeatherCache)
from .dialogue_ai import LocalProvider

# Default closed: explicitly configured HTTPS hostname, never a request-derived host.
HOSTNAME = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
SECURITY_HEADERS = [
    ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'),
    ('Referrer-Policy', 'no-referrer'), ('X-Frame-Options', 'DENY'),
    ('Strict-Transport-Security', 'max-age=31536000'),
    ('Content-Security-Policy', "default-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"),
]


class HostedStore(Store):
    """Keep a separate, private persistent rate ledger.

    Scoped limits survive a restart. Aggregate limits bound attacks across many
    clients; peer identifiers are hashed, and expired rows are removed on use.
    Do not trust arbitrary forwarded headers. A gateway with no reliable client
    address will share the stricter peer bucket, which is intentionally safe.
    """
    def __init__(self, data):
        super().__init__(data)
        self.rate_db = sqlite3.connect(self.path / 'rate.sqlite3', check_same_thread=False)
        self.rate_db.execute('CREATE TABLE IF NOT EXISTS hits (bucket TEXT NOT NULL, expires REAL NOT NULL)')
        self.rate_db.execute('CREATE INDEX IF NOT EXISTS hits_bucket ON hits(bucket,expires)')
        self.rate_db.commit()

    def throttle(self, key, n, seconds):
        category, peer = key
        peer_hash = hashlib.sha256(str(peer).encode()).hexdigest()
        bucket = category + ':' + peer_hash
        aggregate = category + ':all'
        now = time.time()
        with self.lock, self.rate_db:
            self.rate_db.execute('DELETE FROM hits WHERE expires<=?', (now,))
            count = lambda label: self.rate_db.execute(
                'SELECT COUNT(*) FROM hits WHERE bucket=?', (label,)).fetchone()[0]
            require(count(bucket) < n and count(aggregate) < n * 10,
                    '요청이 너무 많습니다. 잠시 후 다시 시도하세요.', 429)
            self.rate_db.executemany('INSERT INTO hits VALUES(?,?)',
                                     [(bucket, now + seconds), (aggregate, now + seconds)])


class WSGIHandler(Handler):
    """Reuse every existing validation/authorization route without a listening socket."""
    def __init__(self, server, environ):
        self.server = server
        self.headers = Message()
        self.headers['Host'] = environ.get('HTTP_HOST', '')
        for name in ('CONTENT_TYPE', 'CONTENT_LENGTH', 'HTTP_ORIGIN',
                     'HTTP_COOKIE', 'HTTP_X_BEIX_REQUEST', 'HTTP_RANGE'):
            if name in environ:
                self.headers[name.removeprefix('HTTP_').replace('_', '-')] = str(environ[name])
        self.path = quote(environ.get('PATH_INFO', '/'), safe='/')
        if environ.get('QUERY_STRING'):
            self.path += '?' + environ['QUERY_STRING']
        self.rfile = environ['wsgi.input']
        try:
            peer = str(ipaddress.ip_address(environ.get('REMOTE_ADDR', '')))
        except ValueError:
            peer = 'unknown'
        self.client_address = (peer, 0)
        self.result = None

    def respond(self, status, data=b'', mime='application/json; charset=utf-8',
                cookie=None, extra=None):
        if not isinstance(data, bytes):
            data = dumps(data).encode()
        self.result = response(status, data, mime, cookie, extra)

    def body(self):
        # All browser writes must come from the canonical HTTPS origin.
        require(self.headers.get('Origin') in self.server.origins, '요청 출처 오류', 403)
        return super().body()


def response(status, data, mime='application/json; charset=utf-8', cookie=None, extra=None):
    headers = [('Content-Type', mime), ('Content-Length', str(len(data))), *SECURITY_HEADERS]
    if cookie is not None:
        headers.append(('Set-Cookie', cookie + '; Secure'))
    if extra:
        headers.extend(extra.items())
    return (f'{status} {HTTPStatus(status).phrase}', headers, data)


class HostedApplication:
    def __init__(self, data, host, html):
        # Advisory lock is held for the application's entire lifetime. Multiple
        # independently running processes sharing this data directory are refused.
        import fcntl
        self.lockfile = open(data / '.hosted.lock', 'a+b')
        try:
            fcntl.flock(self.lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.lockfile.close()
            raise RuntimeError('Hosted data already in use; single process required') from None
        self.closed = False
        store = None
        try:
            store = HostedStore(data)
            if not store.db.execute('SELECT 1 FROM admin WHERE id=1').fetchone():
                raise RuntimeError('Initialize the administrator offline first')
            self.server = SimpleNamespace(
                store=store, html=html, hosts={host}, origins={'https://' + host},
                weather=WeatherCache(), ai_provider=LocalProvider(model=''),
                ai_lock=threading.Lock())
        except BaseException:
            if store is not None:
                store.rate_db.close()
                store.db.close()
            self.lockfile.close()
            raise

    def close(self):
        if not self.closed:
            self.closed = True
            self.server.store.rate_db.close()
            self.server.store.db.close()
            self.lockfile.close()

    def __call__(self, environ, start_response):
        def reject(status, message):
            return response(status, dumps({'error': message}).encode())

        method = environ.get('REQUEST_METHOD', '')
        # WSGI URL scheme must be set by the trusted HTTPS gateway. Never infer
        # it from X-Forwarded-Proto supplied by an arbitrary client.
        if self.closed:
            result = reject(503, '서버 점검 중')
        elif environ.get('wsgi.url_scheme') != 'https':
            result = reject(403, 'HTTPS 연결 필요')
        elif environ.get('HTTP_HOST') not in self.server.hosts:
            result = reject(403, '허용되지 않은 호스트')
        elif environ.get('wsgi.multiprocess'):
            result = reject(503, '단일 서버 프로세스 필요')
        elif method not in ('GET', 'POST', 'PUT'):
            result = reject(405, '지원하지 않는 요청')
        else:
            # Reject malformed/oversize bodies before acquiring the store lock.
            length = environ.get('CONTENT_LENGTH', '')
            if method != 'GET' and (not re.fullmatch(r'[0-9]{1,10}', length) or
                                    not 0 < int(length) <= MAX_BODY):
                result = reject(413, '요청 크기 초과')
            else:
                handler = WSGIHandler(self.server, environ)
                handler.handle_request(method)
                result = handler.result or reject(500, '서버 처리 실패')
        status, headers, data = result
        start_response(status, headers)
        return [data]


def create_application(data=None, hostname=None, html_path=None):
    """Factory called explicitly by a reviewed WSGI host (not at import time)."""
    host = hostname if hostname is not None else os.environ.get('BEIX_HTTPS_HOST', '')
    raw_data = data if data is not None else os.environ.get('BEIX_PERSISTENT_DATA')
    if not raw_data or not isinstance(host, str) or not HOSTNAME.fullmatch(host):
        raise ValueError('Explicit HTTPS hostname and persistent data directory required')
    target = Path(raw_data)
    if not target.is_absolute():
        raise ValueError('Persistent data directory must be absolute')
    target = target.resolve()
    if any(target == p or p in target.parents for p in (ROOT/'dist', ROOT/'prototype', ROOT/'reference')):
        raise ValueError('Data must be outside static and reference directories')
    if not (target/'site.sqlite3').is_file():
        raise ValueError('Existing initialized site database required')
    html = Path(html_path or ROOT/'dist/server.html').read_bytes()
    if not html:
        raise ValueError('Authenticated build required')
    return HostedApplication(target, host, html)
