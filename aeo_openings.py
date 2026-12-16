"""Answer-first opening paragraphs. Runs before aeo_pass.py; safe to re-run.

aeo_openings.json = {"page.html": "opening text"}. The first paragraph after the H1 becomes
that text. Hero intro lines are replaced; on pages whose first paragraph is body copy, or holds
links, the opening is added above it so nothing is lost.
"""
import html, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from aeo_titles import ROOT_REL  # noqa: E402
ROOT = os.path.normpath(os.path.join(HERE, ROOT_REL))
SKIP = re.compile(r'post-meta|lang-row|byline|crumb|legal-meta|eyebrow|muted|aeo-line|fact|date', re.I)
HERO = re.compile(r'\b(lede|lead|post-lede|guide-lede|hero-tagline|prod-tagline|hero-description|blog-hero-description|cs-hero-description|sub)\b')
MARK = ' data-aeo-open="1"'
text = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<(script|style|svg)[\s\S]*?</\1>|<[^>]+>', ' ', s))).strip()


def target(t):
    """Match object of the first real paragraph after the H1."""
    h = re.search(r'<h1[\s>].*?</h1>', t, re.S)
    if not h: return None
    for m in re.compile(r'<p((?:\s[^>]*)?)>(.*?)</p>', re.S).finditer(t, h.end(), h.end() + 9000):
        c = re.search(r'class="([^"]*)"', m[1])
        if MARK in m[1] or (len(text(m[2])) >= 45 and not (c and SKIP.search(c[1]))): return m


def apply(t, new):
    m = target(t)
    if not m: return t
    body = html.escape(new, quote=False)
    if MARK in m[1]: return t[:m.start()] + '<p' + m[1] + '>' + body + '</p>' + t[m.end():]
    c = re.search(r'class="([^"]*)"', m[1])
    w = lambda x: set(re.findall(r'[a-z0-9]{4,}', x.lower()))
    repeat = len(w(text(m[2])) & w(new)) > .6 * max(1, len(w(text(m[2]))))      # old paragraph says the same thing
    if ((c and HERO.search(c[1])) or repeat) and '<a ' not in m[2]:
        return t[:m.start()] + '<p' + m[1] + MARK + '>' + body + '</p>' + t[m.end():]
    attrs = re.sub(r'\s(id|data-[\w-]+)="[^"]*"', '', m[1])
    return t[:m.start()] + '<p' + attrs + MARK + '>' + body + '</p>\n' + t[m.start():]


def main():
    d = json.load(open(os.path.join(HERE, 'aeo_openings.json'), encoding='utf-8')); n = 0
    for f, new in d.items():
        p = os.path.join(ROOT, f)
        if not os.path.isfile(p): print('  opening for missing page', f); continue
        t = open(p, encoding='utf-8', errors='surrogateescape', newline='').read(); u = apply(t, new)
        if u != t: open(p, 'w', encoding='utf-8', errors='surrogateescape', newline='').write(u); n += 1
    o = os.path.join(HERE, 'aeo_overrides.json')          # text swaps from the 21-day refresh
    for f, v in (json.load(open(o, encoding='utf-8')) if os.path.exists(o) else {}).items():
        p = os.path.join(ROOT, f)
        if not os.path.isfile(p): continue
        t = u = open(p, encoding='utf-8', errors='surrogateescape', newline='').read()
        for a, b in v.get('replace', []):
            if u.count(a) == 1 and b not in u: u = u.replace(a, b)
        if v.get('description'):
            q = html.escape(v['description'], quote=True)
            u = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m[1] + q, u, count=1)
        if u != t: open(p, 'w', encoding='utf-8', errors='surrogateescape', newline='').write(u); n += 1
    print('aeo_openings: %d openings, %d pages changed' % (len(d), n))


if __name__ == '__main__': main()
