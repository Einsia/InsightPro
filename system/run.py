#!/usr/bin/env python3
"""Select a complete InsightPro condition and invoke its native runtime."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
CONDITIONS = ('single-full', 'single-api', 'multi-full', 'multi-api')


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in CONDITIONS:
        print('Usage: python system/run.py {' + ','.join(CONDITIONS) + '} <action> [options]')
        print('Actions: check, prepare, run, status, export, prepare-review, blueprint')
        print('Generation model: --model ID [--effort LEVEL] [--base-url URL]  (default gpt-6-astra / xhigh)')
        return 0 if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help') else 2
    env = os.environ.copy()
    env['INSIGHTPRO_CURRENT_SYSTEM'] = str(ROOT/'system'/sys.argv[1])
    env.setdefault('INSIGHTPRO_CODEX_RAW_BIN', shutil.which('codex') or 'codex')
    env.setdefault('INSIGHTPRO_PY_PREFIX', sys.base_prefix)
    env.setdefault('INSIGHTPRO_SCRATCH', str(ROOT/'.scratch'))
    if env.get('INSIGHTPRO_GPT_PROFILE_FILE'):
        env['INSIGHTPRO_CODEX_ENV_FILE'] = env['INSIGHTPRO_GPT_PROFILE_FILE']
    Path(env['INSIGHTPRO_SCRATCH']).mkdir(parents=True, exist_ok=True)
    args=sys.argv[2:]
    # Generation model (default gpt-6-astra / xhigh on the configured endpoint); see README "Generation models".
    for flag, var in (('--model', 'INSIGHTPRO_GENERATION_MODEL'), ('--effort', 'INSIGHTPRO_GENERATION_EFFORT'),
                      ('--base-url', 'INSIGHTPRO_GENERATION_BASE_URL')):
        while flag in args:
            i = args.index(flag)
            if i + 1 >= len(args):
                print(flag + ' needs a value'); return 2
            env[var] = args[i + 1]; del args[i:i + 2]
    entry='cli.py'
    if args and args[0]=='blueprint':entry='blueprint_cli.py';args=args[1:]
    return subprocess.call([sys.executable, '-B', str(ROOT/'system/runtime'/entry), *args], env=env)


if __name__ == '__main__':
    raise SystemExit(main())
