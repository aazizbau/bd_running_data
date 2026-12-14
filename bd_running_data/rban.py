"""Read public RBAN race results and export a combined event CSV."""

import argparse
import csv
import io
import json
import re
import ssl
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import Request, urlopen


SITE = 'https://rbantimingsolutions.com'
RAW_DIR = Path('data/raw')
RESULT_FIELDS = {
    'runner_name': 'fullName',
    'rank': 'rank',
    'sex': 'sex',
    'chip_time': 'chipTime',
    'gun_time': 'gunTime',
}


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    date: str
    races: dict[str, str]
    snapshot_prefix: str
    output: Path


def fetch(url, api_key=None):
    headers = {'User-Agent': 'bd-running-data/0.1'}
    if api_key:
        headers['x-api-key'] = api_key
    try:
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            return response.read()
    except (URLError, TimeoutError) as exc:
        if sys.platform == 'win32' and isinstance(getattr(exc, 'reason', None), ssl.SSLCertVerificationError):
            return fetch_with_windows_curl(url, headers)
        raise OSError(f'Could not download {url}: {exc}') from exc


def fetch_with_windows_curl(url, headers):
    # Windows curl can verify the chain using the operating system's TLS stack.
    command = ['curl.exe', '--fail', '--silent', '--show-error', '--location', '--max-time', '30']
    for name, value in headers.items():
        command.extend(['--header', f'{name}: {value}'])
    response = subprocess.run([*command, url], capture_output=True)
    if response.returncode:
        raise OSError(f'Could not download {url}: {response.stderr.decode(errors="replace").strip()}')
    return response.stdout


def public_api_key(event):
    page = fetch(f'{SITE}/results/{event.id}?race={next(iter(event.races))}')
    client = re.search(rb'href="(/assets/apiClient-[\w-]+\.js)"', page)
    if not client:
        raise ValueError('Could not find the timing site’s public API client')
    bundle = fetch(f'{SITE}{client[1].decode("ascii")}')
    key = re.search(rb'\bPUBLIC-[0-9a-f-]+\b', bundle)
    if not key:
        raise ValueError('Could not find the public results API key')
    return key[0].decode('ascii')


def download_sources(event, categories_file, race_files):
    api_key = public_api_key(event)
    sources = {
        categories_file: fetch(f'{SITE}/api/Event/GetEventRaceCategoriesByEventID/{event.id}', api_key),
    }
    for race, filename in race_files.items():
        sources[filename] = fetch(f'{SITE}/api/Results/race/{race}', api_key)
    return sources


def read_standings(event, sources, categories_file, race_files):
    categories = json.loads(sources[categories_file])
    if not isinstance(categories, list) or any(
        str(category['event_id']) != event.id for category in categories
    ):
        raise ValueError('The category feed did not match the requested event')
    labels = {str(category['race_id']): category['race_name'] for category in categories}
    if labels != event.races:
        raise ValueError('The category feed did not match the configured races')

    standings = {}
    for race, filename in race_files.items():
        runners = json.loads(sources[filename])
        label = labels[race]
        if not isinstance(runners, list) or not runners:
            raise ValueError(f'No standings found for {label}')
        if len({runner['bib'] for runner in runners}) != len(runners):
            raise ValueError(f'Duplicate bibs in the {label} standings')
        standings[race] = runners
    return standings


def compile_csv(event, standings, extra_headers=(), extra_values=None):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(['event_name', 'event_date', 'run_category', *RESULT_FIELDS, *extra_headers])
    counts = {}
    for race, runners in standings.items():
        label = event.races[race]
        for runner in runners:
            results = [runner[field] for field in RESULT_FIELDS.values()]
            extra = extra_values[str(runner['bib'])] if extra_values is not None else ()
            writer.writerow([event.name, event.date, label, *results, *extra])
        counts[label] = len(runners)
    return buffer.getvalue().encode('utf-8-sig'), counts


def save_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def run_export(event, enrich=None):
    parser = argparse.ArgumentParser(description=f'Export {event.name} standings to one CSV.')
    parser.add_argument('--refresh', action='store_true', help='Download all standings again')
    parser.add_argument('--raw-dir', type=Path, default=RAW_DIR, help='Directory for source JSON files')
    parser.add_argument('--output', type=Path, default=event.output, help='Combined CSV path')
    args = parser.parse_args()

    categories_file = f'{event.snapshot_prefix}-categories.json'
    race_files = {race: f'{event.snapshot_prefix}-race-{race}.json' for race in event.races}
    files = [categories_file, *race_files.values()]
    download = args.refresh or not all((args.raw_dir / name).is_file() for name in files)
    try:
        if download:
            sources = download_sources(event, categories_file, race_files)
        else:
            sources = {name: (args.raw_dir / name).read_bytes() for name in files}
        standings = read_standings(event, sources, categories_file, race_files)
        if download:
            for name, content in sources.items():
                save_file(args.raw_dir / name, content)
        extra = enrich(event, standings, args.raw_dir) if enrich is not None else ((), None)
        csv_bytes, counts = compile_csv(event, standings, *extra)
        save_file(args.output, csv_bytes)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'Results export failed: {exc}\n')

    for label, count in counts.items():
        print(f'{label}: {count:,}')
    print(f'Wrote {sum(counts.values()):,} results to {args.output}')
