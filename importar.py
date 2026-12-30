from pathlib import Path
from urllib.parse import urljoin, urlsplit, quote, urldefrag
import re
from bs4 import BeautifulSoup
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

catalog = 'https://docs.oracle.com/en/industries/communications/billing-revenue/15.0/books.html'
session = requests.Session()
session.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=2, status_forcelist=[429,500,502,503,504])))

def get(url):
    r = session.get(url, timeout=90)
    r.raise_for_status()
    return r.content

import json, zipfile, os
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import unquote

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
    def handle_starttag(self, tag, attrs):
        for k,v in attrs:
            if k in ('href','src','data-src') and v:
                self.refs.append(v)

def archive(url, dest):
    base = urljoin(url,'.')
    pending, seen, errors = {url}, set(), []
    def fetch(u):
        try:
            return get(u)
        except Exception as e:
            errors.append(str(e))
    with zipfile.ZipFile(dest,'w',8) as z, ThreadPoolExecutor(6) as pool:
        while pending:
            batch = sorted(pending)
            pending.clear()
            seen.update(batch)
            for u,data in zip(batch,pool.map(fetch,batch)):
                if not data: continue
                path = unquote(u[len(base):])
                if '..' in path.split('/') or path.startswith('/') or '\\' in path: continue
                z.writestr(path,data)
                refs = []
                if path.lower().endswith(('.html','.htm','.xml','.xhtml')):
                    parser = Links()
                    parser.feed(data.decode('utf8','replace'))
                    refs = parser.refs
                elif path.endswith('.css'):
                    refs = re.findall(r'url\(["\x27]?([^"\x27)]+)',data.decode('utf8','replace'))
                for ref in refs:
                    link = urljoin(u,ref).split('#')[0].split('?')[0]
                    if link.startswith(base) and link not in seen and re.search(r'\.(x?html?|xml|js|css|png|gif|jpg|jpeg|svg|json|pdf|woff2?|zip|txt)$',link,re.I):
                        pending.add(link)
    return errors

def books(html):
    start = html.index('[{"title"')
    return json.JSONDecoder().raw_decode(html[start:])[0]

root = Path('BRM')
if __name__ == '__main__':
    html = get(catalog).decode()
    (root/'catalogo.txt').write_text(html)
    errors = []
    for i,b in enumerate(books(html),1):
        if b.get('pdf'): continue
        dest = root/f"{i:02} - {b['title']}.zip"
        print(dest)
        errors.extend(archive(urljoin(catalog,b['html']),dest))
    (root/'resultado.txt').write_text('\n'.join(errors) or 'OK')
    if errors: raise SystemExit(1)
