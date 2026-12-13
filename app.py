"""Bilingual portfolio with server-rendered content and opt-in public indexing."""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from flask import Flask, Response, abort, redirect, render_template, request, url_for

BASE_DIR = Path(__file__).resolve().parent
LANGUAGES = ('ru', 'en')


def read_json(filename):
    return json.loads((BASE_DIR / 'data' / filename).read_text(encoding='utf-8'))


def public_origin(value):
    """Never derive canonical URLs from untrusted request headers."""
    value = value.strip().rstrip('/')
    if not value:
        return ''
    parts = urlsplit(value)
    if (parts.scheme != 'https' or not parts.hostname or parts.username or parts.password
            or parts.path or parts.query or parts.fragment or not re.fullmatch(r'[A-Za-z0-9.-]+(?::[0-9]+)?', parts.netloc)
            or '.' not in parts.hostname or parts.hostname in ('localhost', '127.0.0.1')):
        raise ValueError('PORTFOLIO_SITE_URL must be the public HTTPS origin, without a path')
    return value


def create_app():
    app = Flask(__name__)
    site = read_json('site.json')
    copy = {lang: read_json(f'{lang}.json') for lang in LANGUAGES}
    notes = {lang: read_json(f'notes_{lang}.json') for lang in LANGUAGES}
    origin = public_origin(os.getenv('PORTFOLIO_SITE_URL', '') or site.get('site_url', ''))
    indexable = bool(origin) and os.getenv('PORTFOLIO_INDEX', '0') == '1'

    def absolute(path):
        return origin + path

    def context(lang, endpoint='home', slug=None, notfound=False):
        if lang not in LANGUAGES:
            abort(404)
        t = copy[lang]
        projects = [dict(p, **t['projects'][p['slug']]) for p in site['projects']]
        articles = notes[lang]
        args = {'slug': slug} if slug is not None else {}
        other = 'en' if lang == 'ru' else 'ru'
        paths = {l: url_for(endpoint, lang=l, **args) for l in LANGUAGES}
        canonical = absolute(paths[lang]) if origin and not notfound else None
        alternates = {l: absolute(p) for l, p in paths.items()} if canonical else {}
        project = next((p for p in projects if p['slug'] == slug), None) if endpoint == 'project_detail' else None
        article = next((p for p in articles if p['slug'] == slug), None) if endpoint == 'article_detail' else None
        if (endpoint == 'project_detail' and not project) or (endpoint == 'article_detail' and not article):
            abort(404)
        handle = os.getenv('PORTFOLIO_TELEGRAM', site.get('telegram', '')).strip().lstrip('@')
        telegram = f'https://t.me/{handle}' if re.fullmatch(r'[A-Za-z0-9_]{5,32}', handle) else None
        title, description = t['title'], t['description']
        if project:
            title, description = f"{project['name']} — {project['seo_title']} | BinReid", project['description']
        elif article:
            title, description = f"{article['title']} | BinReid", article['summary']
        elif endpoint == 'notes_index':
            title, description = t['notes']['seo_title'], t['notes']['description']
        if notfound:
            title, description = '404 — BinReid', t['notfound']['text']
        image = absolute(url_for('static', filename=f'img/social-{lang}.png')) if canonical else None
        schema = None
        if canonical and indexable:
            person_id = absolute(url_for('home', lang='ru')) + '#binreid'
            person = {'@type': 'Person', '@id': person_id, 'name': 'BinReid', 'url': absolute(url_for('home', lang='ru')), 'sameAs': [site['github']] + ([telegram] if telegram else [])}
            website = {'@type': 'WebSite', '@id': origin + '/#website', 'url': absolute(url_for('home', lang='ru')), 'name': 'BinReid', 'inLanguage': list(LANGUAGES)}
            page = {'@type': 'ProfilePage' if endpoint == 'home' else 'CollectionPage' if endpoint == 'notes_index' else 'WebPage', '@id': canonical + '#page', 'url': canonical, 'name': title, 'description': description, 'inLanguage': lang, 'isPartOf': {'@id': website['@id']}}
            graph = [person, website, page]
            if endpoint == 'home':
                page['mainEntity'] = {'@id': person_id}
            if project or article:
                # Do not assert sole authorship of team projects or unreviewed notes.
                work = {'@type': 'Article' if article else 'CreativeWork', '@id': canonical + '#work', 'name': article['title'] if article else project['name'], 'description': description, 'inLanguage': lang, 'url': canonical, 'mainEntityOfPage': {'@id': page['@id']}}
                if project:
                    work['sameAs'] = project['url']
                    if project.get('image'):
                        work['image'] = absolute(url_for('static', filename=project['image']))
                    if project['slug'] == 'kosmos-rus':
                        work['contributor'] = {'@id': person_id}
                page['mainEntity'] = {'@id': work['@id']}
                graph.append(work)
            if endpoint != 'home':
                crumbs = [{'@type': 'ListItem', 'position': 1, 'name': t['notfound']['home'], 'item': absolute(url_for('home', lang=lang))}]
                if article:
                    crumbs.append({'@type': 'ListItem', 'position': 2, 'name': t['notes']['title'], 'item': absolute(url_for('notes_index', lang=lang))})
                crumbs.append({'@type': 'ListItem', 'position': len(crumbs)+1, 'name': project['name'] if project else article['title'] if article else t['notes']['title'], 'item': canonical})
                graph.append({'@type': 'BreadcrumbList', 'itemListElement': crumbs})
            schema = {'@context': 'https://schema.org', '@graph': graph}
        return dict(lang=lang, other=other, t=t, site=site, projects=projects, articles=articles, project=project, article=article, telegram=telegram, telegram_handle=handle, language_url=paths[other], title=title, description=description, canonical=canonical, alternates=alternates, indexable=indexable and not notfound, schema=schema, social_image=image, page_kind=endpoint)

    @app.get('/')
    def index():
        return redirect(url_for('home', lang='ru'), code=301)

    @app.get('/<lang>/')
    def home(lang):
        return render_template('index.html', **context(lang))

    @app.get('/<lang>/projects/<slug>/')
    def project_detail(lang, slug):
        return render_template('project.html', **context(lang, 'project_detail', slug))

    @app.get('/<lang>/notes/')
    def notes_index(lang):
        return render_template('notes.html', **context(lang, 'notes_index'))

    @app.get('/<lang>/notes/<slug>/')
    def article_detail(lang, slug):
        return render_template('article.html', **context(lang, 'article_detail', slug))

    @app.get('/robots.txt')
    def robots():
        # Crawling remains possible so engines can see the noindex directive in preview mode.
        text = 'User-agent: *\nAllow: /\nDisallow: /healthz\n'
        if indexable:
            text += f'\nSitemap: {origin}/sitemap.xml\n'
        return Response(text, mimetype='text/plain')

    @app.get('/sitemap.xml')
    def sitemap():
        if not indexable:
            abort(404)
        root = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
        for lang in LANGUAGES:
            urls = [url_for('home', lang=lang), url_for('notes_index', lang=lang)]
            urls += [url_for('project_detail', lang=lang, slug=p['slug']) for p in site['projects']]
            urls += [url_for('article_detail', lang=lang, slug=a['slug']) for a in notes[lang]]
            for path in urls:
                ET.SubElement(ET.SubElement(root, 'url'), 'loc').text = absolute(path)
        return Response(ET.tostring(root, encoding='utf-8', xml_declaration=True), mimetype='application/xml')

    @app.get('/healthz')
    def health():
        return {'status': 'ok'}, 200, {'X-Robots-Tag': 'noindex'}

    @app.errorhandler(404)
    def not_found(error):
        lang = 'en' if request.path.split('/')[1:2] == ['en'] else 'ru'
        return render_template('404.html', **context(lang, notfound=True)), 404

    @app.after_request
    def security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['X-Frame-Options'] = 'DENY'
        # JSON-LD is inert data, not executable JavaScript. No inline executable script.
        response.headers['Content-Security-Policy'] = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'none'")
        if not indexable or response.status_code >= 400:
            response.headers['X-Robots-Tag'] = 'noindex'
        return response
    return app


app = create_app()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(os.getenv('PORT', '5000')), debug=False)
