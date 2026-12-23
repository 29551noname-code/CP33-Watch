"""Offline GitHub metadata fixtures. No release or binary is requested."""
import http.client
import json
import unittest
from unittest.mock import Mock, patch

import release_check as release

BASE = 'https://github.com/29551noname-code/CP33-Watch/releases'
EXE = 'CP33Watch-Windows-x64.exe'


def published(tag='v1.0.6'):
    return {'tag_name': tag, 'draft': False, 'prerelease': False,
            'html_url': f'{BASE}/tag/{tag}', 'body': 'ignored release notes',
            'assets': [{'name': 'README.md'},
                       {'name': EXE, 'size': 14000000, 'state': 'uploaded',
                        'browser_download_url': f'{BASE}/download/{tag}/{EXE}'}]}


class ReleaseCheck(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(release, 'VERSION', '1.0.5'))
        self.https = self.enterContext(patch.object(http.client, 'HTTPSConnection'))
        self.conn = self.https.return_value
        self.body = json.dumps(published()).encode('utf-8')
        self.headers = {'Content-Type': 'application/json; charset=utf-8',
                        'Content-Length': str(len(self.body))}
        self.resp = Mock(status=200, getheader=self.headers.get)
        self.resp.read.return_value = self.body
        self.conn.getresponse.return_value = self.resp

    def test_public_metadata_only(self):
        self.assertEqual(release.URL, BASE + '/latest')
        self.assertEqual(release.read(), {'version': '1.0.6'})
        self.https.assert_called_once_with('api.github.com', timeout=4)
        self.conn.request.assert_called_once_with(
            'GET', '/repos/29551noname-code/CP33-Watch/releases/latest',
            headers={'User-Agent': 'CP33Watch', 'Accept': 'application/vnd.github+json',
                     'Accept-Encoding': 'identity', 'X-GitHub-Api-Version': '2026-03-10'})
        self.resp.read.assert_called_once_with(release._LIMIT + 1)
        self.conn.close.assert_called_once()

    def test_numeric_comparison(self):
        for tag in ('v1.0.10', 'v1.1.0', 'v2.0.0'):
            with self.subTest(tag=tag):
                self.assertEqual(release._parse(published(tag)), {'version': tag[1:]})
        for tag in ('v1.0.5', 'v1.0.4', 'v0.99.99'):
            with self.subTest(tag=tag):
                self.assertEqual(release._parse(published(tag)), {'version': ''})

    def test_formal_release_only(self):
        for flag in ('draft', 'prerelease'):
            for value in (True, 0, 'false', None):
                with self.subTest(flag=flag, value=value):
                    self.assertEqual(release._parse({**published(), flag: value}), {'version': ''})
            incomplete = published()
            del incomplete[flag]
            self.assertEqual(release._parse(incomplete), {'version': ''})

    def test_only_canonical_tags(self):
        for tag in (None, 123, '', '1.0.6', 'v1.6', 'v1.0.6.1', 'V1.0.6', 'v01.0.6',
                    'v1.0.６', 'v1.0.6\n', 'v1.0.6-rc1', 'v1.0.6+build', 'v2.0.0/other'):
            with self.subTest(tag=tag):
                self.assertEqual(release._parse(published(tag)), {'version': ''})

    def test_repository_tag_and_asset_links_must_match_exactly(self):
        for container, field in (('release', 'html_url'), ('asset', 'browser_download_url')):
            data = published()
            target = data if container == 'release' else data['assets'][1]
            link = target[field]
            for value in (None, link.replace('https:', 'http:'), link + '?file=other',
                          link.replace('github.com', 'github.com.example.org'),
                          link.replace('CP33-Watch', 'other'), link.replace('v1.0.6', 'v1.0.7')):
                with self.subTest(url=value), self.assertRaises(ValueError):
                    target[field] = value
                    release._parse(data)

    def test_one_uploaded_windows_executable_required(self):
        exe = published()['assets'][1]
        for assets in (None, [], {}, [None], [exe, exe], [dict(exe, name='other.exe')],
                       [dict(exe, state='starter')], [dict(exe, size=0)], [dict(exe, size=True)]):
            with self.subTest(assets=assets), self.assertRaises(ValueError):
                release._parse(dict(published(), assets=assets))

    def test_no_redirect_or_retry(self):
        self.headers['Location'] = 'https://example.org/'
        for status in (301, 302, 307, 308, 401, 403, 404, 429, 503):
            self.conn.reset_mock()
            self.resp.status = status
            with self.subTest(status=status), self.assertRaises(OSError):
                release.read()
            self.conn.request.assert_called_once()
            self.conn.close.assert_called_once()
            self.resp.read.assert_not_called()

    def test_bounded_json_only(self):
        for key, value in [('Content-Encoding', 'gzip'), ('Content-Type', 'text/html'),
                           ('Content-Length', 'bad'), ('Content-Length', str(len(self.body) + 1)),
                           ('Content-Length', str(release._LIMIT + 1))]:
            with self.subTest(header=value), patch.dict(self.headers, {key: value}), self.assertRaises(ValueError):
                release.read()
        del self.headers['Content-Length']
        self.assertEqual(release.read(), {'version': '1.0.6'})
        for payload in (b'[]', b'{', b'\xff', b'[' * 2000, self.body + b' ' * release._LIMIT):
            with self.subTest(length=len(payload)), self.assertRaises(ValueError):
                self.resp.read.return_value = payload
                release.read()

    def test_transport_failure_closes_connection(self):
        for exc in (TimeoutError(), http.client.IncompleteRead(b''), http.client.BadStatusLine('bad')):
            self.conn.reset_mock()
            self.conn.getresponse.side_effect = exc
            with self.subTest(error=type(exc)), self.assertRaises(OSError):
                release.read()
            self.conn.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
