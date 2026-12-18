#!/usr/bin/env python3
"""Scan a SPA for JS bundles and list API endpoints.

Usage: python3 scan_spa_endpoints.py http://HOST/
"""
import re, sys, urllib.request, urllib.parse, os, tempfile

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    return urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'ignore')

def main():
    base = sys.argv[1].rstrip('/') + '/'
    html = fetch(base)
    js = re.findall(r'src=["\']?([^"\' >]+\.js)', html)
    out = tempfile.mkdtemp(prefix='spa_scan_')
    blobs = []
    for s in js:
        u = urllib.parse.urljoin(base, s)
        name = os.path.basename(u.split('?')[0]) or 'bundle.js'
        try:
            txt = fetch(u)
        except Exception as e:
            print('skip', u, e); continue
        open(os.path.join(out, name), 'w').write(txt)
        blobs.append(txt)
        # manifest chunks: {"0":"hash", ...} or 0:"hash"
        for cid, h in re.findall(r'(\d+):"([0-9a-f]{16,})"', txt):
            cu = urllib.parse.urljoin(base, 'static/js/%s.%s.js' % (cid, h))
            try:
                blobs.append(fetch(cu))
            except Exception:
                pass
    allt = '\n'.join(blobs)
    eps = sorted(set(re.findall(r'"(/api_v\d+/[a-zA-Z0-9_/{}-]+)"', allt)))
    print('bundles scanned:', len(blobs))
    print('endpoints:', len(eps))
    for e in eps:
        print(e)

if __name__ == '__main__':
    main()
