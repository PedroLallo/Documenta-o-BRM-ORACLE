from pathlib import Path
from urllib.parse import urljoin, urlsplit, quote, urldefrag
import re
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
    old = zipfile.ZipFile(dest) if dest.exists() and os.getenv("COMPLETAR") else None
    def fetch(u):
        if old and unquote(u[len(base):]) in old.NameToInfo:
            return old.read(unquote(u[len(base):]))
        try:
            return get(u)
        except Exception as e:
            errors.append(str(e))
    with zipfile.ZipFile(dest.with_suffix('.tmp'),'w',8) as z, ThreadPoolExecutor(6) as pool:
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
                    refs = parser.refs + re.findall(r"""(?:href|src)\s*=\s*["']?(\./[^\s"'<>]+?\.html)""", data.decode('utf8','replace'),re.I)
                elif path.endswith('.css'):
                    refs = re.findall(r'url\(["\x27]?([^"\x27)]+)',data.decode('utf8','replace'))
                for ref in refs:
                    link = urljoin(u,ref).split('#')[0].split('?')[0]
                    if link.startswith(base) and link not in seen and re.search(r'\.(x?html?|xml|js|css|png|gif|jpg|jpeg|svg|json|pdf|woff2?|zip|txt)$',link,re.I):
                        pending.add(link)
    if old: old.close()
    dest.with_suffix('.tmp').replace(dest)
    return errors

def books(html):
    start = html.index('[{"title"')
    return json.JSONDecoder().raw_decode(html[start:])[0]

root = Path('BRM')
def main(local=False):
    source = root/'catalogo.txt'
    html = source.read_text() if local else get(catalog).decode()
    source.write_text(html)
    items = books(html)
    sections = {}
    errors = []
    index = ['# Oracle Communications Billing and Revenue Management 15.0',
             f'[Catálogo original]({catalog}) · {len(items)} títulos',
             'Para consultar um guia HTML, extraia o ZIP e abra `index.html`. Recursos externos e funções de pesquisa podem exigir conexão.']
    for i,b in enumerate(items,1):
        section = b['category']
        if section not in sections:
            sections[section] = root/f'{len(sections)+1:02} - {section}'
            index.append('\n## '+section+'\n')
        folder = sections[section]
        folder.mkdir(exist_ok=True)
        pdf = b.get('pdf')
        url = urljoin(catalog,pdf or b['html'])
        name = b['title'].replace('/','-')
        dest = folder/f"{i:02} - {name}.{'pdf' if pdf else 'zip'}"
        print(dest)
        if local:
            if not dest.exists():
                old = next(root.rglob('* - '+pdf.split('/')[-1])) if pdf else root/dest.name
                old.rename(dest)
        elif pdf and dest.exists() and os.getenv("COMPLETAR"):
            pass
        elif pdf:
            data = get(url)
            if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-4096:]:
                raise ValueError(url)
            dest.write_bytes(data)
        else:
            errors.extend(archive(url,dest))
        if not pdf:
            with zipfile.ZipFile(dest) as z:
                assert 'index.html' in z.namelist() and z.testzip() is None
                print(len(z.namelist()),'arquivos')
        index.append(f"- [{name}]({quote(dest.as_posix())}) · {'PDF' if pdf else 'HTML em ZIP'} · [Oracle]({url})")
    Path('README.md').write_text('\n'.join(index)+'\n')
    if not local:
        (root/'resultado.txt').write_text('\n'.join(errors) or 'OK')
        if errors: raise SystemExit(1)

if __name__ == '__main__':
    import sys
    main('--local' in sys.argv)
