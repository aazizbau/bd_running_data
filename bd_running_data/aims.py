"""Extract edition names and dates from configured AIMS race pages."""

import re
from datetime import date
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.request import Request, urlopen


MONTH_NAMES = (
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
)
MONTH_NUMBERS = {name: number for number, name in enumerate(MONTH_NAMES, start=1)}
DATE_PATTERN = re.compile(
    r'\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d{1,2}) ('
    + '|'.join(MONTH_NAMES)
    + r') (\d{4})\b'
)


class RacePage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.editions = {}
        self.heading = None
        self.title_parts = []
        self.details = []
        self.event_section = False
        self.in_title = False

    def _finish_heading(self):
        if self.heading is None:
            return
        match = DATE_PATTERN.search(' '.join(' '.join(self.details).split()))
        if match:
            day, month, year = match.groups()
            event_date = date(int(year), MONTH_NUMBERS[month], int(day)).isoformat()
            self.editions[event_date] = self.heading
        self.heading = None
        self.details = []

    def handle_starttag(self, tag, attrs):
        if tag in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}:
            self._finish_heading()
        if tag in {'h2', 'h3', 'h4'}:
            self.in_title = True
            self.title_parts = []

    def handle_endtag(self, tag):
        if tag not in {'h2', 'h3', 'h4'} or not self.in_title:
            return
        title = ' '.join(''.join(self.title_parts).split())
        if tag in {'h2', 'h3'}:
            self.event_section = title.casefold() in {'forthcoming events', 'past events'}
        elif self.event_section:
            self.heading = title
        self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
        elif self.heading:
            self.details.append(data)

    def close(self):
        super().close()
        self._finish_heading()


def extract_editions(html, source):
    page = RacePage()
    page.feed(html)
    page.close()
    if not page.editions:
        raise ValueError(f"No race editions found at {source['url']}")
    return [
        {
            'series': source['series'],
            'name': name,
            'date': event_date,
            'city': source['city'],
            'distances_km': [],
            'source_urls': [source['url']],
        }
        for event_date, name in page.editions.items()
    ]


def download_page(url):
    request = Request(url, headers={'User-Agent': 'bd-running-data/0.1'})
    try:
        with urlopen(request, timeout=20) as response:
            return response.read().decode(response.headers.get_content_charset() or 'utf-8')
    except (URLError, TimeoutError) as exc:
        raise OSError(f'Could not download {url}: {exc}') from exc
