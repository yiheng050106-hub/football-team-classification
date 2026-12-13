"""Collect the capture catalog from the public TeamTrack project page."""
import hashlib
import json
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

SOURCE = 'https://atomscott.github.io/TeamTrack/'
HTML = Path('data/raw/teamtrack-project.html')
SNAPSHOT = Path('data/run/auxiliary.json')
HEADERS = ('Sport', 'Camera Type', 'Location', 'Device', 'Resolution', 'Minutes', 'Bounding Box Count')


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.table = None
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.table = []
        elif tag == 'tr' and self.table is not None:
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('th', 'td') and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.table.append(tuple(self.row))
            self.row = None
        elif tag == 'table' and self.table is not None:
            self.tables.append(self.table)
            self.table = None


def parse_catalog(html):
    parser = TableParser()
    parser.feed(html)
    table = next((t for t in parser.tables if t and t[0] == HEADERS), None)
    if table is None:
        raise ValueError('Cannot find the TeamTrack capture catalog.')

    def count(value):
        return int(value.replace(',', ''))

    rows = []
    for cells in table[1:]:
        if cells[0] == 'Total':
            totals = (float(cells[-2]), count(cells[-1]))
            break
        sport, camera, location, device, resolution, minutes, boxes = cells
        rows.append(dict(sport=sport, camera=camera, location=location, device=device,
                         resolution=resolution, minutes=float(minutes), boxes=count(boxes)))
    else:
        raise ValueError('Capture catalog has no totals row.')
    expected = (sum(row['minutes'] for row in rows), sum(row['boxes'] for row in rows))
    keys = {(row['sport'], row['camera']) for row in rows}
    if len(rows) != len(keys) or ('Soccer', 'Fisheye') not in keys or expected != totals:
        raise ValueError('Capture catalog rows do not reconcile.')
    return rows


def crawl():
    request = Request(SOURCE, headers={'User-Agent': 'PitchLab/1.0 (academic dataset catalog)'})
    with urlopen(request, timeout=30) as response:
        body = response.read(1024 * 1024 + 1)
        if response.status != 200 or len(body) > 1024 * 1024:
            raise ValueError('Unexpected response from the TeamTrack project page.')
        rows = parse_catalog(body.decode(response.headers.get_content_charset() or 'utf-8'))
    snapshot = dict(url=SOURCE, fetched_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                    sha256=hashlib.sha256(body).hexdigest(), rows=rows)
    HTML.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    HTML.write_bytes(body)
    pending = SNAPSHOT.with_suffix('.tmp')
    pending.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding='utf-8')
    pending.replace(SNAPSHOT)
    print(f'Collected {len(rows)} capture records from {SOURCE}')


if __name__ == '__main__':
    crawl()
