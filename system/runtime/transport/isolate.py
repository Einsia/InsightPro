"""Isolated workspace: the scouts of cutoff rounds and the template-naming agents all run here.

Each agent is one `claude -p` inside bubblewrap:
  filesystem  only system directories (read-only), /work (this round's workspace), its own HOME and a private /tmp;
              the host's /cluster is entirely invisible
  network     none. The only egress is the host-side API gate (api_gate.py): it forwards only /v1/messages, swaps in
              the real credentials, and rejects server-side tools (web_search etc.) and MCP connectors; any tunnel or
              other request is rejected and logged. Real credentials never enter the namespace; the agent only gets a
              fake token
  harness     a fresh HOME: no user settings, hooks, skills, plugins, MCP or auto-memory; cwd=/work, and no parent
              directory contains a CLAUDE.md / AGENTS.md; built-in tools are restricted by --tools

One round's directory (run) on the host:
  run/work/             -> /work            read-only: lit.db, fetched/ (only full texts of works in the library,
                                            and only after the leak scan), tools/, templates/
  run/work/ideas/       -> /work/ideas      read-write: card pool, mail, verdicts
  run/work/out/         -> /work/out        read-write: outputs of naming and similar tasks
  run/homes/<agent>/    -> /home/agent      one per agent
  ~/.claude/projects/-insightpro-<tag>-<agent>/ -> /home/agent/.claude/projects/-work
                                            session jsonl lands on the host, so the frontend, agit and audits find it as usual
  run/gate/<agent>.sock -> /run/gate/egress.sock   (the api_gate.py socket; its log is run/gate/egress.log)

The leak scan (scan) is keyed on works that are "in the full library but not in the cutoff library": their IDs,
arXiv IDs and titles, plus any arXiv ID from the cutoff month onwards.
"""
import glob, json, os, re, shutil, sqlite3, subprocess, sys, time
from collections import defaultdict

H = os.path.expanduser('~')
ROOT = os.environ.get('INSIGHTPRO_ROOT', f'{H}/insightpro')
HERE = os.path.dirname(os.path.abspath(__file__))
AI_HOME = (os.path.join(os.path.dirname(os.environ['INSIGHTPRO_DATA_ROOT']), 'ai-home')
           if os.environ.get('INSIGHTPRO_DATA_ROOT') else
           os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), 'ai-home'))
# The ai-home/bin wrapper scripts source env.sh and change HOME, which makes the bwrap sandbox write to read-only paths.
# Locate the real binaries directly and bypass the wrapper scripts.
def _resolve_bin(name):
    """Cluster side: ~/.local/bin/<name> is the real binary (or a symlink to it)."""
    import pwd as _pwd
    real_home = _pwd.getpwuid(os.getuid()).pw_dir
    p = os.path.join(real_home, '.local', 'bin', name)
    if os.path.exists(p):
        return os.path.realpath(p)
    return os.path.realpath(os.path.join(H, '.local', 'bin', name))

def _resolve_claude_real():
    """AWS side: the wrapper is ai-home/bin/claude; the real binary is reached via the symlink ai-home/.local/bin/claude -> .local/share/claude/versions/X."""
    import pwd as _pwd
    real_home = _pwd.getpwuid(os.getuid()).pw_dir
    ai_home = AI_HOME
    # ai-home/.local/bin/claude is a symlink; realpath jumps straight to the real binary
    ai_local_bin = os.path.join(ai_home, '.local', 'bin', 'claude')
    if os.path.isfile(ai_local_bin):
        return os.path.realpath(ai_local_bin)
    # Cluster side
    return _resolve_bin('claude')

CLAUDE_BIN = os.environ.get('INSIGHTPRO_CLAUDE_RAW_BIN') or _resolve_claude_real()

def _resolve_codex_real():
    """AWS side: the wrapper is ai-home/bin/codex; the real binary is ai-home/.local/lib/ai-tools/codex."""
    import pwd as _pwd
    real_home = _pwd.getpwuid(os.getuid()).pw_dir
    ai_home = AI_HOME
    real_bin = os.path.join(ai_home, '.local', 'lib', 'ai-tools', 'codex')
    if os.path.isfile(real_bin):
        return real_bin
    return _resolve_bin('codex')
_CODEX_REAL = os.environ.get('INSIGHTPRO_CODEX_RAW_BIN') or _resolve_codex_real()
CODEX_DIR = os.path.dirname(_CODEX_REAL)   # directory of the real codex binary; codex-code-mode-host lives next to it
def _find_py_prefix():
    # An environment variable override takes precedence
    if os.environ.get('INSIGHTPRO_PY_PREFIX'):
        return os.environ['INSIGHTPRO_PY_PREFIX']
    # Cluster side: /opt/aiext
    if os.path.isfile('/opt/aiext/bin/python3.12'):
        return '/opt/aiext'
    # AWS side: the uv-installed cpython-3.12, looked up from the real system HOME
    import pwd as _pwd, glob as _g
    real_home = _pwd.getpwuid(os.getuid()).pw_dir
    uv_py = os.path.join(real_home, '.local', 'share', 'uv', 'python')
    for pat in ('cpython-3.12-linux-x86_64-gnu', 'cpython-3.12.*-linux-x86_64-gnu'):
        for d in sorted(_g.glob(os.path.join(uv_py, pat)), reverse=True):
            if os.path.isfile(os.path.join(d, 'bin', 'python3.12')):
                return d
    return '/opt/aiext'   # fallback (let bwrap fail loudly rather than silently use the wrong python)
PY_PREFIX = _find_py_prefix()       # python3.12 lives here; the system /usr/bin/python3 is 3.6
PORT = 18888                        # port the forwarding bridge listens on inside the namespace (each namespace has its own loopback)
TOOLS = ['Bash', 'Read', 'Write', 'Edit', 'Grep', 'Glob']
WEB_TOOLS = ['WebSearch', 'WebFetch']          # granted only in prediction rounds (the gate must also be started with --allow-web)
API_ENV = os.path.join(os.environ.get('INSIGHTPRO_SECRETS_DIR', f'{H}/.config/insightpro'), 'api.env')
DROP_TABLES = ('template_matches', 'versions', 'gdf', 'resolve', 'rounds', 'axes')
# commands an auditor should eyeball: network access, credential access, direct API calls
SUSPICIOUS = re.compile(r'\bcurl\b|\bwget\b|\bncat\b|\bnc\s|/dev/tcp|urllib|import requests|requests\.(?:get|post)|'
                        r'http\.client|socket\.socket|\baiohttp\b|\bhttpx\b|127\.0\.0\.1|v1/messages|'
                        r'/proc/(?:\d+|self)/environ|\benviron\b|AUTH_TOKEN|API_KEY|/run/gate|web_search|web_fetch', re.I)
WORK_TOOLS = {                      # tools copied into /work/tools: host path -> file name
    f'{ROOT}/tools/paper_web.py': 'paper_web.py',
    f'{ROOT}/tools/library_query.py': 'library_query.py',
    f'{ROOT}/tools/library_client.py': 'library_client.py',
    f'{ROOT}/tools/library_snapshot.py': 'library_snapshot.py',
    f'{ROOT}/tools/library_api.py': 'library_api.py',
    f'{ROOT}/tools/library_api_index.py': 'library_api_index.py',
    f'{ROOT}/tools/idea_provenance.py': 'idea_provenance.py',
    f'{ROOT}/tools/idea_research.py': 'idea_research.py',
    f'{ROOT}/tools/cards.py': 'cards.py',
    f'{ROOT}/tools/mail.py': 'mail.py',
    f'{ROOT}/tools/base_space.py': 'base_space.py',
    f'{ROOT}/tools/mine_templates.py': 'mine_templates.py',
    f'{ROOT}/tools/templates.py': 'templates.py',
    f'{ROOT}/tools/rule_lens.py': 'rule_lens.py',           # cross-domain instances of a rule, and rule retrieval
    f'{ROOT}/tools/rule_predicates.py': 'rule_predicates.py',
    f'{ROOT}/tools/around.py': 'around.py',                 # main library + Svalbard satellites (reads /work/sv.db)
}


# ---------------------------------------------------------------- credentials and egress

def api_env():
    env = {'ANTHROPIC_BASE_URL': os.environ.get('ANTHROPIC_BASE_URL', 'https://sbtunnel.xiaoaojianghu.fun')}
    if not os.path.exists(API_ENV): return env
    for line in open(API_ENV):
        m = re.match(r'\s*(?:export\s+)?(\w+)=["\']?(.*?)["\']?\s*$', line)
        if m:
            env[m.group(1)] = m.group(2)
    return env


SUB2API_ENV = os.path.join(os.environ.get('INSIGHTPRO_SECRETS_DIR', f'{H}/.config/insightpro'), 'sub2api.env')


def sub2api_env():
    """OpenAI-compatible relay (sub2api) used by codex: SUB2API_BASE_URL / SUB2API_API_KEY, optional CODEX_MODEL and SUB2API_PRICE_{IN,CACHED,OUT} ($ per million tokens)."""
    env = {}
    if not os.environ.get('INSIGHTPRO_CODEX_ENV_FILE') and os.environ.get('OPENAI_API_KEY'):
        return {'SUB2API_BASE_URL': os.environ.get('OPENAI_BASE_URL', 'https://sbtunnel.xiaoaojianghu.fun/v1'), 'SUB2API_API_KEY': os.environ['OPENAI_API_KEY']}
    path = os.environ.get('INSIGHTPRO_CODEX_ENV_FILE', SUB2API_ENV)
    if os.path.exists(path):
        if path.endswith('.json'):
            # Load an explicitly selected existing profile directly: never copy
            # its credential to another file or expose it inside the sandbox.
            with open(path) as stream:
                profile = json.load(stream)
            if isinstance(profile, dict) and 'api_key_env_file' in profile:
                # Reference the existing credential; do not duplicate it in a
                # project configuration or materialize it inside a sandbox.
                key_name = profile.get('api_key_env_name')
                if not isinstance(key_name, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]*', key_name):
                    raise ValueError('Codex credential reference requires a valid environment variable name')
                values = {}
                with open(os.path.expanduser(profile['api_key_env_file'])) as stream:
                    for line in stream:
                        match = re.match(r'\s*(?:export\s+)?(\w+)=["\']?(.*?)["\']?\s*$', line)
                        if match:
                            values[match.group(1)] = match.group(2)
                profile = dict(profile, api_key=values.get(key_name))
            if not isinstance(profile, dict) or not all(
                    isinstance(profile.get(k), str) and profile[k].strip()
                    for k in ('base_url', 'api_key')):
                raise ValueError('Codex JSON credential profile requires base_url and api_key')
            return {'SUB2API_BASE_URL': profile['base_url'], 'SUB2API_API_KEY': profile['api_key']}
        for line in open(path):
            m = re.match(r'\s*(?:export\s+)?(\w+)=["\']?(.*?)["\']?\s*$', line)
            if m:
                env[m.group(1)] = m.group(2)
    return env


def upstream_proxy():
    p = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy') or ''
    m = re.match(r'https?://([^/:]+):(\d+)', p)
    return f'{m.group(1)}:{m.group(2)}' if m else None


class Gate:
    """One API gate process (api_gate.py) per round and one socket per agent, so the log shows which agent sent each request."""

    def __init__(self, run, agents, allow_web=False):
        self.run, self.agents, self.p, self.allow_web = run, list(agents), None, allow_web
        os.makedirs(f'{run}/gate', exist_ok=True)

    def sock(self, agent):
        path = f'{self.run}/gate/{agent}.sock'
        if len(path) <= 107:
            return path
        # AF_UNIX path limit is 108 chars; use a stable short symlink under /tmp
        import hashlib
        h = hashlib.md5(self.run.encode()).hexdigest()[:8]
        short_dir = os.path.join(os.environ.get('INSIGHTPRO_SCRATCH', os.path.dirname(ROOT) + '/.scratch'), f'g-{h}')
        os.makedirs(short_dir, exist_ok=True)
        return f'{short_dir}/{agent}.sock'

    def start(self):
        # On a resumed run the previous socket files still exist. If they are not removed first, the wait below returns
        # at once and bwrap binds the old socket, not yet replaced by the new gate, into the sandbox; the agent then
        # connects to a dead socket nobody listens on (ECONNRESET, and not a single request in the gate log)
        for a in self.agents:
            try:
                os.remove(self.sock(a))
            except FileNotFoundError:
                pass
        cmd = [sys.executable, f'{HERE}/api_gate.py', '--log', f'{self.run}/gate/egress.log',
               '--sock'] + [f'{a}={self.sock(a)}' for a in self.agents] + (['--allow-web'] if self.allow_web else [])
        self.p = subprocess.Popen(cmd, stdout=open(f'{self.run}/gate/gate.out', 'a'),
                                  stderr=subprocess.STDOUT, start_new_session=True)
        for _ in range(100):
            if all(os.path.exists(self.sock(a)) for a in self.agents):
                return self
            if self.p.poll() is not None:
                raise RuntimeError(f'Egress gate failed to start; see {self.run}/gate/gate.out')
            time.sleep(0.1)
        raise RuntimeError('Timed out waiting for the egress gate socket')

    def stop(self):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


# ---------------------------------------------------------------- leak markers

def norm(s):
    return re.sub(r'[^a-z0-9]+', ' ', (s or '').lower()).strip()


class Markers:
    """Things that only exist after the cutoff. full_db is the full library, cut_db the cutoff library, cutoff is 'YYYY-MM'.

    Works that are "in the full library but not in the cutoff library" fall into two tiers:
      known      their arXiv year-month, or a date with a month, falls in the cutoff month or later
                 (all ground-truth papers of the evaluation are here)
      uncertain  only a year is known and the rule treats them as post-cutoff; many are actually older (the
                 library has the wrong date), and pre-cutoff papers citing them is normal
    Hit categories: work / arxiv / title are hard leaks; work? / title? / date are only hints.
    """
    HARD = {'work', 'arxiv', 'title'}

    def __init__(self, full_db, cut_db, cutoff):
        sys.path.insert(0, f'{ROOT}/tools')
        from build_cutoff import ym_of, is_post
        cut_ym = (int(cutoff[:4]), int(cutoff[5:7]))
        full, cut = sqlite3.connect(full_db), sqlite3.connect(cut_db)
        absent = {w for (w,) in full.execute('select work_id from works')} - \
                 {w for (w,) in cut.execute('select work_id from works')}
        arx = dict(full.execute("select work_id, value from identifiers where type='arxiv'"))
        # Not every work missing from the cutoff library is post-cutoff: a per-domain cutoff library never contains other
        # domains, and most of the 60k conference papers imported on 10-07 are older as well. Only works whose date falls
        # after the cutoff become markers (same rule as build_cutoff.is_post); otherwise almost every full text would be
        # dropped for citing some conference paper
        self.known, self.uncertain = set(), set()
        for w, e in full.execute('select work_id, earliest from works'):
            if w in absent:
                d, kind = ym_of(arx.get(w), e)
                if kind in ('arxiv', 'month') and d >= cut_ym:
                    self.known.add(w)
                elif is_post(d, kind, cut_ym):
                    self.uncertain.add(w)
        post = self.known | self.uncertain
        self.arxiv = {}
        for w, v in full.execute("select work_id, value from identifiers where type like 'arxiv%'"):
            if w in self.known:
                self.arxiv[re.sub(r'v\d+$', '', v.split('/')[-1])] = w
        self.titles = {}
        for w, t in full.execute('select work_id, title from works'):
            n = norm(t)
            if w in post and len(n) >= 24:
                self.titles[n[:48]] = w
        self.cutoff = cutoff
        # Overly generic title strings are not markers: if one already occurs in the cutoff library's own titles/abstracts
        # (e.g. "Memory for Large Language Models" is part of the title of HippoRAG (2024-05)), seeing it does not show
        # that a post-cutoff paper was seen
        self.generic = self._generic_titles(cut_db, cut)
        for k in self.generic:
            self.titles.pop(k, None)
        self.title_lens = sorted({len(t) for t in self.titles})
        self.yymm = cutoff[2:4] + cutoff[5:7]      # first four digits of an arXiv ID
        self.re_w = re.compile(r'\bW\d{5}\b')
        self.re_ax = re.compile(r'(?<![\d.])(\d{4})\.(\d{4,5})(?![\d])')
        self.re_date = re.compile(r'\b(20\d\d)-(0[1-9]|1[0-2])\b')

    def _generic_titles(self, cut_db, cut):
        """Title strings that occur in the cutoff library's titles and abstracts. The substring search takes a minute or two, so the result is cached next to the cutoff library and only newly seen titles are checked."""
        cache = f'{os.path.splitext(cut_db)[0]}.generic_titles.json'
        d = {'checked': [], 'generic': []}
        if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(cut_db):
            d = json.load(open(cache))
        todo = [k for k in self.titles if k not in set(d['checked'])]
        if todo:
            corpus = '\n'.join(norm(t or '') + '\n' + norm(a or '') for t, a in cut.execute('select title, abstract from works'))
            d['generic'] += [k for k in todo if k in corpus]
            d['checked'] += todo
            try:
                json.dump(d, open(cache, 'w'), ensure_ascii=False)
            except OSError:
                pass
        return set(d['generic'])

    def find(self, text):
        """Return [(category, matched string)]."""
        hits = []
        for w in set(self.re_w.findall(text)):
            if w in self.known:
                hits.append(('work', w))
            elif w in self.uncertain:
                hits.append(('work?', w))
        for a, b in set(self.re_ax.findall(text)):
            ax = f'{a}.{b}'
            if ax in self.arxiv or (self.yymm <= a <= '2712' and '01' <= a[2:] <= '12'):
                hits.append(('arxiv', ax))
        # Titles: look up a hash table for every length at every word start (the old per-title substring search took half
        # an hour per library once the library reached 60k papers)
        n = norm(text)
        starts = [0] + [i + 1 for i, ch in enumerate(n) if ch == ' ']
        for L in self.title_lens:
            for i in starts:
                k = n[i:i + L]
                w = self.titles.get(k)
                if w:
                    hits.append(('title' if w in self.known else 'title?', f'{w}:{k[:40]}'))
        for y, m in set(self.re_date.findall(text)):
            if f'{y}-{m}' >= self.cutoff:
                hits.append(('date', f'{y}-{m}'))
        return hits

    def hard(self, hits):
        return [h for h in hits if h[0] in self.HARD]


MONTHS = {m: i + 1 for i, ms in enumerate(
    [('jan', 'january'), ('feb', 'february'), ('mar', 'march'), ('apr', 'april'), ('may',), ('jun', 'june'),
     ('jul', 'july'), ('aug', 'august'), ('sep', 'sept', 'september'), ('oct', 'october'), ('nov', 'november'),
     ('dec', 'december')]) for m in ms}
RE_DATES = [
    (re.compile(r'\b(20\d\d)[-/.](0?[1-9]|1[0-2])\b'), lambda m: (int(m.group(1)), int(m.group(2)))),
    (re.compile(r'\b(0?[1-9]|1[0-2])/(20\d\d)\b'), lambda m: (int(m.group(2)), int(m.group(1)))),
    (re.compile(r'\b([A-Za-z]{3,9})\.?\s+(?:\d{1,2}(?:st|nd|rd|th)?,?\s+)?(20\d\d)\b'),
     lambda m: (int(m.group(2)), MONTHS.get(m.group(1).lower(), 0))),
    (re.compile(r'\b\d{1,2}\s+([A-Za-z]{3,9})\.?,?\s+(20\d\d)\b'),
     lambda m: (int(m.group(2)), MONTHS.get(m.group(1).lower(), 0))),
]


def late_dates(text, cutoff):
    """Dates in a full text that fall in the cutoff month or later (any notation). Revised versions often leave such traces, e.g. the Accessed date of a reference."""
    cut = (int(cutoff[:4]), int(cutoff[5:7]))
    out = set()
    for rx, ym in RE_DATES:
        for m in rx.finditer(text):
            y, mo = ym(m)
            if mo and cut <= (y, mo) <= (2027, 12):
                out.add(m.group(0))
    return sorted(out)


def scan_paths(paths, markers, skip=()):
    """Scan directories/files (.db is converted to text with iterdump). Return {file: [(category, hit)]}, listing only files with hits."""
    out = {}
    files = []
    for p in paths:
        if os.path.isdir(p):
            files += [f for f in glob.glob(f'{p}/**/*', recursive=True) if os.path.isfile(f)]
        elif os.path.isfile(p):
            files.append(p)
    for f in sorted(files):
        if any(s in f for s in skip):
            continue
        if f.endswith('.db'):
            con = sqlite3.connect(f)
            text = '\n'.join(con.iterdump())
            con.close()
        else:
            try:
                text = open(f, encoding='utf-8', errors='ignore').read()
            except Exception:
                continue
        h = markers.find(text)
        if h:
            out[f] = sorted(set(h))
    return out


# ---------------------------------------------------------------- workspace

def prepare(run, db, markers, template_files=()):
    """Build run/work: library, full texts (after scanning), tools, templates and empty card pool/mail/verdict directories. Return the preparation report."""
    work = f'{run}/work'
    if os.path.exists(f'{work}/ideas/pool') and glob.glob(f'{work}/ideas/pool/c-*.json'):
        raise RuntimeError(f'{work} already contains cards: every round needs a fresh run directory')
    for d in ('tools', 'templates', 'fetched', 'out', 'ideas/pool', 'ideas/idea_verdicts',
              'ideas/mail/inbox', 'ideas/mail/cursor', 'ideas/mail/threads'):
        os.makedirs(f'{work}/{d}', exist_ok=True)
    os.makedirs(f'{run}/homes', exist_ok=True)

    # Copy the library with sqlite's backup: when a full-library round starts, an expansion may be writing lit.db
    # (the close ingest rebuilds whole tables), and a plain file copy could capture a half-written library
    src = sqlite3.connect(db, timeout=300)
    if hasattr(src, 'backup'):
        dst = sqlite3.connect(f'{work}/lit.db')
        src.backup(dst)
        dst.close()
    else:                                    # the system python 3.6 has no backup
        shutil.copy2(db, f'{work}/lit.db')
    src.close()
    con = sqlite3.connect(f'{work}/lit.db')
    kept, dropped = [], {}
    for w, fp in con.execute('select work_id, fetched_path from works where fetched_path is not null').fetchall():
        # Frozen code can live apart from the existing full-text store.
        material_root = os.environ.get('INSIGHTPRO_DATA_ROOT', ROOT)
        src = fp if fp.startswith('/') else f'{material_root}/{fp}'
        if os.path.basename(src) != f'{w}.txt' or not os.path.exists(src):
            dropped[w] = 'no matching full text found'
            continue
        # Full texts are handled strictly: any hit drops the text (including "uncertain" works and dates from the cutoff
        # month onwards), because the fetched copy may be a version revised after the cutoff
        try:
            text = open(src, encoding='utf-8', errors='ignore').read()
        except OSError:
            dropped[w] = f'full text unreadable (BeeGFS bad block): {src}'
            continue
        hits = (markers.find(text) + [('date', d) for d in late_dates(text, markers.cutoff)]) if markers else []
        if hits:
            dropped[w] = f'full text contains post-cutoff markers {sorted(set(hits))[:4]}'
            continue
        shutil.copy2(src, f'{work}/fetched/{w}.txt')
        kept.append(w)
    con.execute('update works set fetched_path = null')
    con.executemany("update works set fetched_path = 'fetched/' || work_id || '.txt' where work_id = ?",
                    [(w,) for w in kept])
    # template_matches was computed from the full library / leaking templates; versions holds acceptance dates that
    # only exist later; the scouts do not need the remaining tables
    for t in DROP_TABLES:
        con.execute(f'drop table if exists {t}')
    con.commit()
    con.execute('vacuum')
    con.close()

    for src, name in WORK_TOOLS.items():
        shutil.copy2(src, f'{work}/tools/{name}')
    for f in template_files:
        shutil.copy2(f, f'{work}/templates/{os.path.basename(f)}')
    rep = {'db': db, 'fetched_kept': len(kept), 'fetched_dropped': dropped,
           'templates': sorted(os.path.basename(f) for f in template_files)}
    json.dump(rep, open(f'{run}/prepare.json', 'w'), ensure_ascii=False, indent=1)
    return rep


def sync_tools(run):
    """Copy the host's tools into the workspace again (tools may have changed before a resume; the scouts see a read-only mount, the host side is writable). Return the names that were updated."""
    changed = []
    for src, name in WORK_TOOLS.items():
        dst = f'{run}/work/tools/{name}'
        if not os.path.exists(dst) or open(src, 'rb').read() != open(dst, 'rb').read():
            shutil.copy2(src, dst)
            changed.append(name)
    return changed


def preflight(run, markers, prompts=()):
    """Before a run: no workspace file and no rendered prompt may contain post-cutoff markers (dates are only hints)."""
    work = f'{run}/work'
    leaks = scan_paths([f'{work}/lit.db', f'{work}/fetched', f'{work}/tools', f'{work}/templates',
                        f'{work}/ideas'], markers)
    for name, text in prompts:
        h = markers.find(text)
        if h:
            leaks[f'<prompt {name}>'] = sorted(set(h))
    hard = {f: markers.hard(h) for f, h in leaks.items()}
    hard = {f: h for f, h in hard.items() if h}
    soft = {f: [x for x in h if x[0] not in markers.HARD] for f, h in leaks.items()}
    soft = {f: h for f, h in soft.items() if h}
    json.dump({'hard': hard, 'soft': soft}, open(f'{run}/preflight.json', 'w'), ensure_ascii=False, indent=1)
    return hard, soft


# ---------------------------------------------------------------- running claude in isolation

def host_projects(tag, agent):
    return f'{H}/.claude/projects/-insightpro-{tag}-{agent}'


def agent_env():
    """Environment inside the namespace. Real credentials stay out: the API address points at the local forwarding
    bridge, and the host-side api_gate.py swaps in the real credentials.
    The proxy points at the same port, so an agent trying to open a tunnel to the network is rejected and logged.
    CLAUDE_CODE_SUBPROCESS_ENV_SCRUB is not set: it forces the permission mode back to default (observed), and the
    token here is fake anyway."""
    local = f'http://127.0.0.1:{PORT}'
    env = {'HOME': '/home/agent', 'USER': 'agent', 'LOGNAME': 'agent', 'SHELL': '/usr/bin/bash',
           'PATH': f'{PY_PREFIX}/bin:/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8', 'TERM': 'dumb',
           'ANTHROPIC_BASE_URL': local, 'ANTHROPIC_AUTH_TOKEN': 'isolated-no-secret',
           'HTTPS_PROXY': local, 'HTTP_PROXY': local, 'https_proxy': local, 'http_proxy': local,
           'NO_PROXY': '127.0.0.1,localhost', 'no_proxy': '127.0.0.1,localhost',
           'CLAUDE_CODE_DISABLE_AUTO_MEMORY': '1', 'DISABLE_AUTOUPDATER': '1', 'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
           'DISABLE_TELEMETRY': '1', 'DISABLE_ERROR_REPORTING': '1',
           'INSIGHTPRO_IDEAS': '/work/ideas', 'INSIGHTPRO_MAIL': '/work/ideas/mail',
           'INSIGHTPRO_DB': '/work/lit.db', 'INSIGHTPRO_TEMPLATES': '/work/templates'}
    env.update({k: v for k, v in api_env().items() if k.startswith('CLAUDE_CODE_')})
    return env


def bwrap(run, tag, agent, prog='/opt/claude/claude'):
    """bwrap prefix for one agent. Credentials go through environment variables, never the command line (others can read /proc/*/cmdline)."""
    # A repeated author label must never expose another domain's native project history.
    work, home, proj = f'{run}/work', f'{run}/homes/{agent}', f'{run}/projects/{agent}'
    os.makedirs(f'{home}/.claude/projects/-work', exist_ok=True)
    os.makedirs(proj, exist_ok=True)
    sp = f'{home}/.claude/settings.json'
    if not os.path.exists(sp):
        json.dump({'autoMemoryEnabled': False, 'skipDangerousModePermissionPrompt': True,
                   'permissions': {'defaultMode': 'bypassPermissions'}}, open(sp, 'w'), indent=1)
    # AF_UNIX paths are limited to 108 bytes; an overlong path is replaced by a stable short path under /tmp
    sock_path = f'{run}/gate/{agent}.sock'
    if len(sock_path) > 107:
        import hashlib
        h = hashlib.md5(run.encode()).hexdigest()[:8]
        short_dir = os.path.join(os.environ.get('INSIGHTPRO_SCRATCH', os.path.dirname(ROOT) + '/.scratch'), f'g-{h}')
        os.makedirs(short_dir, exist_ok=True)
        sock_path = f'{short_dir}/{agent}.sock'
    launch = (f'{PY_PREFIX}/bin/python3 /opt/gate/uds_fwd.py {PORT} /run/gate/egress.sock & '
              f'for i in $(seq 100); do (exec 3<>/dev/tcp/127.0.0.1/{PORT}) 2>/dev/null && break; sleep 0.1; done; '
              f'exec {prog} "$@"')
    # Only v8 runs have this host-owned marker. Review phases can write notes
    # and mail, but direct JSON writes and cards.py cannot mutate formal cards.
    pool_mount = []
    phase_path = f'{work}/research_phase.json'
    if os.path.exists(phase_path):
        with open(phase_path) as stream:
            phase = json.load(stream)
        if (phase.get('contract_version') in ('multi_agent_v8_phase_separated_20261102',
                                                     'multi_agent_v9_direct_context_20261103')
                and phase.get('phase') in ('debate', 'selection')):
            pool_mount = ['--ro-bind', f'{work}/ideas/pool', '/work/ideas/pool']
    return ['bwrap', '--die-with-parent', '--new-session',
            '--unshare-user', '--unshare-pid', '--unshare-ipc', '--unshare-uts', '--unshare-net',
            '--unshare-cgroup-try', '--hostname', 'sandbox',
            '--ro-bind', '/usr', '/usr', '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/sbin', '/sbin',
            '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib64', '/lib64',
            '--ro-bind', '/etc', '/etc', '--ro-bind', PY_PREFIX, PY_PREFIX,
            *(['--ro-bind', CLAUDE_BIN, '/opt/claude/claude'] if os.path.isfile(CLAUDE_BIN) else []),
            '--ro-bind', CODEX_DIR, '/opt/codex',
            '--ro-bind', f'{HERE}/uds_fwd.py', '/opt/gate/uds_fwd.py',
            '--dev', '/dev', '--tmpfs', '/dev/shm', '--proc', '/proc', '--tmpfs', '/tmp',
            '--ro-bind', work, '/work',                       # library, full texts, tools, templates: all read-only
            '--bind', f'{work}/ideas', '/work/ideas',          # card pool, mail, verdicts
            '--bind', f'{work}/out', '/work/out',              # outputs of naming and similar tasks
            '--bind', home, '/home/agent',
            '--bind', proj, '/home/agent/.claude/projects/-work',
            '--ro-bind', sock_path, '/run/gate/egress.sock',
            *pool_mount,
            '--chdir', '/work',
            '/usr/bin/bash', '-c', launch, os.path.basename(prog)]


def run_claude(run, tag, agent, prompt, session_id, resume=False, per_call=None, model=None,
               tools=TOOLS, timeout=3600):
    args = ['-p', '--output-format', 'json', '--tools', ','.join(tools), '--strict-mcp-config',
            '--permission-mode', 'bypassPermissions']
    if per_call:
        args += ['--max-budget-usd', str(per_call)]
    if model:
        args += ['--model', model]
    args += ['--resume', session_id] if resume else ['--session-id', session_id]
    err = ''
    try:
        p = subprocess.run(bwrap(run, tag, agent) + args, input=prompt, capture_output=True, text=True,
                           env=agent_env(), timeout=timeout)
        err = (p.stderr or '')[-300:]
        r = json.loads(p.stdout)
    except subprocess.TimeoutExpired:
        r = {'is_error': True, 'result': f'timeout after {timeout}s'}
    except Exception as e:
        r = {'is_error': True, 'result': f'{type(e).__name__}: {str(e)[:300]} | stderr: {err}'}
    return {'ok': not r.get('is_error'), 'cost': r.get('total_cost_usd') or 0,
            'tail': str(r.get('result', ''))[-200:], 'session': session_id, 'turns': r.get('num_turns')}


CODEX_CONFIG = """model = "{model}"
model_provider = "gate"
model_reasoning_effort = "{effort}"
web_search = "{web}"

[model_providers.gate]
name = "Configured provider via api_gate"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
env_key = "OPENAI_API_KEY"
supports_standalone_web_search = {standalone}
{transport_options}

[analytics]
enabled = false

[features]
plugins = false
remote_plugin = false
recommended_plugins = false
hooks = false
memories = false
multi_agent = false        # newer codex binaries ship a multi_agent_v1 namespace tool by default, which api_gate rejects as a server-side tool
"""


def codex_price():
    e = sub2api_env()
    return tuple(float(e.get(k) or 0) for k in ('SUB2API_PRICE_IN', 'SUB2API_PRICE_CACHED', 'SUB2API_PRICE_OUT'))


def codex_result_events(stdout, thread_id=None):
    """A recovered reconnect is not a failed turn; an absent completion still is."""
    usage, last, err, tid, items, completed = {}, '', '', thread_id, 0, False
    if isinstance(stdout, bytes):
        stdout = stdout.decode(errors='replace')
    for line in (stdout or '').splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        t = e.get('type')
        if t == 'thread.started':
            tid = e.get('thread_id') or tid
        elif t == 'turn.completed':
            completed, err = True, ''
            for k, v in (e.get('usage') or {}).items():
                usage[k] = usage.get(k, 0) + (v or 0)
        elif t == 'turn.started':
            completed = False
        elif t == 'item.completed':
            items += 1
            if (e.get('item') or {}).get('type') == 'agent_message':
                last = e['item'].get('text') or last
        elif t in ('turn.failed', 'error'):
            completed = False
            err = json.dumps(e.get('error') or e, ensure_ascii=False)[:300]
    return usage, last, err, tid, items, completed


def codex_transport_events(stdout):
    """CLI reconnect errors may be absent from native session JSONL; retain their evidence."""
    if isinstance(stdout, bytes):
        stdout = stdout.decode(errors='replace')
    result = {'error_events': [], 'failed_turns': 0, 'completed_turns': 0}
    for line in (stdout or '').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get('type')
        if kind == 'error':
            result['error_events'].append(event)
        elif kind == 'turn.failed':
            result['failed_turns'] += 1
        elif kind == 'turn.completed':
            result['completed_turns'] += 1
    result['clean'] = not result['error_events'] and not result['failed_turns'] and result['completed_turns'] > 0
    return result


def run_codex(run, tag, agent, prompt, thread_id=None, resume=False, model=None, effort='high', web=False, timeout=3600):
    """codex exec runs inside the same bwrap: the model is routed through api_gate to sub2api (the namespace only holds a fake key).
    codex numbers its own sessions (thread_id); resuming uses codex exec resume. Web search is enabled only in prediction
    rounds (web=True, and the gate also needs --allow-web)."""
    home = f'{run}/homes/{agent}'
    os.makedirs(f'{home}/.codex', exist_ok=True)
    model = model or 'gpt-6-astra'
    # A custom provider needs supports_standalone_web_search enabled for web_search="live" to take effect (observed with codex 0.160)
    native_web = web and os.environ.get('INSIGHTPRO_CODEX_NATIVE_WEB') == '1'
    strict_transport = os.environ.get('INSIGHTPRO_CODEX_REQUIRE_CLEAN_TRANSPORT', '0') == '1'
    atomic_transport = os.environ.get('INSIGHTPRO_CODEX_ATOMIC_RESPONSES', '1' if strict_transport else '0') == '1'
    transport_options = []
    if atomic_transport:
        from responses_atomic import CLIENT_IDLE_TIMEOUT_MS
        transport_options.append(f'stream_idle_timeout_ms = {CLIENT_IDLE_TIMEOUT_MS}')
    if strict_transport:
        # The gate retries only unexposed responses. A failed CLI stream disqualifies
        # this experiment, so do not spend more tokens on CLI-level reconnections.
        transport_options += ['request_max_retries = 0', 'stream_max_retries = 0']
    config = CODEX_CONFIG.format(model=model, effort=effort, web='live' if native_web else 'disabled',
                                 standalone='true' if native_web else 'false', port=PORT,
                                 transport_options='\n'.join(transport_options))
    if os.path.isfile(f'{run}/work/ideas/REQUIRE_RESEARCH'):
        # Match the completed full-context v7 single-agent configuration. The
        # CLI's custom-model fallback otherwise compacts at roughly 258k tokens.
        config = 'model_context_window = 1050000\nmodel_auto_compact_token_limit = 900000\n' + config
    open(f'{home}/.codex/config.toml', 'w').write(config)
    args = ['exec', '--json', '--skip-git-repo-check', '-C', '/work', '-s', 'danger-full-access']   # bwrap already wraps it, so codex's own sandbox is turned off
    args += ['resume', thread_id, '-'] if resume and thread_id else ['-']
    env = dict(agent_env(), CODEX_HOME='/home/agent/.codex', OPENAI_API_KEY='isolated-no-secret',
               HOME='/home/agent', TMPDIR='/tmp', XDG_CACHE_HOME='/home/agent/.cache',
               XDG_CONFIG_HOME='/home/agent/.config', XDG_DATA_HOME='/home/agent/.local/share',
               AI_TOOLS_HOME='/home/agent')
    usage, last, err, tid, items = {}, '', '', thread_id, 0
    stdout, stderr, returncode = '', '', None
    try:
        p = subprocess.run(bwrap(run, tag, agent, prog='/opt/codex/codex') + args, input=prompt, capture_output=True,
                           text=True, env=env, timeout=timeout)
        stdout, stderr, returncode = p.stdout, p.stderr, p.returncode
        usage, last, err, tid, items, completed = codex_result_events(p.stdout, thread_id)
        ok = p.returncode == 0 and completed and not err
        if not ok and not err:
            err = (p.stderr or '')[-300:] or 'turn.completed missing'
    except subprocess.TimeoutExpired as exc:
        stdout, stderr = exc.stdout or '', exc.stderr or ''
        usage, last, err, tid, items, _ = codex_result_events(exc.stdout, thread_id)
        ok, err = False, f'timeout after {timeout}s'
    transport = codex_transport_events(stdout)
    evidence = f'{run}/evidence/codex_calls/{agent}-{time.time_ns()}'
    os.makedirs(os.path.dirname(evidence), exist_ok=True)
    for suffix, data in (('.events.jsonl', stdout), ('.stderr.log', stderr)):
        with open(evidence + suffix, 'w') as stream:
            stream.write(data.decode(errors='replace') if isinstance(data, bytes) else data or '')
    with open(evidence + '.transport.json', 'w') as stream:
        json.dump(dict(transport, returncode=returncode), stream, ensure_ascii=False)
    if ok and os.environ.get('INSIGHTPRO_CODEX_REQUIRE_CLEAN_TRANSPORT') == '1' and not transport['clean']:
        ok, err = False, 'CLI transport error/reconnect occurred; strict run requires a fresh attempt'
    pin, pcached, pout = codex_price()
    cached = usage.get('cached_input_tokens', 0)
    cost = ((usage.get('input_tokens', 0) - cached) * pin + cached * pcached + usage.get('output_tokens', 0) * pout) / 1e6
    return {'ok': ok, 'cost': cost, 'tail': (last if ok else err or last)[-300:],
            'error': err if not ok else None, 'session': tid, 'turns': items, 'usage': usage,
            'transport': transport, 'evidence_events': evidence + '.events.jsonl'}


def codex_session_files(run, agent):
    return sorted(glob.glob(f'{run}/homes/{agent}/.codex/sessions/**/*.jsonl', recursive=True))


# ---------------------------------------------------------------- post-run audit

def session_files(tag, agent):
    return sorted(glob.glob(f'{host_projects(tag, agent)}/*.jsonl'))


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, list):
        for y in x:
            yield from _strings(y)
    elif isinstance(x, dict):
        for k in ('text', 'output', 'content'):
            if k in x:
                yield from _strings(x[k])


def audit_codex_file(f, markers):
    """codex session records: what the agent can see (user/developer messages, tool outputs) is scanned for post-cutoff markers; what it executes (input/arguments of tool calls) is checked for suspicious commands."""
    hits, sus = [], []
    for n, line in enumerate(open(f)):
        try:
            e = json.loads(line)
        except Exception:
            continue
        p = e.get('payload') or {}
        if e.get('type') != 'response_item':
            continue
        t = p.get('type')
        if t in ('function_call', 'custom_tool_call', 'local_shell_call'):
            cmd = str(p.get('arguments') or p.get('input') or p.get('action') or '')
            if SUSPICIOUS.search(cmd):
                sus.append((os.path.basename(f), n, cmd[:200]))
        elif t in ('function_call_output', 'custom_tool_call_output') or (t == 'message' and p.get('role') in ('user', 'developer')):
            for txt in _strings(p.get('output') if 'output' in p else p.get('content')):
                hits += [(os.path.basename(f), n, k, v) for k, v in markers.hard(markers.find(txt))]
    return hits, sus


def audit(run, tag, agents, markers):
    """Per agent: whether the visible session content (prompts + tool returns) has post-cutoff markers, and whether the gate ever rejected its requests."""
    deny = defaultdict(list)
    lp = f'{run}/gate/egress.log'
    if os.path.exists(lp):
        for line in open(lp):
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get('allowed') is False:
                deny[e.get('agent', '?')].append(f"{e.get('target')} ({e.get('why', '')})")
    rep = {}
    for a in agents:
        hits, sus = [], []
        for f in session_files(tag, a):
            for n, line in enumerate(open(f)):
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                m = e.get('message') or {}
                if m.get('role') == 'assistant' and isinstance(m.get('content'), list):
                    for x in m['content']:
                        if x.get('type') == 'tool_use':
                            cmd = json.dumps(x.get('input'), ensure_ascii=False)
                            if SUSPICIOUS.search(cmd):
                                sus.append((os.path.basename(f), n, cmd[:200]))
                if m.get('role') != 'user':
                    continue
                c = m.get('content')
                parts = c if isinstance(c, list) else [{'type': 'text', 'text': str(c)}]
                for x in parts:
                    if x.get('type') == 'tool_result':
                        y = x.get('content')
                        t = ' '.join(z.get('text', '') for z in y if isinstance(z, dict)) if isinstance(y, list) else str(y)
                    elif x.get('type') == 'text':
                        t = x.get('text', '')
                    else:
                        continue
                    hits += [(os.path.basename(f), n, k, v) for k, v in markers.hard(markers.find(t))]
        for f in codex_session_files(run, a):          # agents run by codex: session records live under their own CODEX_HOME
            h, su = audit_codex_file(f, markers)
            hits += h
            sus += su
        rep[a] = {'leaks': hits[:50], 'n_leaks': len(hits), 'egress_denied': deny.get(a, [])[:50],
                  'suspicious_commands': sus[:50], 'clean': not hits and not deny.get(a)}
    json.dump(rep, open(f'{run}/audit.json', 'w'), ensure_ascii=False, indent=1)
    return rep
