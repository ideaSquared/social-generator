"""How trendy a topic is in the UK now: Google searches over the past year, and news stories in the past 30 days.

    python -X utf8 .claude/skills/talking-scripts/trends.py topics.txt trends.json

topics.txt has one topic to a line: "words people search | words for the news search". Leave out the second part if it is
the same. Finished topics are kept in trends.json, so run it again to fill in any that failed; delete the file to start again.
"""
import email.utils
import http.cookiejar
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

YARDSTICK = 'passkey'  # a small, steady search: a big one, such as "vpn", rounds small topics down to nothing
TRENDS = 'https://trends.google.com/trends/'
FULL = 100             # Google News lists 100 stories at most


def mean(numbers):
    return sum(numbers) / len(numbers)


def change(weeks):
    """The last 4 whole weeks against the whole year, in percent. None if hardly anybody searches for it."""
    if sum(1 for w in weeks if w) < len(weeks) / 2:
        return None
    return round(100 * (mean(weeks[-4:]) / mean(weeks) - 1))


def rate(change, news):
    """HOT, WARM, STEADY or QUIET, by rule and not by feel. Without a change, the news alone decides."""
    moved = change or 0
    if (moved >= 25 and news >= 20) or (news >= 80 and moved > -25):
        return 'HOT'
    if moved >= 25 or news >= 40:
        return 'WARM'
    if news >= 10 or (change is not None and change > -25):
        return 'STEADY'
    return 'QUIET'


def recent(feed, now, days=30):
    """How many stories in a Google News feed are from the past few days."""
    dates = [email.utils.parsedate_to_datetime(p.split('</pubDate>')[0]) for p in feed.split('<pubDate>')[1:]]
    return sum(1 for d in dates if d >= now - timedelta(days=days))


class Google:

    def __init__(self):
        jar = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        self.web = urllib.request.build_opener(jar)
        try:
            self.get(TRENDS + '?geo=GB')
        except OSError:
            pass  # it only sets cookies

    def get(self, url):
        time.sleep(1)
        return self.web.open(url, timeout=20).read().decode('utf-8', 'replace')

    def data(self, page, **values):
        text = self.get(TRENDS + 'api/' + page + '?' + urllib.parse.urlencode({'hl': 'en-GB', 'tz': 0, **values}))
        return json.loads(text[text.index('{'):])

    def weeks(self, *words):
        """Searches in each whole week of the past year, one list for each of the words, all on the same scale."""
        ask = {'comparisonItem': [{'keyword': w, 'geo': 'GB', 'time': 'today 12-m'} for w in words], 'category': 0, 'property': ''}
        found = self.data('explore', req=json.dumps(ask))['widgets']
        line = next(w for w in found if w['id'] == 'TIMESERIES')
        got = self.data('widgetdata/multiline', req=json.dumps(line['request']), token=line['token'])
        whole = [p['value'] for p in got['default']['timelineData'] if not p.get('isPartial')]
        return [list(w) for w in zip(*whole)] or [[0]] * len(words)

    def news(self, words):
        ask = urllib.parse.urlencode({'q': words + ' when:30d', 'hl': 'en-GB', 'gl': 'GB', 'ceid': 'GB:en'})
        return recent(self.get('https://news.google.com/rss/search?' + ask), datetime.now(timezone.utc))


def read(topics):
    """[(words people search, words for the news search)]"""
    rows = [[part.strip() for part in line.split('|')] for line in topics.splitlines() if line.strip()]
    return [(row[0], row[-1]) for row in rows]


def main(topics, out):
    out = Path(out)
    done = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    google, busy = None, set()  # 'news' or 'weeks', once Google says "too many requests": stop asking, never get round it
    for search, words in read(Path(topics).read_text(encoding='utf-8')):
        topic = done.setdefault(search, {})
        asking = 'news'
        try:
            google = google or Google()
            if 'news' not in topic and 'news' not in busy:
                topic['news'] = google.news(words)
                topic['checked'] = datetime.now().date().isoformat()
            asking = 'weeks'
            if 'weeks' not in topic and 'weeks' not in busy:
                topic['weeks'], yardstick = google.weeks(search, YARDSTICK)
                topic['change'] = change(topic['weeks'])
                topic['size'] = round(mean(topic['weeks']) / (mean(yardstick) or 1), 1)
        except (OSError, ValueError, StopIteration) as error:
            print(f'FAILED  {search}: {error}', flush=True)
            if getattr(error, 'code', None) == 429:
                busy.add(asking)
        if 'news' in topic:
            topic['rating'] = rate(topic.get('change'), topic['news'])
            print(f"{topic['rating']:7} {search}: {topic['news']}{'+' if topic['news'] >= FULL else ''} stories, "
                  f"searches {topic.get('change', 'not known yet')}, {topic.get('size', '?')} times '{YARDSTICK}'", flush=True)
        out.write_text(json.dumps(done, indent=1), encoding='utf-8')
    missing = sum('weeks' not in topic or 'news' not in topic for topic in done.values())
    if missing:
        print(f'{missing} not finished. If Google said 429, wait an hour, then run it again: what it has is kept.')
    return 1 if missing else 0


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    sys.exit(main(*sys.argv[1:]))
