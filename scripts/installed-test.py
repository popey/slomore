#!/usr/bin/env python3
"""Verify installed identity and real CLI behavior using owned piped input."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import time


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def recipe_identity(recipe):
    version = str(recipe['version'])
    source = recipe['parts']['slomore']['source-commit']
    match = re.fullmatch(r'\d+(?:\.\d+)+-\d+-g([0-9a-f]{7,40})', version)
    require(match is not None and re.fullmatch(r'[0-9a-f]{40}', source),
            'expected a development version and full source commit')
    require(source.startswith(match[1]), 'version hash does not match the pinned source commit')
    versions = [entry['SLOMORE_BUILD_VERSION']
                for entry in recipe['parts']['slomore'].get('build-environment', [])
                if 'SLOMORE_BUILD_VERSION' in entry]
    require(versions == [version], 'exactly one SLOMORE_BUILD_VERSION must equal the recipe version')
    return version, source


def verify_metadata(meta, recipe):
    for key in ('name', 'version', 'base', 'confinement', 'grade'):
        require(meta.get(key) == recipe[key], f'installed {key} differs from recipe')


def verify_resumed_pacing(output, lines, elapsed, slow):
    require(output == lines and elapsed >= 0.18 and elapsed < slow - 0.5,
            f'pacing did not resume after the initial burst: elapsed={elapsed}, paced={slow}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', type=Path, help='Native rehearsal only; default tests the installed snap')
    args = parser.parse_args()
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit('Install python3-yaml for both installed and native tests') from exc
    command = [str(args.binary.resolve())] if args.binary else ['snap', 'run', 'slomore']
    results = Path('test-results')
    results.mkdir(exist_ok=True)
    report = {'passed': False, 'runner': 'native rehearsal' if args.binary else 'strict installed snap', 'checks': []}
    base_env = {k: v for k, v in os.environ.items() if not k.startswith('SLOMORE_')}

    def run(name, flags=(), data='', env=None, success=True):
        started = time.monotonic()
        p = subprocess.run(command + list(flags), input=data, text=True, capture_output=True,
                           env=dict(base_env, **(env or {})), timeout=15)
        elapsed = time.monotonic() - started
        (results / f'{name}.stdout').write_text(p.stdout)
        (results / f'{name}.stderr').write_text(p.stderr)
        require((p.returncode == 0) == success, f'{name}: unexpected exit {p.returncode}: {p.stderr}')
        report['checks'].append({'name': name, 'exit': p.returncode, 'elapsed_seconds': elapsed})
        return p.stdout, elapsed

    try:
        recipe = yaml.safe_load(Path('snap/snapcraft.yaml').read_text())
        expected, source = recipe_identity(recipe)
        report.update(version=expected, source_commit=source)
        if not args.binary:
            root = Path('/snap/slomore/current')
            verify_metadata(yaml.safe_load((root / 'meta/snap.yaml').read_text()), recipe)
            require((root / 'usr/share/slomore/source-commit').read_text().strip() == source,
                    'installed source receipt differs from pinned source')
        version, _ = run('version', ['--version'])
        require(version.strip() == 'slomore ' + expected, f'CLI version mismatch: {version!r}')
        help_text, _ = run('help', ['--help'])
        require(all(flag in help_text for flag in ('--seconds-per-line', '--lines-per-second', '--initial-lines')),
                'expected CLI options missing from help')
        data = 'first\n\nUnicode: café λ\nlast without newline'
        output, _ = run('stdin', ['--lines-per-second', '1000'], data)
        require(output == data + '\n', f'stdin output mismatch: {output!r}')
        require(run('empty', data='')[0] == '', 'empty input produced output')
        lines = ''.join(f'owned line {i}\n' for i in range(6))
        slow_output, slow = run('paced', ['--seconds-per-line', '0.2'], lines)
        require(slow_output == lines and slow >= 1.0, f'normal pacing failed: {slow}')
        burst_output, burst = run('initial-lines', ['--seconds-per-line', '0.2', '--initial-lines', '6'], lines)
        require(burst_output == lines and burst < slow - 0.6, f'initial burst was paced: {burst}, {slow}')
        # Slomore sleeps after each paced line, including the final line. Seven
        # lines cross the six-line exemption and must retain that final delay.
        resumed_lines = lines + 'owned line 6\n'
        resumed, elapsed = run('initial-lines-resume', ['--seconds-per-line', '0.2', '--initial-lines', '6'], resumed_lines)
        verify_resumed_pacing(resumed, resumed_lines, elapsed, slow)
        env_output, env_elapsed = run('environment-rate', data=lines, env={'SLOMORE_LINES_PER_SECOND': '5'})
        require(env_output == lines and env_elapsed >= 1.0, f'environment pacing failed: {env_elapsed}')
        overridden, elapsed = run('cli-precedence', ['--lines-per-second', '1000'], lines, {'SLOMORE_SECONDS_PER_LINE': '1'})
        require(overridden == lines and elapsed < slow + 0.5, f'CLI did not override environment: {elapsed}, {slow}')
        burst_env, elapsed = run('environment-initial-lines', ['--seconds-per-line', '0.2'], lines, {'SLOMORE_INITIAL_LINES': '6'})
        require(burst_env == lines and elapsed < slow - 0.6, f'environment burst was paced: {elapsed}, {slow}')
        resumed, elapsed = run('environment-initial-lines-resume', ['--seconds-per-line', '0.2'], resumed_lines,
                               {'SLOMORE_INITIAL_LINES': '6'})
        verify_resumed_pacing(resumed, resumed_lines, elapsed, slow)
        for index, flags in enumerate((['--seconds-per-line', '0'], ['--lines-per-second', '-1'], ['--seconds-per-line', 'NaN'], ['--lines-per-second', 'inf'], ['--initial-lines', 'invalid'], ['--seconds-per-line', '1', '--lines-per-second', '1'])):
            require(run(f'invalid-cli-{index}', flags, lines, success=False)[0] == '', 'invalid CLI input produced stdout')
        require(run('invalid-env', data=lines, env={'SLOMORE_SECONDS_PER_LINE': 'invalid'}, success=False)[0] == '',
                'invalid environment produced stdout')
        report['passed'] = True
    finally:
        (results / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(('Native CLI' if args.binary else 'Installed identity and CLI') + ' stdin and pacing checks passed')


if __name__ == '__main__':
    main()
