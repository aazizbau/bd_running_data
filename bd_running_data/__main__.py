"""Run the Bangladesh running event pipeline from the repository root."""

import argparse
import json
from collections import Counter
from pathlib import Path

from .aims import download_page, extract_editions


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_text(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding='utf-8')


def collect_events(sources, seed, snapshots=None):
    events = {(event['series'], event['date']): event.copy() for event in seed}
    for source in sources:
        filename = f"{source['series']}.html"
        if snapshots is None:
            html = download_page(source['url'])
            write_text(Path('data/raw') / filename, html)
        else:
            html = (snapshots / filename).read_text(encoding='utf-8')
        for event in extract_editions(html, source):
            key = event['series'], event['date']
            if key in events:
                urls = events[key]['source_urls'] + event['source_urls']
                events[key]['source_urls'] = list(dict.fromkeys(urls))
            else:
                events[key] = event
    return sorted(events.values(), key=lambda event: (event['date'], event['series']))


def build_report(events, mode):
    by_year = Counter(event['date'][:4] for event in events)
    by_city = Counter(event['city'] for event in events)
    by_distance = Counter(
        distance for event in events for distance in set(event['distances_km'])
    )
    missing_distances = sum(not event['distances_km'] for event in events)
    lines = [
        '# Bangladesh running events',
        '',
        f'Dataset mode: {mode}',
        f'\nRace editions: {len(events)}',
        f'\nEditions without recorded distances: {missing_distances}',
        '',
    ]
    for heading, counts in [('Year', by_year), ('City', by_city), ('Distance (km)', by_distance)]:
        lines.extend([f'## By {heading.lower()}', '', f'| {heading} | Editions |', '| --- | ---: |'])
        lines.extend(f'| {value} | {count} |' for value, count in sorted(counts.items()))
        lines.append('')
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    input_mode = parser.add_mutually_exclusive_group()
    input_mode.add_argument('--live', action='store_true', help='Download configured AIMS pages')
    input_mode.add_argument('--from-html', type=Path, help='Extract from a directory of saved pages')
    args = parser.parse_args()

    mode = 'Historical seed'
    if args.live:
        mode = 'Live AIMS pages'
    elif args.from_html is not None:
        mode = 'Saved AIMS pages'
    try:
        sources = []
        if args.live or args.from_html is not None:
            sources = read_json(Path('config/sources.json'))
        seed = read_json(Path('data/seed/events.json'))
        events = collect_events(sources, seed, args.from_html)
        dataset = json.dumps(events, ensure_ascii=False, indent=2) + '\n'
        write_text(Path('data/processed/events.json'), dataset)
        write_text(Path('reports/summary.md'), build_report(events, mode))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'Pipeline failed: {exc}\n')
    print(f'Wrote {len(events)} race editions to data/processed/events.json and reports/summary.md')


if __name__ == '__main__':
    main()
