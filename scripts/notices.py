"""Ship licenses from the actual installed build dependencies."""
from pathlib import Path
from importlib import metadata
import sys, shutil
root=Path(sys.argv[1])/'licenses'
root.mkdir(exist_ok=True,parents=True)
py=Path(sys.base_prefix)
shutil.copyfile(py/'LICENSE.txt',root/'Python.txt')
for lib in ('tcl8.6','tk8.6'):
    f=py/'tcl'/lib/'license.terms'
    if f.exists():shutil.copyfile(f,root/(lib+'.txt'))
for package in ('websocket-client','PyInstaller','pyinstaller-hooks-contrib'):
    dist=metadata.distribution(package)
    files=[f for f in dist.files if f.name.upper().startswith(('LICENSE','COPYING','NOTICE'))]
    files=[f for f in files if dist.locate_file(f).stat().st_size]
    if not files:raise RuntimeError('Notices missing for '+package)
    for f in files:
        name=f.name if f.name.lower().endswith('.txt') else f.name+'.txt'
        shutil.copyfile(dist.locate_file(f),root/(package+'-'+name))
