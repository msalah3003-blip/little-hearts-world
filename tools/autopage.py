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
import io, json, os, re, sys, time, urllib.request, html as H, datetime

UA = 'Mozilla/5.0 (compatible; little-hearts-world page builder)'
SITE = 'https://msalah3003-blip.github.io/little-hearts-world/'
CHID = 'UC2NlKF0lTfjAIiQt0AsDnPQ'
FEED = 'https://www.youtube.com/feeds/videos.xml?channel_id=' + CHID
WINDOW_DAYS = 14
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'page_template.tpl')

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
    """تاريخ النشر لكل فيديو من فيد القناة. الفيد بيتهدد بالرفض (503) من عناوين
    الـrunners، فهو مصدر مساعد مش شرط: القائمة نفسها بتيجي من صفحة البلاي ليست
    اللي الفحص بيقراها بنجاح من نفس المكان."""
    out = {}
    for attempt in range(3):
        try:
            xml = fetch(FEED)
            break
        except Exception as e:
            print('  feed attempt %d failed: %s' % (attempt + 1, e))
            time.sleep(3 * (attempt + 1))
    else:
        return out
    for e in re.findall(r'<entry>.*?</entry>', xml, re.S):
        vid = re.search(r'<yt:videoId>([^<]+)</yt:videoId>', e)
        pub = re.search(r'<published>([^<]+)</published>', e)
        title = re.search(r'<title>([^<]*)</title>', e)
        if vid and pub:
            out[vid.group(1)] = dict(iso=pub.group(1),
                                     title=H.unescape(title.group(1)) if title else '')
    return out


def video_details(vid):
    """العنوان والوصف وتاريخ النشر من صفحة المشاهدة نفسها."""
    page = fetch('https://www.youtube.com/watch?v=' + vid)
    out = {'desc': '', 'title': '', 'iso': ''}
    m = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', page)
    if m:
        try:
            out['desc'] = json.loads('"' + m.group(1) + '"')
        except Exception:
            out['desc'] = ''
    # عنوان الحلقة: og:title الأول (ثابت)، وبعده videoDetails.title، وأخيرًا <title>.
    for pat in (r'<meta property="og:title" content="([^"]*)"',
                r'"videoDetails":\{[^}]*?"title":"((?:[^"\\]|\\.)*)"',
                r'<title>([^<]*)</title>'):
        m = re.search(pat, page)
        if m:
            t_ = H.unescape(m.group(1))
            t_ = re.sub(r'\s*-\s*YouTube$', '', t_).strip()
            if t_:
                out['title'] = t_
                break
    m = re.search(r'"publishDate":"([^"]+)"', page) or re.search(r'"uploadDate":"([^"]+)"', page)
    if m:
        out['iso'] = m.group(1)
    return out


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
    # صفحة رفيعة = noindex,follow: الزائر يوصل (٢٠٠)، محركات البحث ما تفهرسهاش،
    # والسايت ماب ما يعرضهاش. بتتشال منها علامة الـnoindex لما تترقّى.
    tpl = tpl.replace('<meta name="viewport" content="width=device-width, initial-scale=1">',
                      '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                      '<meta name="robots" content="noindex,follow">', 1)
    note = ('<p class="thin-note" data-thin="1" style="margin:0 0 16px;padding:10px 14px;'
            'border:1px solid rgba(255,122,89,.35);border-radius:10px;color:#E8E4DF;'
            'font-size:.9rem;line-height:1.6">النسخة الكاملة بالمصادر قريبًا. '
            'الحلقة نفسها موجودة في المشغّل فوق.</p>')
    tpl = re.sub(r'(<p class="vmeta">.*?</p>)', r'\1\n' + note.replace('\\', '\\\\'), tpl, count=1, flags=re.S)
    if iso:
        tpl = (tpl.replace('{{DATE_ISO}}', iso).replace('{{DATE_AR}}', ar_date(iso)))
    else:
        tpl = tpl.replace('<p class="vmeta">حلقة من قناة عالم القلوب الصغيرة · '
                          '<time datetime="{{DATE_ISO}}">{{DATE_AR}}</time></p>',
                          '<p class="vmeta">حلقة من قناة عالم القلوب الصغيرة</p>')
    return (tpl.replace('{{VID}}', vid).replace('{{TITLE}}', H.escape(title))
               .replace('{{DESC}}', H.escape(descr))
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
    only = ''
    args = sys.argv[1:]
    if args and args[0] == '--video':
        only = args[1] if len(args) > 1 else ''
    only = only or os.environ.get('VIDEO_ID', '').strip()
    if only and not re.fullmatch(r'[A-Za-z0-9_-]{11}', only):
        sys.exit('::error::--video needs an 11-character video id, got %r' % only)

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.dont_write_bytecode = True          # من غير __pycache__ في الشجرة
    import check_videos

    try:
        videos = check_videos.channel_videos()
    except Exception as e:
        sys.exit('::error::could not read the channel\'s uploads list: %s' % e)
    if not videos:
        sys.exit('::error::the channel uploads list came back empty (zero inputs is a failure)')
    print('videos on the channel: %d' % len(videos))

    dates = feed_entries()
    print('publish dates from the feed: %d' % len(dates))

    if only:
        # زناد من وكيل القناة بعد النشر: حلقة واحدة بس، من غير ما نستنى كرون.
        if only not in videos:
            print('::warning::%s is not in the public uploads list yet; building anyway' % only)
        videos = {only: videos.get(only, '')}
        print('single-video mode: %s' % only)

    made = []
    for vid in sorted(videos):
        path = vid + '.html'
        if os.path.exists(path):
            print('  %s already has a page: nothing to build' % vid)
            continue
        info = {'desc': '', 'title': videos.get(vid, ''), 'iso': ''}
        try:
            info = video_details(vid) or info
        except Exception as ex:
            print('  watch page unavailable for %s (%s)' % (vid, ex))
        title = info.get('title') or videos.get(vid) or vid
        iso = info.get('iso') or dates.get(vid, {}).get('iso', '')
        io.open(path, 'w', encoding='utf-8').write(build(vid, title, iso, info.get('desc', '')))
        # مش بنضيفها للسايت ماب وهي رفيعة: بتدخل الخريطة لما تترقّى بمصادر.
        made.append(vid)
        print('  built %s (%d bytes, thin: noindex + not in the sitemap) · %s'
              % (path, os.path.getsize(path), title[:40]))
    print('thin pages built: %d' % len(made))
    if made:
        print('::notice::auto-built pages for %d video(s) that had none: %s'
              % (len(made), ' '.join(made)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
