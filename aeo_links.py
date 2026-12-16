"""Links Google can follow easily. Safe to re-run; runs after the pages are built and before aeo_pass.py.
  * internal links use the page's final address, never one that redirects
  * pages with fewer than four links pointing to them get linked from their closest pages
"""
import collections, glob, html, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from aeo_titles import ROOT_REL, SITE  # noqa: E402
ROOT = os.path.normpath(os.path.join(HERE, ROOT_REL)); HTML = False      # True: live addresses end in .html
rd = lambda p: open(p, encoding='utf-8', errors='surrogateescape', newline='').read()
def wr(p, s): open(p, 'w', encoding='utf-8', errors='surrogateescape', newline='').write(s)
txt = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<(script|style|svg|noscript)[\s\S]*?</\1>|<[^>]+>', ' ', s))).strip()


def links():
    if HTML: return
    n = 0
    for p in glob.glob('**/*.html', recursive=True):
        s = rd(p); base = os.path.dirname(p)
        def r(m):
            h = m[3]
            if re.match(r'[a-z]+:|//', h):
                if not h.startswith(SITE): return m[0]
                h = '/' + h[len(SITE):]
            q = h.strip('/') if h.startswith('/') else os.path.normpath(os.path.join(base, h))
            if not os.path.isfile(q): return m[0]
            q = re.sub(r'(^|/)index\.html$', '', q); return m[1] + m[2] + '/' + re.sub(r'\.html$', '', q) + (m[4] or '') + m[2]
        u = re.sub(r'''(\bhref\s*=\s*)(["'])([^"'#?\s]+\.html)([#?][^"']*)?\2''', r, s)
        if u != s: wr(p, u); n += 1
    print('links cleaned in', n, 'pages')


A, Z = '<!--RELATED-->', '<!--/RELATED-->'
def country():
    n = 0
    for p in glob.glob('**/*.html', recursive=True):
        if p.startswith('node_modules'): continue
        s = rd(p); u = re.sub(r'(<html[^>]*\blang=")en(")', r'\g<1>en-IN\2', s, count=1)
        if u != s: wr(p, u); n += 1
    print('language set to en-IN on', n, 'pages')


def related():
    pages = {}
    for u in re.findall(r'<loc>%s([^<]*)' % re.escape(SITE), rd('sitemap.xml')):
        f = next((x for x in ((u, u + '.html', u.rstrip('/') + '/index.html') if u else ('index.html',)) if os.path.isfile(x)), None)
        if f: pages[u] = f
    T, name = {}, {}
    for u, f in pages.items():
        s = re.sub(re.escape(A) + r'[\s\S]*?' + re.escape(Z) + r'\n?', '', rd(f)); t = txt(re.search(r'<title[^>]*>(.*?)</title>', s, re.S)[1])
        name[u] = re.sub(r'\s*[|—]\s*(Unotag|Mount Cable)[^|—]*$', '', t); h = ' '.join(txt(x) for x in re.findall(r'<h[12][\s>].*?</h[12]>', s, re.S))
        T[u] = collections.Counter(w for w in re.findall(r'[a-z0-9]{3,}', (3 * (t + ' ') + h + ' ' + 2 * u.replace('-', ' ').replace('/', ' ')).lower()) if w not in {'the', 'and', 'for', 'how', 'what', 'with', 'your', 'you', 'html', 'blog', '2026', 'frequently', 'asked', 'questions', 'unotag', 'mount', 'cable', 'india', 'bangalore'})
    df = collections.Counter(w for c in T.values() for w in c); N = len(T)
    V = {u: {w: (1 + math.log(k)) * math.log(N / df[w]) for w, k in c.items()} for u, c in T.items()}
    L = {u: math.sqrt(sum(x * x for x in v.values())) or 1 for u, v in V.items()}
    skip = re.compile(r'^(|index|404|contact|privacy|terms|security|careers|thank-you|quote|images|image-library|review|about)(\.html)?$')
    U = [u for u in pages if not skip.match(u)]
    sim = lambda a, b: sum(x * V[b].get(w, 0) for w, x in V[a].items()) / L[a] / L[b]
    lang = lambda u: (re.match(r'(hi|kn|ta|te)(?=/|$)', u) or [''])[0]
    best = {a: sorted((b for b in U if b != a and lang(a) == lang(b)), key=lambda b: -sim(a, b)) for a in U}
    have = collections.Counter()
    for a, f in pages.items():
        s = re.sub(re.escape(A) + r'[\s\S]*?' + re.escape(Z), '', rd(f)); base = os.path.dirname(f); k = set()
        for h in re.findall(r'<a\s[^>]*href="([^"#?]+)', s):
            if not re.match(r'[a-z]+:', h): k.add((h.strip('/') if h.startswith('/') else os.path.normpath(os.path.join(base, h))).replace('.html', ''))
        for b in k: have[b] += 1
    out = {a: [] for a in U}; inn = collections.Counter({b: have[b.replace('.html', '')] for b in U})
    for b in sorted(U, key=lambda b: inn[b]):                     # nobody is left without links
        for a in best[b]:
            if inn[b] >= 4: break
            if b not in out[a] and len(out[a]) < 4: out[a].append(b); inn[b] += 1
    n = 0
    for a in U:
        s = rd(pages[a]); u = re.sub(re.escape(A) + r'[\s\S]*?' + re.escape(Z) + r'\n?', '', s)
        items = ''.join('<li style="margin:0 0 8px"><a href="/%s" style="color:inherit;text-decoration:underline;text-underline-offset:3px">%s</a></li>' % (b, html.escape(name[b], quote=False)) for b in out[a])
        if not items:
            if u != s: wr(pages[a], u); n += 1
            continue
        box = '%s<div class="aeo-related" role="navigation" aria-label="Related guides" style="position:relative;z-index:1;max-width:1080px;margin:0 auto;padding:28px 28px 6px;font-size:15px;line-height:1.5"><p style="margin:0 0 10px;font-weight:600;color:inherit">Related guides</p><ul style="margin:0;padding:0 0 0 18px;list-style:disc">%s</ul></div>%s\n' % (A, items, Z)
        i = u.find('<!--AEOLINE-->'); i = i if i >= 0 else u.rfind('<footer') if '<footer' in u else u.rfind('</body>')
        u = u[:i] + box + u[i:]
        if u != s: wr(pages[a], u); n += 1
    print('related guides on', len(U), 'pages, changed', n, '| fewest links to a page:', min(inn[b] for b in U))


def main(): os.chdir(ROOT); links(); country(); related()


if __name__ == '__main__': main()
