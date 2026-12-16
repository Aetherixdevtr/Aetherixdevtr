"""Refresh public data on the profile. Needs only the Python standard library."""
from datetime import date, datetime, timezone, timedelta
from collections import Counter
from urllib.request import Request, urlopen
from pathlib import Path
import html
import json
import re
import os
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = 'https://www.youtube.com/@Aetherixdev'
OWNER = 'Aetherixdevtr'
API = 'https://api.github.com/'
DAY = timedelta(days=1)
TODAY = datetime.now(timezone.utc).date()
MONDAY = TODAY - DAY * (TODAY.weekday() + 51 * 7)


def read(url):
    headers = {'User-Agent': 'Aetherix-profile/1.0', 'Accept-Language': 'en'}
    if url.startswith(API) and os.getenv('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    with urlopen(Request(url, headers=headers), timeout=18) as response:
        return response.read(6000000).decode('utf-8')


def channel_id():
    saved = os.getenv('YOUTUBE_CHANNEL_ID', '').strip()
    if saved:
        if not re.fullmatch(r'UC[\w-]{22}', saved, re.ASCII):
            raise ValueError('Invalid channel ID')
        return saved
    page = html.unescape(read(CHANNEL))
    patterns = [r'feeds/videos\.xml\?channel_id=(UC[\w-]{22})',
                r'"externalId"\s*:\s*"(UC[\w-]{22})"',
                r'itemprop="channelId"\s+content="(UC[\w-]{22})"']
    for pattern in patterns:
        match = re.search(pattern, page, re.ASCII)
        if match:
            return match[1]
    raise ValueError('Set the YOUTUBE_CHANNEL_ID repository variable for @Aetherixdev')


def video_row(feed, channel):
    root = ET.fromstring(feed)
    ns = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
    if root.findtext('yt:channelId', namespaces=ns) != channel:
        raise ValueError('Unexpected channel')
    items = {}
    for entry in root.findall('a:entry', ns):
        video = entry.findtext('yt:videoId', '', ns)
        title = ' '.join(entry.findtext('a:title', '', ns).split())
        if not title or not re.fullmatch(r'[A-Za-z0-9_-]{11}', video):
            continue
        items[video] = (entry.findtext('a:published', '', ns), title)
    if not items:
        raise ValueError('No videos found')
    cells = []
    for video, (_, title) in sorted(items.items(), key=lambda pair: pair[1][0], reverse=True)[:3]:
        title = html.escape(title if len(title) <= 76 else title[:73].rstrip() + '…')
        cells.append(f'    <td width="{100//min(3,len(items))}%" valign="top">'
                     f'<a href="https://www.youtube.com/watch?v={video}">'
                     f'<img src="https://i.ytimg.com/vi/{video}/mqdefault.jpg" width="100%" alt="">'
                     f'<br><strong>{title}</strong></a></td>')
    return '<table>\n  <tr>\n' + '\n'.join(cells) + '\n  </tr>\n</table>\n\n' + (
        f'[More videos on YouTube ↗]({CHANNEL})')


def update_videos():
    channel = channel_id()
    feed = read('https://www.youtube.com/feeds/videos.xml?channel_id=' + channel)
    md = ROOT / 'README.md'
    before, start, rest = md.read_text().partition('<!-- videos:start -->')
    _, end, after = rest.partition('<!-- videos:end -->')
    if not start or not end:
        raise ValueError('Video block missing')
    md.write_text(before + start + '\n' + video_row(feed, channel) + '\n' + end + after)


def pages(endpoint):
    for i in range(1, 101):
        data = json.loads(read(API + endpoint + '&per_page=100&page=' + str(i)))
        if not isinstance(data, list):
            raise ValueError('Invalid GitHub response')
        yield from data
        if len(data) < 100:
            return
    raise ValueError('GitHub pagination limit')


def public_history():
    repos = [r['full_name'] for r in pages(f'users/{OWNER}/repos?type=owner')
             if not r['private'] and r['owner']['login'] == OWNER and not r['fork']]
    if not repos:
        raise ValueError('No public repositories')
    commits = []
    for repo in repos:
        try:
            records = pages(f'repos/{repo}/commits?since={MONDAY}T00:00:00Z')
            for row in records:
                if (row.get('author') or {}).get('type') == 'Bot':
                    continue
                if row['commit']['author']['name'].endswith('[bot]'):
                    continue
                commits.append(dict(sha=row['sha'], date=row['commit']['committer']['date']))
        except Exception as exc:
            if getattr(exc, 'code', None) != 409:
                raise
    return dict(repos=repos, commits=commits)


def activity(data):
    dates = {c['sha']:datetime.fromisoformat(c['date'].replace('Z', '+00:00')).astimezone(timezone.utc).date()
             for c in data['commits']}
    days = Counter(d for d in dates.values() if MONDAY <= d <= TODAY)
    longest = streak = 0
    prev = None
    for d in sorted(days):
        streak = streak + 1 if prev and d-prev == DAY else 1
        longest = max(longest, streak)
        prev = d
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 260" width="900" height="260">',
             '<title>Public repositories · Weekly commit activity · Excludes bots and duplicate commits</title>',
             '<rect width="900" height="260" rx="14" fill="#0d0b1a"/>',
             '<g font-family="Arial,Helvetica,sans-serif" fill="#ede9fe">']
    for x, val, label in [(33,len(data['repos']),'Public repos'),(242,sum(days.values()),'Commits'),
                          (451,len(days),'Active days'),(660,longest,'Best streak')]:
        lines.append(f'<text x="{x}" y="43" font-weight="bold" font-size="28">{val}</text>'
                     f'<text x="{x}" y="67" fill="#c5b7e4" font-size="17">{label}</text>')
    positions = []
    for i in range(364):
        d = MONDAY + i*DAY
        x, y = 34+16*(i//7), 89+16*(i%7)
        if d > TODAY:
            continue
        amount = days[d]
        color = ['#28213f','#9260dc','#b792f7','#ff8a35','#ffd4ac'][min(4,amount)]
        lines.append(f'<rect x="{x}" y="{y}" width="13" height="13" rx="3" fill="{color}"/>')
        if amount:
            positions.append((x+6.5,y+6.5))
    lines.append(f'<text x="34" y="235" font-size="16" fill="#c5b7e4">52 weeks · {MONDAY:%b %Y} – {TODAY:%b %Y}</text>')
    lines.append('<text x="865" y="235" text-anchor="end" font-size="16" fill="#c5b7e4">Public commits across repositories</text></g>')
    if len(positions)>1:
        route='M'+' L'.join(f'{x} {y}' for x,y in positions+positions[-2::-1])
        lines.append('<style>.snake{display:none}@media (prefers-reduced-motion:no-preference){.snake{display:inline}}</style><g class="snake">')
        for n in range(7, -1, -1):
            radius = 6.4 - n*.43
            lines.append(f'<circle r="{radius}" opacity="{1-n*.11:.2f}" fill="{"#ff8a35" if n else "#fff2d3"}">'
                         f'<animateMotion dur="28s" begin="{-1+n*.14:.2f}s" repeatCount="indefinite" path="{route}"/></circle>')
        lines.append('</g>')
    return '\n'.join(lines+['</svg>', ''])


if __name__ == '__main__':
    try:
        update_videos()
    except Exception as exc:
        print(f'::warning::Video list unchanged — {exc}')
    try:
        svg = activity(public_history())
        ET.fromstring(svg)
        (ROOT/'assets/activity.svg').write_text(svg)
    except Exception as exc:
        print(f'::warning::Activity unchanged — {exc}')
