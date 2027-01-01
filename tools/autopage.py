# -*- coding: utf-8 -*-
"""Build a page for any episode published in the last two weeks that has none.

Why this exists: nothing creates a page when a video goes live. A page used to
appear only when an agent got round to writing one, so a video published at
03:30 UTC could sit without a page until the next agent run, and the site
answered 404 in the meantime. The hourly check found the gap; it did not close
it.

This script closes it. It reads the channel's own feed (the authoritative
publish times), and for every video published in the window with no page on
disk it writes a page from the episode's own words: the description YouTube
returns for the video, quoted verbatim and attributed to the video itself. The
page is honest but thin; the fuller page with outside sources replaces it on
the next editorial pass. A thin page beats a 404 in the video -> page -> post
chain, and the coverage workflow keeps the sitemap honest either way.

Exit codes: 0 when there is nothing to do or the pages were written,
2 when the feed cannot be read (zero inputs is a failure, never a pass).
"""
import io, json, os, re, sys, urllib.request, html as H, datetime

UA = 'Mozilla/5.0 (compatible; little-hearts-world page builder)'
SITE = 'https://msalah3003-blip.github.io/little-hearts-world/'
CHID = 'UC2NlKF0lTfjAIiQt0AsDnPQ'
FEED = 'https://www.youtube.com/feeds/videos.xml?channel_id=' + CHID
WINDOW_DAYS = 14
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'page_template.html')

AR_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو',
             'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
AR_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en-US,en'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def ar_date(iso):
    d = datetime.datetime.fromisoformat(iso.replace('Z', '+00:00'))
    d = d + datetime.timedelta(hours=2)          # القاهرة
    return '%s %s %s' % (str(d.day).translate(AR_DIGITS), AR_MONTHS[d.month - 1],
                         str(d.year).translate(AR_DIGITS))


def feed_entries():
    xml = fetch(FEED)
    out = []
    for e in re.findall(r'<entry>.*?</entry>', xml, re.S):
        vid = re.search(r'<yt:videoId>([^<]+)</yt:videoId>', e)
        pub = re.search(r'<published>([^<]+)</published>', e)
        title = re.search(r'<title>([^<]*)</title>', e)
        if vid and pub:
            out.append(dict(vid=vid.group(1), iso=pub.group(1),
                            title=H.unescape(title.group(1)) if title else vid.group(1)))
    return out


def description(vid):
    page = fetch('https://www.youtube.com/watch?v=' + vid)
    m = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', page)
    if not m:
        return ''
    try:
        return json.loads('"' + m.group(1) + '"')
    except Exception:
        return ''


def paragraphs(text):
    """The episode's own description as page paragraphs, minus boilerplate."""
    keep = []
    for line in re.split(r'\n+', text):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if re.match(r'^https?://\S+$', line):
            continue
        keep.append(line)
    return keep


def build(vid, title, iso, desc):
    tpl = io.open(TEMPLATE, encoding='utf-8').read()
    lines = paragraphs(desc)
    body = '\n'.join('<p>%s</p>' % H.escape(x) for x in lines) or \
        '<p>%s</p>' % H.escape(title)
    quote = lines[0] if lines else title
    sources = ('<p>الحلقة نفسها بتحكي الحكاية، والاقتباس ده من وصفها على يوتيوب '
               '<a href="https://www.youtube.com/watch?v=%s" target="_blank" rel="noopener">'
               'صفحة الحلقة</a>.</p>\n'
               '<p dir="ltr" lang="en" style="margin:0 0 16px;padding:10px 14px;'
               'border-inline-start:3px solid rgba(255,122,89,.55);color:#E8E4DF;'
               'font-size:.95rem;line-height:1.7;text-align:left">«%s»</p>'
               % (vid, H.escape(quote)))
    plain = ' '.join(lines) or title
    descr = plain if len(plain) <= 155 else plain[:152].rsplit(' ', 1)[0] + '…'
    ld = {"@context": "https://schema.org", "@type": "VideoObject", "name": title,
          "description": descr,
          "thumbnailUrl": ["https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid],
          "embedUrl": "https://www.youtube.com/embed/%s" % vid,
          "contentUrl": "https://www.youtube.com/watch?v=%s" % vid,
          "uploadDate": iso, "inLanguage": "ar",
          "publisher": {"@type": "Organization", "name": "عالم القلوب الصغيرة", "url": SITE},
          "mainEntityOfPage": {"@type": "WebPage", "@id": SITE + vid + ".html"}}
    return (tpl.replace('{{VID}}', vid).replace('{{TITLE}}', H.escape(title))
               .replace('{{DESC}}', H.escape(descr))
               .replace('{{DATE_ISO}}', iso).replace('{{DATE_AR}}', ar_date(iso))
               .replace('{{BODY}}', body).replace('{{SOURCES}}', sources)
               .replace('{{LD}}', json.dumps(ld, ensure_ascii=False, indent=1)))


def sitemap_add(vid, iso):
    p = 'sitemap.xml'
    if not os.path.exists(p):
        return False
    xml = io.open(p, encoding='utf-8').read()
    url = SITE + vid + '.html'
    if url in xml:
        return False
    day = iso[:10]
    entry = '<url><loc>%s</loc><lastmod>%s</lastmod></url>\n' % (url, day)
    xml = xml.replace('</urlset>', entry + '</urlset>', 1)
    io.open(p, 'w', encoding='utf-8').write(xml)
    return True


def main():
    try:
        entries = feed_entries()
    except Exception as e:
        sys.exit('::error::could not read the channel feed: %s' % e)
    if not entries:
        sys.exit('::error::the channel feed returned no videos (zero inputs is a failure)')
    print('feed entries: %d' % len(entries))
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=WINDOW_DAYS)
    made = []
    for e in entries:
        d = datetime.datetime.fromisoformat(e['iso'].replace('Z', '+00:00'))
        if d < cutoff:
            continue
        path = e['vid'] + '.html'
        if os.path.exists(path):
            continue
        desc = ''
        try:
            desc = description(e['vid'])
        except Exception as ex:
            print('  description unavailable for %s (%s); using the title' % (e['vid'], ex))
        io.open(path, 'w', encoding='utf-8').write(build(e['vid'], e['title'], e['iso'], desc))
        added = sitemap_add(e['vid'], e['iso'])
        made.append(e['vid'])
        print('  built %s (%d bytes, sitemap %s) · %s'
              % (path, os.path.getsize(path), 'updated' if added else 'already there', e['title'][:40]))
    print('pages built: %d' % len(made))
    if made:
        print('::notice::auto-built pages for %d video(s) that had none: %s'
              % (len(made), ' '.join(made)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
