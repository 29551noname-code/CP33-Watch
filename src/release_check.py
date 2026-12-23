"""Check public CP33 Watch release metadata. Never download or launch assets."""
import http.client
import json
import re
from contextlib import closing

from paths import VERSION

_REPO = '29551noname-code/CP33-Watch'
_RELEASES = 'https://github.com/' + _REPO + '/releases'
URL = _RELEASES + '/latest'
_PATH = '/repos/' + _REPO + '/releases/latest'
_EXE = 'CP33Watch-Windows-x64.exe'
_LIMIT = 256 * 1024
_COMPONENT = r'(?:0|[1-9][0-9]{0,8})'
_VERSION = re.compile(rf'{_COMPONENT}\.{_COMPONENT}\.{_COMPONENT}')


def _parse(data):
    if not isinstance(data, dict):
        raise ValueError('无法识别 GitHub 发布信息')
    tag = data.get('tag_name')
    if (data.get('draft') is not False or data.get('prerelease') is not False
            or not isinstance(tag, str) or not tag.startswith('v')
            or not _VERSION.fullmatch(tag[1:])):
        return {'version': ''}
    if data.get('html_url') != f'{_RELEASES}/tag/{tag}':
        raise ValueError('发布页与项目不匹配')
    version = tag[1:]
    if tuple(map(int, version.split('.'))) <= tuple(map(int, VERSION.split('.'))):
        return {'version': ''}

    assets = data.get('assets')
    if not isinstance(assets, list):
        raise ValueError('未找到发布文件列表')
    matches = [a for a in assets if isinstance(a, dict) and a.get('name') == _EXE]
    if len(matches) != 1:
        raise ValueError('未找到唯一的 Windows 单文件版')
    asset = matches[0]
    if (asset.get('state') != 'uploaded' or type(asset.get('size')) is not int
            or asset['size'] <= 0
            or asset.get('browser_download_url') != f'{_RELEASES}/download/{tag}/{_EXE}'):
        raise ValueError('无法核实 Windows 单文件版')
    return {'version': version}


def read():
    # One fixed HTTPS request, without redirects, credentials or a browser session.
    headers = {'User-Agent': 'CP33Watch', 'Accept': 'application/vnd.github+json',
               'Accept-Encoding': 'identity', 'X-GitHub-Api-Version': '2026-03-10'}
    try:
        with closing(http.client.HTTPSConnection('api.github.com', timeout=4)) as conn:
            conn.request('GET', _PATH, headers=headers)
            resp = conn.getresponse()
            if resp.status != 200:
                raise OSError('GitHub 发布页暂不可用')
            media_type = resp.getheader('Content-Type', '').split(';')[0].strip().lower()
            if (media_type not in ('application/json', 'application/vnd.github+json')
                    or resp.getheader('Content-Encoding', 'identity').strip().lower() != 'identity'):
                raise ValueError('发布信息格式异常')
            length = resp.getheader('Content-Length')
            if length is not None and not 0 < int(length) <= _LIMIT:
                raise ValueError('发布信息长度异常')
            raw = resp.read(_LIMIT + 1)
            if len(raw) > _LIMIT or (length is not None and len(raw) != int(length)):
                raise ValueError('发布信息过长或不完整')
    except http.client.HTTPException as exc:
        raise OSError('读取 GitHub 发布信息失败') from exc
    try:
        data = json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError) as exc:
        raise ValueError('无法解析 GitHub 发布信息') from exc
    return _parse(data)
