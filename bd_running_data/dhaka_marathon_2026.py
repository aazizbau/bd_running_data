"""Export the four Dhaka International Marathon 2026 standings to one CSV."""

from pathlib import Path

if __package__:
    from .rban import Event, run_export
    from .rban_splits import split_columns
else:
    from rban import Event, run_export
    from rban_splits import split_columns


EVENT = Event(
    id='96217',
    name='Dhaka International Marathon - 2026',
    date='12 Dec 2026',
    races={
        '255693': 'Marathon',
        '255694': 'Half Marathon',
        '255695': '10K General',
        '255696': '10K Veteran',
    },
    snapshot_prefix='dhaka-2026',
    output=Path('data/processed/dhaka_international_marathon_2026_results.csv'),
)


def main():
    run_export(EVENT, enrich=split_columns)


if __name__ == '__main__':
    main()
