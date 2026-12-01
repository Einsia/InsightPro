"""Per-run host-side web proxy for the Astra S11 ONLINE group (2026-11-27).

The sandbox keeps --unshare-net; its only way out to the web is /run/gate/web.sock (forwarded to 127.0.0.1:3128 inside,
HTTPS_PROXY points there). This server, one per run, listens on that unix socket and:
  - HTTPS: answers CONNECT host:443 by opening a direct TCP connection and relaying bytes (TLS stays end-to-end);
  - plain HTTP: forwards absolute-URI requests to host:80 with Connection: close;
  - denies the model relays (an agent must never reach a model API directly), private/loopback addresses and other ports;
  - spaces new connections per host ACROSS ALL RUNS (flock'd timestamp files) because arXiv / OpenAlex / Semantic Scholar
    rate-limit by IP and every run shares this machine's IP (arXiv asks for >= 3 s between API calls);
  - logs each tunnel to <run>/gate/egress.log in the native gate format ({t, agent, method, target, allowed[, error]}),
    which the unchanged native validation reads ("No observed public HTTPS access").
"""
from __future__ import annotations

import fcntl
import ipaddress
import json
import os
import socket
import socketserver
import threading
import time
from pathlib import Path

def _model_endpoint_hosts():
    """Hosts of the configured model endpoints: agents in the sandbox must not call the model API directly."""
    from urllib.parse import urlsplit
    hosts = (urlsplit(os.environ.get(k, '')).hostname for k in ('OPENAI_BASE_URL', 'ANTHROPIC_BASE_URL', 'INSIGHTPRO_GENERATION_BASE_URL'))
    return tuple(sorted({h.lower() for h in hosts if h}))


DENY_SUBSTRINGS = ('sub2api', 'openai.com', 'anthropic.com') + _model_endpoint_hosts()
SPACING = {'export.arxiv.org': 3.5, 'arxiv.org': 2.0, 'api.openalex.org': 0.25, 'api.semanticscholar.org': 1.2,
           'api.crossref.org': 0.2, 'api.datacite.org': 0.2}   # 11-27 12:0x: arXiv 3.2 -> 3.5 s, arxiv.org pages 1.0 -> 2.0 s
MAX_QUEUE_S = 40.0   # web_search.py gives each request 60 s: a slot reserved further out would time out on the client side
RATE_DIR = Path('/tmp/astra-s11-web-ratelimit-20261127')


def reserve(host):
    """Reserve the next free slot for host across ALL runs (flock held only for the bookkeeping, never while waiting).
    Returns seconds to wait, or None when the queue is longer than MAX_QUEUE_S (caller answers 503 at once).
    11-27 12:0x: the old wait_turn slept while holding the lock, so queued requests piled up invisibly and a request whose client
    had already given up (60 s timeout) still consumed a slot -> at 36 runs the arXiv queue collapsed (94% of searches lost)."""
    gap = SPACING.get(host)
    if not gap:
        return 0.0
    RATE_DIR.mkdir(mode=0o700, exist_ok=True)
    with open(RATE_DIR / (host + '.next'), 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try: nxt = float(f.read().strip() or 0)
        except ValueError: nxt = 0.0
        now = time.time(); slot = max(now, nxt)
        if slot - now > MAX_QUEUE_S:
            return None
        f.seek(0); f.truncate(); f.write('%.3f' % (slot + gap)); f.flush()
    return slot - now


def client_gone(c):
    """True when the client already closed its side (e.g. gave up after its timeout)."""
    try:
        c.setblocking(False)
        try: return c.recv(1, socket.MSG_PEEK) == b''
        except (BlockingIOError, InterruptedError): return False
    except OSError:
        return True
    finally:
        try: c.setblocking(True)
        except OSError: pass


QUEUE_FULL = b'HTTP/1.1 503 Service Unavailable\r\nRetry-After: 30\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'


RELAY_HOST = 'openalex.relay'                        # web_search.py inside the sandbox: IDEAX_OPENALEX_BASE=http://openalex.relay
OPENALEX_KEY_FILES = [Path('/home/liuhanzuo/.config/insightpro-vllm/openalex-api-key'),     # user 2026-11-27 (two keys, "both can be used");
                      Path('/home/liuhanzuo/.config/insightpro-vllm/openalex-api-key-2')]   # never logged or forwarded inward
BUDGET_FILE = RATE_DIR / 'openalex_budget.json'


def openalex_relay(c, target, note):
    """GET http://openalex.relay/<path>?<query> -> https://api.openalex.org/<path>?<query>&api_key=<key>. The reply body and
    status go back unchanged; the key exists only in this host process. Logged without the key or the query."""
    import urllib.error, urllib.parse, urllib.request
    sp = urllib.parse.urlsplit(target)
    q = urllib.parse.parse_qsl(sp.query, keep_blank_values=True)
    q = [(k, v) for k, v in q if k not in ('api_key', 'mailto')]
    try: budget = json.loads(BUDGET_FILE.read_text())
    except (OSError, ValueError): budget = {}
    keys = [i for i in range(len(OPENALEX_KEY_FILES)) if OPENALEX_KEY_FILES[i].exists()]
    keys.sort(key=lambda i: -float((budget.get(str(i)) or {}).get('remaining_usd') or 1))   # most budget left first
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    waited = 0.0
    for n, i in enumerate(keys):                     # a 429 (budget used up on that key) -> the next key
        url = 'https://api.openalex.org' + (sp.path or '/') + '?' + urllib.parse.urlencode(q + [('api_key', OPENALEX_KEY_FILES[i].read_text().strip())])
        w = reserve('api.openalex.org')
        if w is None:
            note(method='GET', target='api.openalex.org:443', allowed=True, via='host_openalex_relay', path=sp.path, error='queue_full')
            return c.sendall(QUEUE_FULL)
        time.sleep(w); waited += w
        try:
            r = opener.open(urllib.request.Request(url, headers={'User-Agent': 'IdeaX-research/1.0 (source verification)'}), timeout=60)
            status, headers, body = r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            status, headers, body = e.code, e.headers, e.read()
        except Exception as exc:
            note(method='GET', target='api.openalex.org:443', allowed=True, via='host_openalex_relay', path=sp.path, key_index=i,
                 error='%s: %s' % (type(exc).__name__, str(exc)[:120]), waited_s=round(waited, 2))
            return c.sendall(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        remaining = headers.get('x-ratelimit-remaining-usd')
        budget[str(i)] = {'at': time.strftime('%F %T'), 'status': status, 'remaining_usd': remaining if remaining is not None else (0 if status == 429 else None),
                          'reset_seconds': headers.get('x-ratelimit-reset')}
        if status != 429 or n == len(keys) - 1: break
    note(method='GET', target='api.openalex.org:443', allowed=True, via='host_openalex_relay', path=sp.path, status=status,
         key_index=i, remaining_usd=remaining, waited_s=round(waited, 2))
    try:
        RATE_DIR.mkdir(mode=0o700, exist_ok=True)
        tmp = BUDGET_FILE.with_suffix('.tmp%d' % threading.get_ident())
        tmp.write_text(json.dumps(budget)); tmp.replace(BUDGET_FILE)
    except OSError:
        pass
    reason = {200: 'OK', 404: 'Not Found', 429: 'Too Many Requests'}.get(status, 'Status')
    c.sendall(('HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n'
               % (status, reason, headers.get('Content-Type', 'application/json'), len(body))).encode() + body)


def public(host):
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return True                                   # let the connect fail and be logged
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            return False
    return True


def relay(a, b):
    def pump(src, dst):
        try:
            while True:
                data = src.recv(65536)
                if not data: break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            for s in (src, dst):
                try: s.shutdown(socket.SHUT_RDWR)
                except OSError: pass
    t = threading.Thread(target=pump, args=(b, a), daemon=True); t.start()
    pump(a, b); t.join(timeout=3600)


def serve(socket_path, egress_log, agent='single_agent'):
    lock = threading.Lock()
    Path(egress_log).parent.mkdir(parents=True, exist_ok=True)

    def note(**row):
        row = {'t': time.strftime('%F %T'), 'agent': agent, **row}
        with lock, open(egress_log, 'a') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            c = self.request; c.settimeout(120)
            head = b''
            try:
                while b'\r\n\r\n' not in head and len(head) < 65536:
                    chunk = c.recv(4096)
                    if not chunk: return
                    head += chunk
            except OSError:
                return
            line = head.split(b'\r\n', 1)[0].decode('latin-1')
            parts = line.split()
            if len(parts) < 3: return c.sendall(b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n')
            method, target = parts[0].upper(), parts[1]
            if method == 'CONNECT':
                host, _, port = target.rpartition(':'); port = int(port or 443)
            else:
                from urllib.parse import urlsplit
                u = urlsplit(target); host, port = (u.hostname or ''), (u.port or 80)
                target = '%s:%d' % (host, port)
            h = host.lower().rstrip('.')
            if method == 'GET' and h == RELAY_HOST:
                return openalex_relay(c, parts[1], note)
            why = ('model relay host' if any(x in h for x in DENY_SUBSTRINGS) else
                   'port not allowed' if port not in (443, 80) else
                   'private or loopback address' if not public(h) else None)
            if why:
                note(method=method, target=target, allowed=False, why=why)
                return c.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            w = reserve(h)
            if w is None:
                note(method=method, target=target, allowed=True, error='queue_full: more than %ds of queued requests for %s' % (MAX_QUEUE_S, h))
                return c.sendall(QUEUE_FULL)
            if w: time.sleep(w)
            waited = round(w, 2)
            if client_gone(c):
                note(method=method, target=target, allowed=True, error='client gave up while queued', waited_s=waited)
                return
            try:
                u = socket.create_connection((h, port), timeout=30); u.settimeout(300)
            except OSError as exc:
                note(method=method, target=target, allowed=True, error='%s: %s' % (type(exc).__name__, exc), waited_s=waited)
                return c.sendall(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            note(method=method, target=target, allowed=True, waited_s=waited)
            c.settimeout(300)
            if method == 'CONNECT':
                c.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                rest = head.split(b'\r\n\r\n', 1)[1]
                if rest: u.sendall(rest)
            else:
                from urllib.parse import urlsplit
                sp = urlsplit(parts[1]); path = (sp.path or '/') + ('?' + sp.query if sp.query else '')
                hdr, body = head.split(b'\r\n\r\n', 1)
                lines = [l for l in hdr.split(b'\r\n')[1:] if not l.lower().startswith((b'proxy-', b'connection:'))]
                u.sendall(('%s %s %s\r\n' % (method, path, parts[2])).encode() + b'\r\n'.join(lines) + b'\r\nConnection: close\r\n\r\n' + body)
            relay(c, u)

    class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True

    socket_path = Path(socket_path)
    if socket_path.exists(): socket_path.unlink()
    server = Server(str(socket_path), Handler)
    os.chmod(socket_path, 0o777)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
