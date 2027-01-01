# -*- coding: utf-8 -*-
"""كل فيديو على القناة لازم يكون له صفحة على الموقع، والصفحة لازم تعرض الفيديو.

المصدر: قائمة رفع القناة نفسها (uploads playlist = UU + باقي معرّف القناة)،
بتتقري من ytInitialData في صفحة البلاي ليست. مش الفيد (الفيد متأخر: ١٥ مدخل
وآخر واحد ٢ ديسمبر ٢٠٢٦)، ومش المدونة: البوست جزء اختياري، مش شرط لوجود الصفحة.

بيرجع:
  2  لو القائمة مش مقروءة أو فاضية (صفر مدخلات = فشل، مش نجاح)
  1  لو فيديو على القناة من غير صفحة، أو صفحة من غير مشغّل الفيديو
  0  لو كل فيديو على القناة له صفحة فيها المشغّل
"""
import io, os, re, sys, json, time, datetime, urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANNEL = 'UC2NlKF0lTfjAIiQt0AsDnPQ'
PLAYLIST = 'https://www.youtube.com/playlist?list=UU' + CHANNEL[2:]
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.getcode(), r.read().decode('utf-8', 'replace')


def channel_videos():
    code, html = fetch(PLAYLIST)
    print('playlist: HTTP %d · %d bytes' % (code, len(html.encode('utf-8'))))
    if code != 200 or len(html) < 100000:
        raise RuntimeError('playlist page not usable (%d bytes)' % len(html))
    m = re.search(r'var ytInitialData\s*=\s*(\{.*?\});</script>', html, re.S)
    if not m:
        raise RuntimeError('ytInitialData not found')
    data = json.loads(m.group(1))
    out = {}

    def walk(o):
        if isinstance(o, dict):
            if 'lockupViewModel' in o:
                r = o['lockupViewModel']
                vid = r.get('contentId')
                title = (r.get('metadata', {}).get('lockupMetadataViewModel', {})
                         .get('title', {}).get('content')) or ''
                if vid and re.fullmatch(r'[A-Za-z0-9_-]{11}', vid):
                    out[vid] = title
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    return out


def live_check(videos, live_url):
    """كل فيديو: صفحته على الدومين المخدوم لازم ترجع 200 وفيها المشغّل."""
    bad = []
    for vid in sorted(videos):
        # معرّف بيبدأ بـ_ : الملف باسم المعرّف بيبقى redirect، والصفحة الحقيقية
        # باسم من غير الشرطة السفلية (الـworkflows بتتخطى أي ملف يبدأ بـ_).
        targets = [vid] + ([vid.lstrip('_')] if vid.startswith('_') else [])
        ok, why = False, ''
        for tgt in targets:
            try:
                req = urllib.request.Request(live_url % tgt, headers={'User-Agent': UA})
                with urllib.request.urlopen(req, timeout=20) as r:
                    code, body = r.getcode(), r.read().decode('utf-8', 'replace')
            except Exception as e:
                why = 'ERR %s' % e
                continue
            if code == 200 and ('youtube.com/embed/' + vid) in body:
                ok = True
                break
            why = 'HTTP %s, player %s' % (code, ('youtube.com/embed/' + vid) in body)
        if not ok:
            bad.append((vid, why))
    return bad


def main():
    try:
        videos = channel_videos()
    except Exception as e:
        print('FAIL: مش قادر أقرا قائمة القناة:', e)
        return 2
    print('videos on the channel: %d' % len(videos))
    if not videos:
        print('FAIL: صفر فيديوهات — مفيش فحص')
        return 2

    # فيديو معرّفه بيبدأ بـ _ مينفعش اسم الملف يبدأ بـ _ (الـworkflows بتتخطاه)،
    # فبندوّر على المشغّل في أي صفحة على الموقع، والملف لازم يكون موجود باسم المعرّف.
    embedded = set()
    for f in os.listdir(REPO):
        if f.endswith('.html'):
            embedded.update(re.findall(r'youtube\.com/embed/([A-Za-z0-9_-]{11})',
                                       io.open(os.path.join(REPO, f), encoding='utf-8', errors='replace').read()))
    no_page, no_player = [], []
    for vid, title in sorted(videos.items()):
        if not os.path.exists(os.path.join(REPO, vid + '.html')):
            no_page.append((vid, title))
        elif vid not in embedded:
            no_player.append((vid, title))

    print('video pages on disk: %d' % (len(videos) - len(no_page)))
    print('pages with the video player: %d' % (len(videos) - len(no_page) - len(no_player)))
    print('videos with no page: %d' % len(no_page))
    for vid, title in no_page:
        print('  NO PAGE  %s · %s' % (vid, title[:60]))
    print('pages without the player: %d' % len(no_player))
    for vid, title in no_player:
        print('  NO PLAYER %s · %s' % (vid, title[:60]))
    # صفحات لفيديوهات مش على قائمة القناة العامة (اتشالت أو بقت unlisted).
    # مش فشل: الصفحة موجودة والفيديو ممكن يشتغل من اللينك، بس لازم تتعرف.
    on_disk = set()
    for f in os.listdir(REPO):
        if f.endswith('.html'):
            on_disk.update(re.findall(r'youtube\.com/embed/([A-Za-z0-9_-]{11})',
                                      io.open(os.path.join(REPO, f), encoding='utf-8', errors='replace').read()))
    unlisted = sorted(v for v in on_disk if v not in videos)
    print('pages whose video is not in the public channel list: %d' % len(unlisted))
    for v in unlisted:
        print('  UNLISTED %s' % v)

    # مصالحة يومية على المخدوم: كل فيديو على القناة لازم صفحته ترجع 200 فعليًا،
    # مش مجرد ملف على الديسك. الـdeploy ممكن يتأخر أو يفشل من غير ما حد ياخد باله.
    LIVE = 'https://msalah3003-blip.github.io/little-hearts-world/%s.html'
    # بعد ما صفحة جديدة تترفع، Pages محتاجة دقيقة تقريبًا تنشرها. في الـCI
    # بنستنى ونعيد المحاولة بدل ما نفشل على deploy لسه ماخلصش.
    retries = int(os.environ.get('LIVE_RETRIES', '1'))
    wait = int(os.environ.get('LIVE_WAIT', '30'))
    for attempt in range(retries):
        live_bad = live_check(videos, LIVE)
        if not live_bad:
            break
        if attempt + 1 < retries:
            print('  %d page(s) not served yet, retrying in %ds' % (len(live_bad), wait))
            time.sleep(wait)
    print('videos whose served page is not 200 with the player: %d' % len(live_bad))
    for vid, why in live_bad:
        print('  NOT SERVED %s · %s' % (vid, why))

    # صفحة رفيعة (اتولّدت تلقائيًا من وصف الحلقة) مسموحة كحل مؤقت: ٢٠٠ للزائر،
    # noindex للمحرك، ومش في السايت ماب. المسموح ٢٤ ساعة بس — بعدها لازم تكون
    # اترقّت بمصادر، وإلا الروتين اليومي مش شغال وده بيوقف الفحص.
    thin = []
    for name in sorted(os.listdir(REPO)):
        if not name.endswith('.html'):
            continue
        try:
            body = io.open(os.path.join(REPO, name), encoding='utf-8', errors='replace').read()
        except Exception:
            continue
        if 'data-thin="1"' not in body:
            continue
        m = re.search(r'<time datetime="([^"]+)"', body)
        age_h = None
        if m:
            try:
                d = datetime.datetime.fromisoformat(m.group(1).replace('Z', '+00:00'))
                age_h = (datetime.datetime.now(datetime.timezone.utc) - d).total_seconds() / 3600.0
            except Exception:
                age_h = None
        thin.append((name, age_h))
    stale = [(n, a) for n, a in thin if a is None or a > 24]
    print('thin pages (noindex, not in the sitemap): %d' % len(thin))
    for n, a in thin:
        print('  THIN %s · age %s' % (n, ('%.1fh' % a) if a is not None else 'unknown'))
    print('thin pages older than 24 hours: %d' % len(stale))
    for n, a in stale:
        print('  STALE THIN %s · %s' % (n, ('%.1fh' % a) if a is not None else 'no publish date'))

    if no_page or no_player or live_bad or stale:

        print('FAIL: فيديو على القناة من غير صفحة، أو صفحة من غير مشغّل، أو صفحة مش مخدومة')
        return 1
    print('OK: كل فيديو على القناة له صفحة فيها المشغّل')
    return 0


if __name__ == '__main__':
    sys.exit(main())
