"""Export the four Dhaka International Marathon 2026 standings to one CSV."""

import argparse
import csv
import io
import json
import re
import ssl
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import Request, urlopen


EVENT_NAME = 'Dhaka International Marathon - 2026'
EVENT_DATE = '12 Dec 2026'
EVENT_ID = '96217'
SITE = 'https://rbantimingsolutions.com'
RACES = {
    '255693': 'Marathon',
    '255694': 'Half Marathon',
    '255695': '10K General',
    '255696': '10K Veteran',
}
RAW_DIR = Path('data/raw')
OUTPUT = Path('data/processed/dhaka_international_marathon_2026_results.csv')
CATEGORIES_FILE = 'dhaka-2026-categories.json'
RESULT_FIELDS = {
    'runner_name': 'fullName',
    'rank': 'rank',
    'sex': 'sex',
    'chip_time': 'chipTime',
    'gun_time': 'gunTime',
}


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


def download_sources(race_files):
    page = fetch(f'{SITE}/results/{EVENT_ID}?race={next(iter(RACES))}')
    client = re.search(rb'href="(/assets/apiClient-[\w-]+\.js)"', page)
    if not client:
        raise ValueError('Could not find the timing site’s public API client')
    bundle = fetch(f'{SITE}{client[1].decode("ascii")}')
    key = re.search(rb'\bPUBLIC-[0-9a-f-]+\b', bundle)
    if not key:
        raise ValueError('Could not find the public results API key')
    api_key = key[0].decode('ascii')
    sources = {
        CATEGORIES_FILE: fetch(f'{SITE}/api/Event/GetEventRaceCategoriesByEventID/{EVENT_ID}', api_key),
    }
    for race, filename in race_files.items():
        sources[filename] = fetch(f'{SITE}/api/Results/race/{race}', api_key)
    return sources


def compile_csv(sources, race_files):
    categories = json.loads(sources[CATEGORIES_FILE])
    if not isinstance(categories, list) or any(
        str(category['event_id']) != EVENT_ID for category in categories
    ):
        raise ValueError('The category feed did not match the requested event')
    labels = {str(category['race_id']): category['race_name'] for category in categories}
    if labels != RACES:
        raise ValueError('The category feed did not match the four expected races')

    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(['event_name', 'event_date', 'run_category', *RESULT_FIELDS])
    counts = {}
    for race, filename in race_files.items():
        runners = json.loads(sources[filename])
        label = labels[race]
        if not isinstance(runners, list) or not runners:
            raise ValueError(f'No standings found for {label}')
        if len({runner['bib'] for runner in runners}) != len(runners):
            raise ValueError(f'Duplicate bibs in the {label} standings')
        for runner in runners:
            results = [runner[field] for field in RESULT_FIELDS.values()]
            writer.writerow([EVENT_NAME, EVENT_DATE, label, *results])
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Download all standings again')
    parser.add_argument('--raw-dir', type=Path, default=RAW_DIR, help='Directory for source JSON files')
    parser.add_argument('--output', type=Path, default=OUTPUT, help='Combined CSV path')
    args = parser.parse_args()

    race_files = {race: f'dhaka-2026-race-{race}.json' for race in RACES}
    files = [CATEGORIES_FILE, *race_files.values()]
    download = args.refresh or not all((args.raw_dir / name).is_file() for name in files)
    try:
        if download:
            sources = download_sources(race_files)
        else:
            sources = {name: (args.raw_dir / name).read_bytes() for name in files}
        csv_bytes, counts = compile_csv(sources, race_files)
        if download:
            for name, content in sources.items():
                save_file(args.raw_dir / name, content)
        save_file(args.output, csv_bytes)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'Results export failed: {exc}\n')

    for label, count in counts.items():
        print(f'{label}: {count:,}')
    print(f'Wrote {sum(counts.values()):,} results to {args.output}')


if __name__ == '__main__':
    main()
