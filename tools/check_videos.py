# -*- coding: utf-8 -*-
"""كل فيديو اتنشر على القناة لازم يكون له صفحة على الموقع.

المصدر: فيد المدونة (فيه لينك يوتيوب في كل مقال) — فيد يوتيوب بيرجّع 503 من عندنا.
القاعدة: الفحص بيفشل لو فيديو له مقال جديد (آخر ٤٨ ساعة) وملهوش صفحة.
القديم بيتطبع كتحذير، مش فشل، لأن الفجوات التاريخية معروفة.
صفر مدخلات = فشل، مش نجاح."""
import io, os, re, sys, json, datetime, urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEED = 'https://little-hearts-world-tv.blogspot.com/feeds/posts/default?alt=json&max-results=500'
WINDOW_H = 48

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (check_videos)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.getcode(), r.read().decode('utf-8', 'replace')

def main():
    try:
        code, body = fetch(FEED)
    except Exception as e:
        print('FAIL: مش قادر أقرا فيد المدونة:', e)
        return 2
    print('feed: HTTP %d · %d bytes' % (code, len(body.encode())))
    if code != 200 or len(body) < 2000:
        print('FAIL: رد مش صالح — مفيش فحص')
        return 2
    d = json.loads(body)
    entries = d['feed'].get('entry', [])
    total = int(d['feed']['openSearch$totalResults']['$t'])
    print('posts read: %d (feed total %d)' % (len(entries), total))
    if not entries:
        print('FAIL: صفر مقالات — مفيش فحص')
        return 2

    now = datetime.datetime.now(datetime.timezone.utc)
    vid = {}
    for e in entries:
        html = e.get('content', {}).get('$t', '') or ''
        title = e['title']['$t']
        pub = datetime.datetime.fromisoformat(e['published']['$t'].replace('Z', '+00:00'))
        ids = set(re.findall(r'youtube\.com/(?:shorts|embed)/([A-Za-z0-9_-]{11})', html))
        ids |= set(re.findall(r'youtube\.com/watch\?v=([A-Za-z0-9_-]{11})', html))
        for v in ids:
            prev = vid.get(v)
            if prev is None or pub > prev[1]:
                vid[v] = (title, pub)

    pages = set()
    for f in os.listdir(REPO):
        if f.endswith('.html'):
            html = io.open(os.path.join(REPO, f), encoding='utf-8').read()
            pages.update(re.findall(r'youtube\.com/embed/([A-Za-z0-9_-]{11})', html))

    print('videos in posts: %d · video pages on disk: %d' % (len(vid), len(pages)))
    missing = [(v, t, p) for v, (t, p) in vid.items() if v not in pages]
    fresh = [(v, t, p) for v, t, p in missing if (now - p).total_seconds() < WINDOW_H * 3600]
    old = [(v, t, p) for v, t, p in missing if (now - p).total_seconds() >= WINDOW_H * 3600]

    print('missing pages: %d (جديد %d · قديم %d)' % (len(missing), len(fresh), len(old)))
    for v, t, p in sorted(fresh, key=lambda x: x[2], reverse=True):
        print('  FAIL %s · %s · نُشر %s' % (v, t[:50], p.strftime('%Y-%m-%dT%H:%MZ')))
    for v, t, p in sorted(old, key=lambda x: x[2], reverse=True):
        print('  warn %s · %s · نُشر %s' % (v, t[:50], p.strftime('%Y-%m-%dT%H:%MZ')))
    if fresh:
        print('FAIL: فيديو جديد من غير صفحة')
        return 1
    print('OK: مفيش فيديو جديد من غير صفحة')
    return 0

if __name__ == '__main__':
    sys.exit(main())
