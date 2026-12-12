"""Export the four AIBA Sylhet National Marathon standings to one CSV."""

from pathlib import Path

if __package__:
    from .rban import Event, run_export
else:
    from rban import Event, run_export


EVENT = Event(
    id='95674',
    name='AIBA Sylhet National Marathon',
    date='13 Nov 2026',
    races={
        '254356': 'AIBA Sylhet National Marathon - 21.1K',
        '254361': 'AIBA Sylhet National Marathon - 10K',
        '254362': 'AIBA Sylhet National Marathon - 10K (Students)',
        '254363': 'AIBA Sylhet National Marathon - 1K',
    },
    snapshot_prefix='aiba-sylhet-2026',
    output=Path('data/processed/aiba_sylhet_national_marathon_2026_results.csv'),
)


if __name__ == '__main__':
    run_export(EVENT)
