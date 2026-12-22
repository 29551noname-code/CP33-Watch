"""Create a Windows ZIP and an allow-listed source ZIP, never copy local app data."""
from __future__ import annotations
import argparse
import hashlib
from pathlib import Path
import re
import shutil
from zipfile import ZIP_DEFLATED,ZipFile

ROOT=Path(__file__).resolve().parents[1]
DOCS=('README.md','QUICKSTART.txt','THIRD_PARTY.md','VERIFICATION.md','LICENSE')
MEDIA=('docs/setup-preview.gif',)+tuple(
    f'docs/screenshots/{name}.png'
    for name in ('console','dashboard','login','pending','ready','start','viewer')
)
STEM='CP33Watch-Windows-x64'
TUTORIAL=('CP33Watch-Setup-zh-CN.mp4','CP33Watch-Setup-zh-CN.srt')
VERSION=re.search(r"VERSION = '([0-9.]+)'",(ROOT/'src/paths.py').read_text('utf-8')).group(1)

def source_files():
    files=[ROOT/f for f in (*DOCS,*MEDIA,'.github/ISSUE_TEMPLATE/bug.yml',
                             '.gitignore','requirements.txt','requirements-build.txt')]
    for folder,extensions in [('src',{'.js','.html','.py'}),('scripts',{'.py','.ps1','.cmd'}),('tests',{'.py'})]:
        files.extend(p for p in (ROOT/folder).iterdir() if p.is_file() and p.suffix in extensions)
    for p in sorted(files):
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(ROOT):raise ValueError(p.name)
        if p.relative_to(ROOT).as_posix() in MEDIA:
            yield p
            continue
        code=p.read_text(encoding='utf-8-sig')
        if re.search(r'(?i)[A-Z]:[\\/]users[\\/]|(?<!\d)\d{17}[\dx](?!\d)|(?:gh[pousr]_|github_pat_)[\w]{20,}',code):
            raise ValueError('Check file before sharing: '+p.name)
        yield p

def archive(path,items):
    with ZipFile(path,'x',compression=ZIP_DEFLATED,compresslevel=7) as z:
        for p,relative in items:
            if p.is_symlink() or relative.is_absolute() or '..' in relative.parts:
                raise ValueError('Unsafe path')
            z.write(p,'CP33Watch/'+relative.as_posix())
    with ZipFile(path) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):
            raise RuntimeError('ZIP integrity error')
        print(path.name,len(z.namelist()),'files')

def package(build,out,tutorial=None):
    dist=build/'CP33Watch'
    single=build/(STEM+'.exe')
    if not single.is_file() or not (dist/'CP33Watch.exe').is_file():raise FileNotFoundError('Build both packages first')
    out.mkdir(exist_ok=True,parents=True)
    outputs=[out/single.name,out/(STEM+'.zip'),out/f'CP33Watch-{VERSION}-source.zip']
    if tutorial is not None:
        for name in TUTORIAL:
            p=tutorial/name
            if not p.is_file() or p.is_symlink() or p.stat().st_size==0:
                raise ValueError('Missing or unsafe tutorial file: '+name)
            outputs.append(out/name)
    sums=out/'SHA256SUMS.txt'
    if any(f.exists() for f in [*outputs,sums]):raise FileExistsError('Use a new release folder')
    src=list(source_files())
    files=[(ROOT/f,Path(f)) for f in (*DOCS,*MEDIA)]
    files.extend((dist/f,Path(f)) for f in ('CP33Watch.exe','stop.cmd','self-test.cmd'))
    for sub in ('licenses','_internal'):
        for p in sorted((dist/sub).rglob('*')):
            if not p.is_file():continue
            rel=p.relative_to(dist)
            if (p.suffix.lower() in ('.json','.log','.lock','.sqlite','.db','.cookie') or
                  p.name in ('Cookies','Login Data','History','Local State') or
                  any(x.lower().startswith('profile-') for x in rel.parts) or
                  not p.resolve().is_relative_to(dist.resolve())):raise ValueError('Review '+rel.as_posix())
            files.append((p,rel))
    for p in (ROOT/'src').iterdir():
        if p.suffix in ('.html','.js') and p.read_bytes()!=(dist/'_internal'/p.name).read_bytes():
            raise RuntimeError('Rebuild stale assets')
    shutil.copyfile(single,outputs[0])
    archive(outputs[1],files)
    archive(outputs[2],[(p,p.relative_to(ROOT)) for p in src])
    if tutorial is not None:
        for name in TUTORIAL:shutil.copyfile(tutorial/name,out/name)
    with sums.open('x',encoding='ascii',newline='\n') as f:
        for p in outputs:
            with p.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
            print(digest+'  '+p.name,file=f)
    print(sums.read_text())

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--build',type=Path,default=ROOT/'dist')
    args.add_argument('--out',type=Path,default=ROOT/'dist'/'release')
    args.add_argument('--tutorial',type=Path,help='Optional directory containing the reviewed MP4 and SRT')
    opts=args.parse_args()
    package(opts.build.resolve(),opts.out.resolve(),opts.tutorial)
