"""Host-side API gate: the agent's only egress, listening on unix sockets.

The agent's namespace has no network; the uds_bridge.py inside it forwards 127.0.0.1:<port> to here. The agent sees
  ANTHROPIC_BASE_URL=http://127.0.0.1:<port>   ANTHROPIC_AUTH_TOKEN=<fake value>   HTTPS_PROXY=http://127.0.0.1:<port>
Therefore:
  * POST /v1/messages...  -> inspect the request body, swap in the real credentials, forward through the upstream
      proxy to the API relay, and stream the response back unchanged.
      Any request body carrying server-side tools (a type that is not a plain function tool, e.g. web_search /
      web_fetch / code_execution) or mcp_servers / container gets a 403: these would let the model go online
      on the agent's behalf
  * CONNECT to any target -> 403 (agents may not open tunnels; every attempt to go online is logged)
  * any other path        -> 403
Prediction rounds (--allow-web, idea_run --mode predict) open network access: server-side web_search / web_fetch
tools are forwarded, and CONNECT opens a tunnel through the upstream proxy (WebFetch and curl https both go this way),
with every target logged; tunnels that connect directly to the API relay are still rejected, so that an agent cannot
bypass the gate and swap credentials.
  * GET /v1/models, POST /v1/responses... (codex, OpenAI-compatible) -> use the credentials and provider configured by
      the entry point; among request-body tools only function-type tools (function / custom / local_shell) pass,
      web_search passes only with --allow-web; codex's standalone search endpoint /v1/alpha/search also passes only
      with --allow-web.
      With INSIGHTPRO_CODEX_ATOMIC_RESPONSES=1, streaming Responses requests without mutable session state and without
      server-side tools are buffered until response.completed and a complete HTTP body before any model output is
      delivered. A failed response that was not yet delivered is retried as the identical request at most four times,
      without changing model, effort or research session; nothing is retried once delivery has started. Other requests
      are forwarded normally.
The real credentials exist only in this process, read by the credential loader the entry point specifies; the
namespace never has them.
The GPT entry point uses the explicitly configured sbtunnel and never switches provider automatically.

  python3 api_gate.py --log <path> --sock name=path [name=path ...]
"""
import argparse, asyncio, hashlib, json, os, re, ssl, sys, time, uuid, ipaddress
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from quota import async_slot

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from isolate import api_env, sub2api_env, upstream_proxy            # noqa: E402

ALLOW_PATH = re.compile(r'^/v1/messages(/count_tokens)?(\?.*)?$')
OPENAI_PATH = re.compile(r'^/v1/(responses|models)(/[^?\s]*)?(\?.*)?$')
OPENAI_SEARCH = re.compile(r'^/v1/alpha/search(\?.*)?$')      # codex's standalone web search (supports_standalone_web_search)
OPENAI_TOOLS = {'function', 'custom', 'local_shell'}       # tools executed client-side; all other types run server-side (web access, code execution, etc.)
DROP_HEADERS = {'host', 'authorization', 'x-api-key', 'proxy-authorization', 'proxy-connection',
                'connection', 'keep-alive', 'transfer-encoding', 'content-length', 'te', 'upgrade',
                'accept-encoding'}          # no compression: the gate must read SSE events (see relay_sse)
# The relay cuts off streams whose thinking phase runs too long (about 3 minutes): the stream dies before text/tool
# calls begin, and the client can only report "Connection lost mid-response". The gate buffers thinking events first;
# if upstream disconnects before the text starts, it resends with effort lowered by one level, so the client still
# sees one complete response. At most RETRIES resends.
RETRIES = 2
# The relay is temporarily unavailable (account pool exhausted / concurrency limit exceeded): the gate holds the reply
# back from the agent and resends after a pause, holding for at most HOLD_SECS seconds (below the CLI's 10-minute
# per-request timeout); if it still fails, the error is passed to the CLI, which retries on its own
TRANSIENT = re.compile(r'no available accounts|too many pending|insufficient (account )?balance', re.I)
HOLD_SECS, HOLD_STEP = 480, 45
EFFORT_DOWN = {'max': 'xhigh', 'xhigh': 'high', 'high': 'medium', 'medium': 'low'}


WEB_TOOLS = re.compile(r'^web_(search|fetch)_')


def host_excluded(host, denied_hosts):
    name=host.lower().rstrip('.').strip('[]')
    if any(name==d or name.endswith('.'+d) for d in denied_hosts):return True
    if denied_hosts:
        # Direct IP tunnels could bypass the Web-only hostname exclusion.
        try:ipaddress.ip_address(name);return True
        except ValueError:pass
    return False


def forbidden(body, allow_web=False):
    """Anything in the request body that would let the model go online. Return the reason or None. Prediction rounds allow web_search / web_fetch; other server-side tools are still rejected."""
    try:
        d = json.loads(body or b'{}')
    except Exception:
        return 'request body is not JSON'
    if d.get('mcp_servers'):
        return 'mcp_servers'
    if d.get('container'):
        return 'container'
    for t in d.get('tools') or []:
        typ = t.get('type')
        if typ not in (None, 'custom') and not (allow_web and WEB_TOOLS.match(typ or '')):
            return f'server-side tool {typ}'
    return None


def forbidden_openai(body, allow_web=False):
    """Tools in an OpenAI responses request body that would make the server go online or execute code on the agent's behalf."""
    if not body:
        return None
    try:
        d = json.loads(body)
    except Exception:
        return 'request body is not JSON'
    for t in d.get('tools') or []:
        typ = t.get('type') or ''
        if typ in OPENAI_TOOLS or (allow_web and typ.startswith('web_search')):
            continue
        return f'server-side tool {typ}'
    return None


async def read_body(reader, headers):
    if 'chunked' in headers.get('transfer-encoding', '').lower():
        out = b''
        while True:
            size = int((await reader.readline()).split(b';')[0].strip() or b'0', 16)
            if size == 0:
                await reader.readline()
                return out
            out += await reader.readexactly(size)
            await reader.readline()
    n = int(headers.get('content-length') or 0)
    return await reader.readexactly(n) if n else b''


async def body_chunks(reader, headers):
    """Decoded bytes of the response body (handles chunked; otherwise reads to EOF)."""
    if 'chunked' in headers.get('transfer-encoding', '').lower():
        while True:
            line = await reader.readline()
            if not line:
                return
            size = int(line.split(b';')[0].strip() or b'0', 16)
            if size == 0:
                return
            yield await reader.readexactly(size)
            await reader.readline()
    else:
        while True:
            b = await reader.read(65536)
            if not b:
                return
            yield b


def lower_effort(body, step):
    """Lower the request's effort by `step` levels (a missing effort counts as high). Only output_config.effort changes; no other field is touched."""
    d = json.loads(body)
    oc = dict(d.get('output_config') or {})
    e = oc.get('effort') or 'high'
    for _ in range(step):
        e = EFFORT_DOWN.get(e, e)
    oc['effort'] = e
    d['output_config'] = oc
    return json.dumps(d, ensure_ascii=False).encode(), e


def sse_event(block):
    """(event name, content block type) -- data is parsed only for content_block_start."""
    ev, ctype = None, None
    for ln in block.split(b'\n'):
        if ln.startswith(b'event:'):
            ev = ln[6:].strip().decode('latin-1')
        elif ln.startswith(b'data:') and ev == 'content_block_start':
            try:
                ctype = json.loads(ln[5:])['content_block']['type']
            except Exception:
                pass
    return ev, ctype


async def pipe(r, w):
    try:
        while True:
            b = await r.read(65536)
            if not b:
                break
            w.write(b)
            await w.drain()
    except Exception:
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--log', required=True)
    ap.add_argument('--sock', nargs='+', required=True, help='name=path, one per agent')
    ap.add_argument('--allow-web', action='store_true', help='prediction round: allow web search and https tunnels')
    a = ap.parse_args()
    env = api_env()
    m = re.match(r'https://([^/:]+)(?::(\d+))?', env['ANTHROPIC_BASE_URL'])
    host, port = m.group(1), int(m.group(2) or 443)
    auth = env.get('ANTHROPIC_AUTH_TOKEN')
    key = env.get('ANTHROPIC_API_KEY')
    up = upstream_proxy()
    up = (up.rsplit(':', 1)[0], int(up.rsplit(':', 1)[1])) if up else None
    s2a = sub2api_env()
    m = re.match(r'https://([^/:]+)(?::(\d+))?', s2a.get('SUB2API_BASE_URL', ''))
    o_host, o_port, o_key = (m.group(1), int(m.group(2) or 443), s2a.get('SUB2API_API_KEY')) if m else (None, None, None)
    tls = ssl.create_default_context()
    log = open(a.log, 'a')

    def note(**kw):
        log.write(json.dumps({'t': time.strftime('%F %T'), **kw}, ensure_ascii=False) + '\n')
        log.flush()

    note(event='provider_start', openai_host=o_host)

    async def deny(writer, agent, why, **kw):
        note(agent=agent, allowed=False, why=why, **kw)
        try:
            writer.write(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            await writer.drain()
        finally:
            writer.close()

    async def tunnel(reader, writer, agent, target):
        """https tunnel for prediction rounds: connect to the target through the upstream proxy and copy bytes both ways unchanged."""
        th, _, tp = target.rpartition(':')
        denied_hosts = {h.strip().lower().rstrip('.') for h in
                        os.environ.get('INSIGHTPRO_WEB_DENY_HOSTS', '').split(',') if h.strip()}
        if host_excluded(th, denied_hosts):
            return await deny(writer, agent, 'host excluded by experiment condition',
                              method='CONNECT', target=target)
        if th.lower() in {host.lower(), (o_host or '').lower()}:
            return await deny(writer, agent, 'direct connection to the API relay not allowed', method='CONNECT', target=target)
        try:
            if up:
                ur, uw = await asyncio.open_connection(*up)
                uw.write(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n'.encode())
                await uw.drain()
                resp = await asyncio.wait_for(ur.readuntil(b'\r\n\r\n'), 30)
                if b' 200' not in resp.split(b'\r\n', 1)[0]:
                    raise RuntimeError(f'upstream proxy refused: {resp[:80]!r}')
            else:
                ur, uw = await asyncio.open_connection(th, int(tp or 443))
        except Exception as e:
            note(agent=agent, allowed=True, method='CONNECT', target=target, error=f'{type(e).__name__}: {e}'[:200])
            writer.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            await writer.drain()
            writer.close()
            return
        note(agent=agent, allowed=True, method='CONNECT', target=target)
        writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
        await writer.drain()

        async def pipe(r, w):
            try:
                while True:
                    chunk = await r.read(65536)
                    if not chunk:
                        break
                    w.write(chunk)
                    await w.drain()
            except Exception:
                pass
            finally:
                try:
                    w.close()
                except Exception:
                    pass

        await asyncio.gather(pipe(reader, uw), pipe(ur, writer))

    async def openai_request(method, path, headers, body):
        """Open one upstream request, preserving the exact body on any retry."""
        uw = None
        try:
            if up:
                ur, uw = await asyncio.open_connection(*up)
                uw.write(f'CONNECT {o_host}:{o_port} HTTP/1.1\r\nHost: {o_host}:{o_port}\r\n\r\n'.encode())
                await uw.drain()
                resp = await asyncio.wait_for(ur.readuntil(b'\r\n\r\n'), 30)
                if b' 200' not in resp.split(b'\r\n', 1)[0]:
                    raise RuntimeError(f'upstream proxy refused CONNECT: {resp[:80]!r}')
                await uw.start_tls(tls, server_hostname=o_host)
            else:
                ur, uw = await asyncio.open_connection(o_host, o_port, ssl=tls, server_hostname=o_host)
            hs = [f'{k}: {v}' for k, v in headers.items() if k not in DROP_HEADERS]
            hs += [f'Host: {o_host}', f'Authorization: Bearer {o_key}', 'Connection: close']
            if method == 'POST':
                hs.append(f'Content-Length: {len(body)}')
            uw.write((f'{method} {path} HTTP/1.1\r\n' + '\r\n'.join(hs) + '\r\n\r\n').encode('latin-1') + body)
            await uw.drain()
            rh = await asyncio.wait_for(ur.readuntil(b'\r\n\r\n'), 600)
            rl = rh.decode('latin-1').split('\r\n')
            rhd = {k.strip().lower(): v.strip() for k, v in (ln.split(':', 1) for ln in rl[1:] if ':' in ln)}
            return ur, uw, rl, rhd
        except BaseException:
            if uw is not None:
                uw.close()
            raise

    async def unguarded_openai_forward(reader, writer, agent, method, path, headers):
        """Forward Codex requests, optionally withholding incomplete stateless streams."""
        if method not in ('GET', 'POST'):
            return await deny(writer, agent, 'not a responses/models endpoint', method=method, target=path)
        body = await read_body(reader, headers) if method == 'POST' else b''
        why = forbidden_openai(body, False)
        if why:
            return await deny(writer, agent, why, method=method, target=path, bytes=len(body))
        request = json.loads(body) if body else {}
        atomic_enabled = os.environ.get('INSIGHTPRO_CODEX_ATOMIC_RESPONSES',
                                        os.environ.get('INSIGHTPRO_CODEX_REQUIRE_CLEAN_TRANSPORT', '0')) == '1'
        if (atomic_enabled
                and method == 'POST' and path.split('?', 1)[0] == '/v1/responses'):
            from responses_atomic import eligible, relay
            if eligible(request):
                request_hash = hashlib.sha256(body).hexdigest()
                request_group = uuid.uuid4().hex

                def atomic_note(**fields):
                    note(agent=agent, allowed=True, target=path, request_group=request_group,
                         request_sha256=request_hash, **fields)

                async def send_identical_request():
                    ur, uw, rl, rhd = await openai_request(method, path, headers, body)
                    return ur, uw, int(rl[0].split()[1]), rhd

                atomic_note(event='atomic_mode', model=request.get('model'),
                            effort=(request.get('reasoning') or {}).get('effort'),
                            policy='complete_response_before_any_model_output_v1')
                return await relay(send_identical_request, writer, atomic_note,
                                   os.environ.get('INSIGHTPRO_SCRATCH') or os.path.dirname(a.log))
            note(agent=agent, event='atomic_bypass', target=path,
                 reason='Only streaming requests without mutable conversation state or server tools are eligible')
        try:
            ur, uw, rl, _ = await openai_request(method, path, headers, body)
        except Exception as e:
            note(agent=agent, allowed=True, target=path, error=f'{type(e).__name__}: {e}'[:200])
            writer.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            await writer.drain()
            writer.close()
            return
        request_model = json.loads(body).get('model') if body and method == 'POST' else None
        note(agent=agent, allowed=True, target=path, bytes=len(body), model=request_model, upstream=rl[0][9:40])
        keep = [ln for ln in rl[1:] if ln and ln.split(':', 1)[0].strip().lower() not in ('connection', 'keep-alive')]
        writer.write(('\r\n'.join([rl[0]] + keep + ['Connection: close']) + '\r\n\r\n').encode('latin-1'))
        await writer.drain()
        await pipe(ur, writer)
        try:
            uw.close()
        except Exception:
            pass

    async def openai_forward(reader, writer, agent, method, path, headers):
        if method == 'POST' and path.split('?',1)[0] == '/v1/responses':
            role=os.environ.get('INSIGHTPRO_REQUEST_ROLE','astra_generation')
            async with async_slot(role,label=a.log+'/'+agent):
                return await unguarded_openai_forward(reader,writer,agent,method,path,headers)
        return await unguarded_openai_forward(reader,writer,agent,method,path,headers)

    async def handle(reader, writer, agent):
        try:
            head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 60)
        except Exception:
            writer.close()
            return
        lines = head.decode('latin-1').split('\r\n')
        parts = lines[0].split()
        method, target = (parts[0].upper(), parts[1]) if len(parts) >= 2 else ('?', '?')
        headers = {}
        for ln in lines[1:]:
            if ':' in ln:
                k, v = ln.split(':', 1)
                headers[k.strip().lower()] = v.strip()
        if method == 'CONNECT':
            if not a.allow_web:
                return await deny(writer, agent, 'tunnels not allowed', method=method, target=target)
            return await tunnel(reader, writer, agent, target)
        path = re.sub(r'^https?://[^/]+', '', target)
        if o_host and OPENAI_SEARCH.match(path):
            if not a.allow_web:
                return await deny(writer, agent, 'web search (allowed only in prediction rounds)', method=method, target=path)
            return await openai_forward(reader, writer, agent, method, path, headers)
        if o_host and OPENAI_PATH.match(path):
            return await openai_forward(reader, writer, agent, method, path, headers)
        if method != 'POST' or not ALLOW_PATH.match(path):
            return await deny(writer, agent, 'not a messages endpoint', method=method, target=target[:200])
        body = await read_body(reader, headers)
        why = forbidden(body, a.allow_web)
        if why:
            return await deny(writer, agent, why, method=method, target=path, bytes=len(body))
        async def send_upstream(b):
            """Open a connection to the API, send the request and read the response headers. Return (reader, writer, status line + header lines, header dict)."""
            if up:
                ur, uw = await asyncio.open_connection(*up)
                uw.write(f'CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n'.encode())
                await uw.drain()
                resp = await asyncio.wait_for(ur.readuntil(b'\r\n\r\n'), 30)
                if b' 200' not in resp.split(b'\r\n', 1)[0]:
                    raise RuntimeError(f'upstream proxy refused CONNECT: {resp[:80]!r}')
                await uw.start_tls(tls, server_hostname=host)
            else:
                ur, uw = await asyncio.open_connection(host, port, ssl=tls, server_hostname=host)
            hs = [f'{k}: {v}' for k, v in headers.items() if k not in DROP_HEADERS]
            hs += [f'Host: {host}', f'Content-Length: {len(b)}', 'Connection: close']
            if auth:
                hs.append(f'Authorization: Bearer {auth}')
            if key:
                hs.append(f'x-api-key: {key}')
            uw.write((f'POST {path} HTTP/1.1\r\n' + '\r\n'.join(hs) + '\r\n\r\n').encode('latin-1') + b)
            await uw.drain()
            rh = await asyncio.wait_for(ur.readuntil(b'\r\n\r\n'), 600)
            rl = rh.decode('latin-1').split('\r\n')
            rhd = {k.strip().lower(): v.strip() for k, v in (ln.split(':', 1) for ln in rl[1:] if ':' in ln)}
            return ur, uw, rl, rhd

        def drop(uw):
            try:
                uw.close()
            except Exception:
                pass

        try:
            ur, uw, rl, rhd = await send_upstream(body)
        except Exception as e:
            note(agent=agent, allowed=True, target=path, error=f'{type(e).__name__}: {e}'[:200])
            writer.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            await writer.drain()
            writer.close()
            return
        note(agent=agent, allowed=True, target=path, bytes=len(body))

        held_body, deadline = None, time.time() + HOLD_SECS
        while (rl[0].split()[1:2] or [''])[0] in ('403', '429', '503'):
            held_body = b''.join([c async for c in body_chunks(ur, rhd)])
            drop(uw)
            if not TRANSIENT.search(held_body.decode('utf-8', 'ignore')) or time.time() + HOLD_STEP > deadline:
                break
            note(agent=agent, allowed=True, target=path, upstream=rl[0][9:40], why='relay temporarily unavailable; holding the request to resend later')
            await asyncio.sleep(HOLD_STEP)
            try:
                ur, uw, rl, rhd = await send_upstream(body)
                held_body = None
            except Exception as e:
                note(agent=agent, allowed=True, target=path, error=f'{type(e).__name__}: {e}'[:200])
                writer.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                await writer.drain()
                writer.close()
                return
        if held_body is not None:
            # The error response body has already been read: reply to the client ourselves with a Content-Length
            hop = ('connection', 'keep-alive', 'transfer-encoding', 'content-length')
            keep = [ln for ln in rl[1:] if ln and ln.split(':', 1)[0].strip().lower() not in hop]
            writer.write(('\r\n'.join([rl[0]] + keep + [f'Content-Length: {len(held_body)}', 'Connection: close'])
                          + '\r\n\r\n').encode('latin-1') + held_body)
            await writer.drain()
            writer.close()
            return

        sse = (' 200' in rl[0] and 'text/event-stream' in rhd.get('content-type', '')
               and rhd.get('content-encoding', 'identity') in ('', 'identity'))
        if not sse:
            # Non-streaming or error response: stream it back unchanged. The headers explicitly tell the client the connection will
            # close so it does not reuse it (the gate forwards only one request per connection)
            keep = [ln for ln in rl[1:] if ln and ln.split(':', 1)[0].strip().lower() not in ('connection', 'keep-alive')]
            writer.write(('\r\n'.join([rl[0]] + keep + ['Connection: close']) + '\r\n\r\n').encode('latin-1'))
            await writer.drain()
            await pipe(ur, writer)
            drop(uw)
            return

        # SSE: the gate decodes it itself (removing chunked) and finishes by closing the connection
        hop = ('connection', 'keep-alive', 'transfer-encoding', 'content-length')
        keep = [ln for ln in rl[1:] if ln and ln.split(':', 1)[0].strip().lower() not in hop]
        try:
            writer.write(('\r\n'.join([rl[0]] + keep + ['Connection: close']) + '\r\n\r\n').encode('latin-1'))
            await writer.drain()
        except Exception:
            drop(uw)
            return
        started, attempt = False, 0          # started: message_start already sent to the client (no second one on resend)
        while True:
            held, committed, buf, gone = [], False, b'', False
            try:
                async for chunk in body_chunks(ur, rhd):
                    buf += chunk.replace(b'\r\n', b'\n')
                    out = []
                    while b'\n\n' in buf:
                        block, buf = buf.split(b'\n\n', 1)
                        raw = block + b'\n\n'
                        ev, ctype = sse_event(block)
                        if ev == 'message_start':
                            if not started:
                                out.append(raw)
                                started = True
                        elif ev == 'ping' or committed:
                            out.append(raw)
                        elif ev == 'content_block_start' and ctype in ('thinking', 'redacted_thinking') or \
                                ev in ('content_block_delta', 'content_block_stop') and held:
                            held.append(raw)                     # thinking phase: hold it back for now
                        else:                                    # text / tool call / stop / error: let it through
                            committed = True
                            out += held + [raw]
                            held = []
                    try:
                        for x in out:
                            writer.write(x)
                        await writer.drain()
                    except Exception:
                        gone = True
                        break
            except Exception as e:
                note(agent=agent, allowed=True, target=path, error=f'response body read interrupted {type(e).__name__}', attempt=attempt)
            drop(uw)
            if gone or committed:
                break
            # Upstream disconnected before the text started
            if attempt >= RETRIES:
                note(agent=agent, allowed=True, target=path, error=f'stream cut during thinking phase; still failing after {attempt} resends')
                try:
                    for x in held:
                        writer.write(x)
                    await writer.drain()
                except Exception:
                    pass
                break
            attempt += 1
            nb, eff = lower_effort(body, attempt)
            note(agent=agent, allowed=True, target=path, retry=attempt, effort=eff, why='stream cut during thinking phase; resending with lower effort')
            try:
                ur, uw, rl, rhd = await send_upstream(nb)
            except Exception as e:
                rl, rhd = [f'gate: {type(e).__name__}: {e}'[:200]], {}
            if not (' 200' in rl[0] and 'text/event-stream' in rhd.get('content-type', '')):
                # A 200 has already been sent, so the client can only be told through an SSE error event
                msg = json.dumps({'type': 'error', 'error': {'type': 'api_error', 'message': f'gate retry: {rl[0][:150]}'}})
                try:
                    writer.write(f'event: error\ndata: {msg}\n\n'.encode())
                    await writer.drain()
                except Exception:
                    pass
                drop(uw)
                break
        try:
            writer.close()
        except Exception:
            pass

    async def serve():
        servers = []
        for spec in a.sock:
            name, path = spec.split('=', 1)
            if os.path.exists(path):
                os.remove(path)
            servers.append(await asyncio.start_unix_server(lambda r, w, n=name: handle(r, w, n), path=path))
            os.chmod(path, 0o600)
        note(event='start', api=f'{host}:{port}', upstream=up and f'{up[0]}:{up[1]}',
             agents=[x.split('=', 1)[0] for x in a.sock])
        await asyncio.gather(*(s.serve_forever() for s in servers))

    asyncio.run(serve())


if __name__ == '__main__':
    main()
