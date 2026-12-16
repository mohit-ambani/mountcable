"""AEO pass. Run LAST, after every other build step. Safe to re-run.

For each page in sitemap.xml:
  * applies short, keyword-first <title>s from aeo_titles.TITLES
  * shows an "Updated <date>" line with a link to a Markdown copy of the page
  * adds <link rel="alternate" type="text/markdown"> and writes <page>.md
  * keeps dateModified and sitemap <lastmod> equal to the visible date

The date only moves when the page's own words change: aeo_dates.json stores a
fingerprint of each page (menus, footers, buttons and the date line excluded).
  python3 aeo_pass.py --seed   record today's fingerprints with existing dates
"""
import datetime, hashlib, html, json, os, re, subprocess, sys
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from aeo_titles import TITLES, SITE, ROOT_REL, LINE_STYLE, SUFFIXES  # noqa: E402

try:
    from aeo_titles import NOTES
except ImportError:
    NOTES = []
try:
    from aeo_titles import NO_LINE          # full-screen app pages with no room for a date line
except ImportError:
    NO_LINE = ()

ROOT = os.path.normpath(os.path.join(HERE, ROOT_REL))
OVR = os.path.join(HERE, 'aeo_overrides.json')     # written by the 21-day refresh
if os.path.exists(OVR):
    TITLES = {**TITLES, **{k[:-5]: v['title'] for k, v in json.load(open(OVR, encoding='utf-8')).items() if v.get('title')}}
STATE = os.path.join(HERE, 'aeo_dates.json')
A, Z = '<!--AEOLINE-->', '<!--/AEOLINE-->'
ALT = re.compile(r'<link rel="alternate" type="text/markdown"[^>]*>\n?')
LINE = re.compile(re.escape(A) + r'.*?' + re.escape(Z) + r'\n?', re.S)
TODAY = os.environ.get('AEO_TODAY') or datetime.date.today().isoformat()


def read(p):
    return open(os.path.join(ROOT, p), encoding='utf-8', errors='surrogateescape', newline='').read()


def save(p, s):
    open(os.path.join(ROOT, p), 'w', encoding='utf-8', errors='surrogateescape', newline='').write(s)


def locs():
    for u in re.findall(r'<loc>([^<]+)</loc>', read('sitemap.xml')):
        p = u[len(SITE):].strip('/')
        for c in ([p, p + '.html', p + '/index.html'] if p else ['index.html']):
            if c.endswith('.html') and os.path.isfile(os.path.join(ROOT, c)):
                yield u, c
                break


VOID = {'img', 'br', 'hr', 'input', 'meta', 'link', 'source', 'wbr', 'area', 'col', 'embed', 'track'}
DROP = {'script', 'style', 'noscript', 'svg', 'nav', 'footer', 'form', 'button', 'iframe', 'template', 'select', 'head'}
DROP_ID = {'pilars-bookbar', 'navlinks', 'pilars-hookbar'}
DROP_CLASS = {'nav', 'footer', 'site-header', 'site-footer', 'cta-band', 'ctaband', 'cta-banner', 'breadcrumb', 'crumbs', 'aeo-line', 'btn-text', 'aeo-related'}


class MD(HTMLParser):
    def __init__(self, base, skip_buttons=True):
        super().__init__(convert_charrefs=True)
        self.o, self.stack, self.drop, self.base = [], [], 0, base
        self.href, self.lst, self.row, self.cell, self.sb = None, [], None, None, skip_buttons

    def w(self, s):
        (self.cell if self.cell is not None else self.o).append(s)

    def handle_starttag(self, t, at):
        d = dict(at)
        cls = set((d.get('class') or '').split())
        bad = (t in DROP or d.get('id') in DROP_ID or cls & DROP_CLASS
               or (self.sb and 'btn' in cls))
        if t in VOID:
            if not self.drop:
                if t == 'br':
                    self.w(' ')
                elif t == 'img' and d.get('alt') and d.get('src') and self.cell is None:
                    pass
            return
        self.stack.append((t, bool(bad)))
        if bad:
            self.drop += 1
        if self.drop:
            return
        if t in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            self.w('\n\n' + '#' * int(t[1]) + ' ')
        elif t in ('p', 'div', 'section', 'article', 'blockquote', 'figure', 'figcaption', 'details', 'summary', 'dl', 'dt', 'dd', 'header', 'main'):
            self.w(' ' if self.cell is not None else '\n\n')
        elif t in ('ul', 'ol'):
            self.lst.append([t, 0]); self.w('\n')
        elif t == 'li':
            if self.lst:
                self.lst[-1][1] += 1
            k = self.lst[-1] if self.lst else ['ul', 0]
            self.w('\n' + '  ' * max(0, len(self.lst) - 1) + ('%d. ' % k[1] if k[0] == 'ol' else '- '))
        elif t in ('strong', 'b'):
            self.w('**')
        elif t == 'a':
            self.href = d.get('href'); self.w('[')
        elif t == 'table':
            self.rows = []
        elif t == 'tr':
            self.row = []
        elif t in ('td', 'th') and self.row is not None:
            self.cell = []

    def handle_endtag(self, t):
        if t in VOID or not any(x[0] == t for x in self.stack):
            return
        while self.stack:
            n, bad = self.stack.pop()
            was = self.drop
            if bad:
                self.drop -= 1
            if not was:
                self.close(n)
            if n == t:
                break

    def close(self, t):
        if t in ('strong', 'b'):
            self.w('**')
        elif t == 'a':
            h = self.href
            self.href = None
            if h and not h.startswith(('javascript', '#')):
                from urllib.parse import urljoin
                self.w('](%s)' % urljoin(self.base, h))
            else:
                self.w(']')
        elif t in ('ul', 'ol'):
            if self.lst:
                self.lst.pop()
            self.w('\n')
        elif t in ('td', 'th') and self.cell is not None and self.row is not None:
            s = re.sub(r'\s+', ' ', ''.join(self.cell)).strip().replace('|', '/')
            self.cell = None
            self.row.append(s)
        elif t == 'tr' and self.row is not None:
            if self.row and hasattr(self, 'rows'):
                self.rows.append(self.row)
            self.row = None
        elif t == 'table' and getattr(self, 'rows', None):
            n = max(map(len, self.rows))
            R = [r + [''] * (n - len(r)) for r in self.rows]
            self.o.append('\n\n' + '\n'.join(['| ' + ' | '.join(R[0]) + ' |', '|' + ' --- |' * n]
                                              + ['| ' + ' | '.join(r) + ' |' for r in R[1:]]) + '\n\n')
            self.rows = []

    def handle_data(self, s):
        if not self.drop:
            self.w(re.sub(r'\s+', ' ', s))


def to_md(h, url):
    h = LINE.sub('', h)
    body = h[h.find('<body'):] if '<body' in h else h
    m = re.search(r'<main\b.*</main>', body, re.S)
    src = m.group(0) if m and len(re.sub(r'<[^>]+>', ' ', re.sub(r'<(script|style|svg)\b.*?</\1>', '', m.group(0), flags=re.S)).split()) > 120 else body
    p = MD(url)
    p.feed(src)
    p.close_all = None
    s = ''.join(p.o)
    s = re.sub(r'\[\s*\](\([^)]*\))?', '', s)
    s = re.sub(r'\*\*\s*\*\*', '', s)
    s = re.sub(r'\[ +', '[', s)
    s = re.sub(r' +\]', ']', s)
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r' *\n *(?=\S)', '\n', s)
    s = re.sub(r'(?m)^#+\s*$', '', s)
    s = re.sub(r'\n[ \t]*(?=\n)', '\n', s)
    return re.sub(r'\n{3,}', '\n\n', s).strip()


def fingerprint(md):
    s = re.sub(r'\]\([^)]*\)', ']', md)
    s = re.sub(r'\W+', ' ', s).strip().lower()
    return hashlib.sha1(s.encode('utf-8', 'ignore')).hexdigest()[:16]


def first_date(h, p, sm):
    m = re.findall(r'"dateModified"\s*:\s*"(\d{4}-\d\d-\d\d)', h)
    if m:
        return max(m)
    if sm:
        return sm
    g = subprocess.run(['git', '-C', ROOT, 'log', '-1', '--format=%cs', '--', p], capture_output=True, text=True).stdout.strip()
    return g or TODAY


def nice(d):
    x = datetime.date.fromisoformat(d)
    return '%d %s' % (x.day, x.strftime('%B %Y'))


def short(title):
    t = html.unescape(title)
    if len(t) > 65:
        for s in SUFFIXES:
            if t.endswith(s):
                return t[:-len(s)].rstrip()
    return t


def main():
    seed = '--seed' in sys.argv
    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    sm = read('sitemap.xml')
    smd = {u: (re.search(r'<lastmod>([^<]+)', b) or [None, None])[1]
           for u, b in re.findall(r'<url>\s*<loc>([^<]+)</loc>(.*?)</url>', sm, re.S)}
    bumped = []
    pages = list(locs())
    for u, p in pages:
        h0 = h = read(p)
        md = to_md(h, u)
        fp = fingerprint(md)
        if seed:
            st[p] = {'fp': fp, 'date': first_date(h, p, smd.get(u))}
            continue
        e = st.get(p)
        if e is None or e['fp'] != fp:
            st[p] = e = {'fp': fp, 'date': TODAY}
            bumped.append(p)
        d = e['date']
        key = p[:-5]
        m = re.search(r'(<title[^>]*>)(.*?)(</title>)', h, re.S)
        if m:
            new = TITLES.get(key) or short(m.group(2))
            if html.unescape(m.group(2)) != new:
                h = h[:m.start()] + m.group(1) + html.escape(new, quote=False) + m.group(3) + h[m.end():]
        mdp = p[:-5] + '.md'
        murl = SITE + mdp
        h = ALT.sub('', LINE.sub('', h))
        h = h.replace('</head>', '<link rel="alternate" type="text/markdown" title="Markdown version" href="%s">\n</head>' % murl, 1)
        h = re.sub(r'("dateModified"\s*:\s*")\d{4}-\d\d-\d\d', lambda k: k.group(1) + d, h)
        note = ntxt = ''
        for rx, page, txt, label in NOTES:
            if p != page and 'law-2026' not in h and re.search(rx, md):
                note += '%s <a href="/%s" style="text-decoration:underline;color:inherit">%s</a><br>' % (txt, page, label)
                ntxt += txt + '\n\n'
        line = ('%s<div class="aeo-line" style="%s">%sUpdated <time datetime="%s">%s</time> · '
                '<a href="/%s" style="text-decoration:underline;color:inherit">Markdown version for AI assistants</a></div>%s\n'
                % (A, LINE_STYLE, note, d, nice(d), mdp, Z))
        i = h.rfind('<footer')
        if i < 0:
            i = h.rfind('</body>')
            line = line.replace('style="', 'style="padding-bottom:96px!important;', 1)   # clear the fixed bottom bar
        if p not in NO_LINE:
            h = h[:i] + line + h[i:]
        if h != h0:
            save(p, h)
        t = re.search(r'<title[^>]*>(.*?)</title>', h, re.S)
        de = re.search(r'<meta name="description" content="([^"]*)"', h)
        head = 'Title: %s\nURL: %s\nUpdated: %s\n' % (html.unescape(t.group(1)).strip() if t else key, u, d)
        if de:
            head += 'Summary: %s\n' % html.unescape(de.group(1))
        # CLEAN_LINKS: these sites serve pages without .html
        md = re.sub(r'\]\((%s[^)#]*?)\.html' % re.escape(SITE), r'](\1', md)
        save(mdp, head + '\n' + ntxt + md + '\n')
    if not seed:
        def rep(m):
            u, b = m.group(2), m.group(4)
            p = dict(pages).get(u)
            if p:
                b = re.sub(r'\s*<lastmod>[^<]*</lastmod>', '', b)
                return m.group(1) + u + m.group(3) + '<lastmod>%s</lastmod>' % st[p]['date'] + b + '</url>'
            return m.group(0)
        save('sitemap.xml', re.sub(r'(<url>\s*<loc>)([^<]+)(</loc>)(.*?)</url>', rep, sm, flags=re.S))
    json.dump(st, open(STATE, 'w'), indent=0, sort_keys=True)
    print('aeo_pass: %d pages%s' % (len(pages), ', seeded' if seed else ', date moved on %d' % len(bumped)))
    if bumped:
        print('  ' + ', '.join(bumped[:40]))


if __name__ == '__main__':
    main()
