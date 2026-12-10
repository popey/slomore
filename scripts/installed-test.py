#!/usr/bin/env python3
"""Verify installed identity and real CLI behavior using owned piped input."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import yaml

parser = argparse.ArgumentParser()
parser.add_argument('--binary', type=Path, help='Native rehearsal only; default tests the installed snap')
args = parser.parse_args()
recipe = yaml.safe_load(Path('snap/snapcraft.yaml').read_text())
expected = str(recipe['version'])
command = [str(args.binary.resolve())] if args.binary else ['snap', 'run', 'slomore']
results = Path('test-results')
results.mkdir(exist_ok=True)
report = {'passed': False, 'runner': 'native rehearsal' if args.binary else 'strict installed snap', 'checks': []}
base_env = {k: v for k, v in os.environ.items() if not k.startswith('SLOMORE_')}


def run(name, flags=(), data='', env=None, success=True):
    started = time.monotonic()
    p = subprocess.run(command + list(flags), input=data, text=True, capture_output=True, env=dict(base_env, **(env or {})), timeout=15)
    elapsed = time.monotonic() - started
    (results / f'{name}.stdout').write_text(p.stdout)
    (results / f'{name}.stderr').write_text(p.stderr)
    assert (p.returncode == 0) == success, (name, p.returncode, p.stderr)
    report['checks'].append({'name': name, 'exit': p.returncode, 'elapsed_seconds': elapsed})
    return p.stdout, elapsed


try:
    if not args.binary:
        root = Path('/snap/slomore/current')
        assert yaml.safe_load((root / 'meta/snap.yaml').read_text())['version'] == expected
        assert (root / 'usr/share/slomore/source-commit').read_text().strip() == recipe['parts']['slomore']['source-commit']
        report['source_commit'] = recipe['parts']['slomore']['source-commit']
    version, _ = run('version', ['--version'])
    assert version.strip() == 'slomore ' + expected, version
    report['version'] = expected
    help_text, _ = run('help', ['--help'])
    assert all(flag in help_text for flag in ('--seconds-per-line', '--lines-per-second', '--initial-lines'))
    data = 'first\n\nUnicode: café λ\nlast without newline'
    output, _ = run('stdin', ['--lines-per-second', '1000'], data)
    assert output == data + '\n', repr(output)
    assert run('empty', data='')[0] == ''
    lines = ''.join(f'owned line {i}\n' for i in range(6))
    slow_output, slow = run('paced', ['--seconds-per-line', '0.2'], lines)
    assert slow_output == lines and slow >= 1.0, slow
    burst_output, burst = run('initial-lines', ['--seconds-per-line', '0.2', '--initial-lines', '6'], lines)
    assert burst_output == lines and burst < slow - 0.6, (burst, slow)
    env_output, env_elapsed = run('environment-rate', data=lines, env={'SLOMORE_LINES_PER_SECOND': '5'})
    assert env_output == lines and env_elapsed >= 1.0, env_elapsed
    overridden, elapsed = run('cli-precedence', ['--lines-per-second', '1000'], lines, {'SLOMORE_SECONDS_PER_LINE': '1'})
    assert overridden == lines and elapsed < slow + 0.5, (elapsed, slow)
    burst_env, elapsed = run('environment-initial-lines', ['--seconds-per-line', '0.2'], lines, {'SLOMORE_INITIAL_LINES': '6'})
    assert burst_env == lines and elapsed < slow - 0.6, (elapsed, slow)
    for index, flags in enumerate((['--seconds-per-line', '0'], ['--lines-per-second', '-1'], ['--seconds-per-line', 'NaN'], ['--lines-per-second', 'inf'], ['--initial-lines', 'invalid'], ['--seconds-per-line', '1', '--lines-per-second', '1'])):
        assert run(f'invalid-cli-{index}', flags, lines, success=False)[0] == ''
    assert run('invalid-env', data=lines, env={'SLOMORE_SECONDS_PER_LINE': 'invalid'}, success=False)[0] == ''
    report['passed'] = True
finally:
    (results / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
print('Slomore identity, stdin and pacing checks passed')
