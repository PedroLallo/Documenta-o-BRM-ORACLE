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

def files(html):
    soup = BeautifulSoup(html,'html.parser')
    section = 'Overview'
    seen = set()
    for tag in soup.select('h2,h3,a[href]'):
        if tag.name != 'a':
            section = ' '.join(tag.stripped_strings) or section
            continue
        url = urldefrag(urljoin(catalog, tag['href']))[0]
        parts = urlsplit(url)
        if parts.hostname != 'docs.oracle.com' or parts.scheme != 'https' or url in seen:
            continue
        if not re.search(r'\.(pdf|zip|epub|mobi|xlsx?|docx?|pptx?|gz|csv)$',parts.path,re.I):
            continue
        seen.add(url)
        yield section, url

def main():
    html = get(catalog)
    Path("BRM").mkdir(exist_ok=True)
    Path("BRM/catalogo.txt").write_bytes(html)
    items = list(files(html))
    print(len(items), 'arquivos encontrados')
    if not items:
        print(str(BeautifulSoup(html,'html.parser').select('a[href]'))[:3500])
        raise SystemExit('Catálogo sem arquivos identificáveis')
    root = Path('BRM')
    root.mkdir(exist_ok=True)
    index = ['# Oracle BRM 15.0',f'[Catálogo da Oracle]({catalog})']
    sections = {}
    errors = 0
    for i,(section,url) in enumerate(items,1):
        if section not in sections:
            sections[section] = f'{len(sections)+1:02} - '+re.sub(r'[^\w .()-]','_',section)[:85]
            index.append('## '+section)
        name = Path(urlsplit(url).path).name
        dest = root / sections[section] / f'{i:03} - {name}'
        print(i, section, url)
        if dest.exists():
            index.append(f"- [{name}]({quote(dest.relative_to(root).as_posix())}) · [Oracle]({url})")
            continue
        try:
            data = get(url)
            if name.lower().endswith('.pdf'):
                if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-4096:]:
                    raise ValueError('PDF inválido')
            if not data or len(data)>=100*1024**2 or data.lstrip().startswith(b'<'):
                raise ValueError('Conteúdo inválido ou excede limite do GitHub')
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(data)
            index.append(f'- [{name}]({quote(dest.relative_to(root).as_posix())}) · [Oracle]({url})')
        except Exception as exc:
            errors += 1
            print(exc)
            index.append(f'- Pendente · [{name}]({url})')
    (root/'README.md').write_text('\n\n'.join(index)+'\n',encoding='utf8')
    if errors:
        raise SystemExit(f'{errors} downloads pendentes')

if __name__ == '__main__':
    main()
