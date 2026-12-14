"""Cache the public runner-detail responses used for RBAN split exports."""

import json
import re
import shutil
import subprocess
import time
from decimal import Decimal
from urllib.parse import quote
from uuid import uuid4

if __package__:
    from .rban import SITE, fetch, public_api_key, save_file
else:
    from rban import SITE, fetch, public_api_key, save_file


def split_columns(event, standings, raw_dir):
    details = runner_details(event, standings, raw_dir)
    distances = set()
    by_bib = {}
    for bib, detail in details.items():
        if detail['paceUnit'] != 'min/km':
            raise ValueError(f'Unexpected pace unit for bib {bib}: {detail["paceUnit"]}')
        points = {}
        for split in detail['splits']:
            point = 'finish'
            if not split['isFinish']:
                match = re.fullmatch(r'Split\s*@\s*(\d+(?:\.\d+)?)\s*km', split['name'], re.IGNORECASE)
                if not match:
                    raise ValueError(f'Unrecognized split for bib {bib}: {split["name"]}')
                point = Decimal(match[1])
                distances.add(point)
            if point in points:
                raise ValueError(f'Duplicate split for bib {bib}: {split["name"]}')
            points[point] = (split['chipTime'], split['pace'])
        by_bib[bib] = points

    checkpoints = sorted(distances)
    prefixes = [f'split_{format(point.normalize(), "f").replace(".", "_")}km' for point in checkpoints]
    headers = ['bib']
    for prefix in [*prefixes, 'finish']:
        headers.extend([f'{prefix}_chip_time', f'{prefix}_pace_min_per_km'])

    values = {}
    for bib, points in by_bib.items():
        row = [bib]
        for point in [*checkpoints, 'finish']:
            row.extend(points.get(point, ('', '')))
        values[bib] = row
    return headers, values


def runner_details(event, standings, raw_dir):
    directory = raw_dir / f'{event.snapshot_prefix}-runners'
    targets = {}
    for race, runners in standings.items():
        for runner in runners:
            bib = str(runner['bib'])
            if not re.fullmatch(r'[A-Za-z0-9_-]+', bib) or bib in targets:
                raise ValueError(f'Invalid or duplicate bib in the standings: {bib}')
            targets[bib] = (race, directory / f'{bib}.json')

    missing = [bib for bib, (_, path) in targets.items() if not path.is_file()]
    if missing:
        directory.mkdir(parents=True, exist_ok=True)
        print(f'Downloading splits for {len(missing):,} bibs ({len(targets) - len(missing):,} cached)', flush=True)
        download_details(event, targets, missing)

    return {
        bib: read_detail(path, event.id, race, bib)
        for bib, (race, path) in targets.items()
    }


def read_detail(path, event_id, race, bib):
    detail = json.loads(path.read_bytes())
    if (
        str(detail['eventId']) != event_id
        or str(detail['raceId']) != race
        or str(detail['bib']) != bib
        or not isinstance(detail['splits'], list)
    ):
        raise ValueError(f'Unexpected runner-detail response for bib {bib} ({path})')
    return detail


def download_details(event, targets, missing):
    key = public_api_key(event)
    base = f'{SITE}/api/Results/{event.id}/runner'
    curl = shutil.which('curl.exe') or shutil.which('curl')
    batch_size = 24
    for start in range(0, len(missing), batch_size):
        batch = missing[start:start + batch_size]
        started = time.monotonic()
        if curl:
            download_batch(curl, base, key, event.id, targets, batch)
        else:
            for bib in batch:
                race, path = targets[bib]
                pending = path.with_suffix(f'.{uuid4().hex}.download')
                try:
                    save_file(pending, fetch(f'{base}/{quote(bib)}', key))
                    read_detail(pending, event.id, race, bib)
                    pending.replace(path)
                finally:
                    pending.unlink(missing_ok=True)
        completed = start + len(batch)
        if completed % (batch_size * 10) == 0 or completed == len(missing):
            print(f'Downloaded {completed:,} of {len(missing):,} runner details', flush=True)
        if completed < len(missing):
            # Start no more than 240 runner requests per minute across batches.
            time.sleep(max(0, len(batch) / 4 - (time.monotonic() - started)))


def download_batch(curl, base, key, event_id, targets, bibs):
    # Limit concurrency and let curl honor Retry-After on transient failures.
    config = []
    pending_files = {}
    batch_id = uuid4().hex
    for bib in bibs:
        _, path = targets[bib]
        pending_files[bib] = path.with_suffix(f'.{batch_id}.download')
        output = pending_files[bib].as_posix()
        config.append('\n'.join([
            'fail', 'silent', 'show-error', 'retry = 2', 'retry-max-time = 60', 'max-time = 30',
            f'header = "x-api-key: {key}"',
            f'url = {json.dumps(f"{base}/{quote(bib)}")}',
            f'output = {json.dumps(output, ensure_ascii=False)}',
        ]))
    response = subprocess.run(
        [curl, '--disable', '--parallel', '--parallel-max', '6', '--fail-early', '--config', '-'],
        input='\nnext\n'.join(config).encode('utf-8'), capture_output=True,
    )
    failures = []
    for bib in bibs:
        race, path = targets[bib]
        pending = pending_files[bib]
        try:
            read_detail(pending, event_id, race, bib)
            pending.replace(path)
        except (OSError, ValueError, KeyError, TypeError):
            failures.append(bib)
        finally:
            pending.unlink(missing_ok=True)
    if failures:
        error = response.stderr.decode(errors='replace').strip().splitlines()
        description = error[-1] if error else 'invalid or missing response'
        raise OSError(f'Could not download {len(failures)} runner details (first bib {failures[0]}): {description}')
