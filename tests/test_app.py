import json
import os
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from html.parser import HTMLParser
from app import create_app


class HeadParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self.meta=[]; self.schemas=[]; self.in_schema=False; self.h1=0
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag=='link': self.links.append(attrs)
        if tag=='meta': self.meta.append(attrs)
        if tag=='h1': self.h1+=1
        if tag=='script' and attrs.get('type')=='application/ld+json': self.in_schema=True
    def handle_endtag(self, tag):
        if tag=='script': self.in_schema=False
    def handle_data(self, data):
        if self.in_schema: self.schemas.append(json.loads(data))


class PortfolioTests(unittest.TestCase):
    def make_client(self, public=False):
        with patch.dict(os.environ, {'PORTFOLIO_SITE_URL':'https://portfolio.example' if public else '', 'PORTFOLIO_INDEX':'1' if public else '0','PORTFOLIO_TELEGRAM':''}):
            return create_app().test_client()

    def test_preview(self):
        client=self.make_client()
        self.assertEqual(client.get('/').status_code,301)
        self.assertEqual(client.get('/sitemap.xml').status_code,404)
        self.assertNotIn('Sitemap:',client.get('/robots.txt').get_data(as_text=True))
        for lang in ('ru','en'):
            r=client.get(f'/{lang}/')
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.headers['X-Robots-Tag'],'noindex')
            self.assertIn(f'<html lang="{lang}">',r.get_data(as_text=True))
            self.assertIn('Iskra',r.get_data(as_text=True))
            self.assertIn('Content-Security-Policy',r.headers)

    def test_public_sitemap_and_metadata(self):
        client=self.make_client(True)
        root=ET.fromstring(client.get('/sitemap.xml').data)
        urls=[node.text for node in root.findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
        self.assertEqual(len(urls),26)
        self.assertEqual(len(set(urls)),26)
        self.assertIn('Sitemap: https://portfolio.example/sitemap.xml',client.get('/robots.txt').get_data(as_text=True))
        titles=set()
        for address in urls:
            path=address.removeprefix('https://portfolio.example')
            r=client.get(path,headers={'Host':'untrusted.example'})
            self.assertEqual(r.status_code,200)
            self.assertNotIn('X-Robots-Tag',r.headers)
            text=r.get_data(as_text=True); parser=HeadParser(); parser.feed(text)
            self.assertEqual(parser.h1,1)
            self.assertIn({'rel':'canonical','href':address},parser.links)
            alt={x['hreflang']:x['href'] for x in parser.links if x.get('rel')=='alternate'}
            self.assertEqual(set(alt),{'ru','en','x-default'})
            self.assertTrue(all(u in urls for u in alt.values()))
            self.assertEqual(alt['x-default'],alt['ru'])
            self.assertEqual(len(parser.schemas),1)
            self.assertIn('https://schema.org',str(parser.schemas))
            title=text.split('<title>',1)[1].split('</title>',1)[0]
            self.assertNotIn(title,titles); titles.add(title)
            self.assertIn('https://portfolio.example/static/img/social-',text)
        self.assertEqual(client.get('/static/img/social-ru.png').status_code,200)

    def test_errors_and_health(self):
        client=self.make_client(True)
        for path in ('/fr/','/en/projects/nope/','/ru/notes/nope/'):
            r=client.get(path); self.assertEqual(r.status_code,404); self.assertEqual(r.headers['X-Robots-Tag'],'noindex')
            self.assertNotIn('rel="canonical"',r.get_data(as_text=True))
        self.assertEqual(client.get('/healthz').json,{'status':'ok'})

    def test_project_images_and_sticky_header(self):
        client=self.make_client()
        css=client.get('/static/css/style.css').get_data(as_text=True)
        self.assertIn('position:sticky',css)
        for slug in ('kosmos-rus','squid-game','iskra'):
            path=f'/static/img/projects/{slug}.svg'
            self.assertEqual(client.get(path).status_code,200)
            for lang in ('ru','en'):
                self.assertIn(path,client.get(f'/{lang}/projects/{slug}/').get_data(as_text=True))
        with patch.dict(os.environ,{},clear=True):
            text=create_app().test_client().get('/ru/').get_data(as_text=True)
            self.assertIn('https://t.me/prog_reader',text)
            self.assertIn('@prog_reader',text)

    def test_contact_and_invalid_origin(self):
        with patch.dict(os.environ,{'PORTFOLIO_TELEGRAM':'example_handle'}):
            self.assertIn('https://t.me/example_handle',create_app().test_client().get('/en/').get_data(as_text=True))
        with patch.dict(os.environ,{'PORTFOLIO_SITE_URL':'https://evil.example/path'}):
            with self.assertRaises(ValueError): create_app()

if __name__=='__main__': unittest.main()
