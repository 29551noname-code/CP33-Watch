"""Public program assets and per-user data are always separate."""
import os, sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parent
if sys.platform == 'darwin':
    STATE = Path.home() / 'Library' / 'Application Support' / 'CP33Watch'
else:
    STATE = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local') / 'CP33Watch'
FROZEN = getattr(sys, 'frozen', False)
VERSION = '1.0.0'
if not FROZEN:
    for key, directory, script in [('TCL_LIBRARY','tcl8.6','init.tcl'),('TK_LIBRARY','tk8.6','tk.tcl')]:
        location=Path(sys.base_prefix)/'tcl'/directory
        if (location/script).is_file():os.environ[key]=str(location)

def command(*args):
    prefix = [sys.executable] if FROZEN else [sys.executable, '-X', 'utf8', '-B', str(ASSETS / 'main.py')]
    return prefix + list(args)
