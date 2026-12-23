"""Small operating-system differences. Ticket logic never lives here."""
import os, subprocess, sys

MAC = sys.platform == 'darwin'
FONT = 'PingFang SC' if MAC else 'Microsoft YaHei UI'

def font(size,*style):
    # Aqua draws at 72 dpi, so the same point size looks smaller than on Windows.
    return (FONT,size+3 if MAC else size,*style)

if MAC:
    import fcntl
    # flock belongs to the open file, so a second open in this process also conflicts.
    # lockf would not: running() has to see a lock held by the service thread.
    def lock(file):fcntl.flock(file.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    def unlock(file):fcntl.flock(file.fileno(),fcntl.LOCK_UN)
else:
    import msvcrt
    def lock(file):
        file.seek(0)
        msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
    def unlock(file):
        file.seek(0)
        msvcrt.locking(file.fileno(),msvcrt.LK_UNLCK,1)

def quiet():
    """Popen options for a child without a console window."""
    return {} if MAC else {'creationflags':subprocess.CREATE_NO_WINDOW}

def browser_startup(minimized):
    """Popen options for the browser. macOS windows are minimized after connecting."""
    if MAC:return {}
    startup=subprocess.STARTUPINFO()
    if minimized:
        startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow=7
    return {'startupinfo':startup}

def beep():
    if MAC:
        try:subprocess.Popen(['/usr/bin/afplay','/System/Library/Sounds/Glass.aiff'],stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:pass
    else:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)

def open_folder(path):
    if MAC:subprocess.Popen(['/usr/bin/open',str(path)])
    else:os.startfile(str(path))

class Awake:
    """Hold off idle sleep and App Nap while monitoring. Closing the lid still sleeps."""
    OPTIONS=0x00FFFFFF|(1<<20)  # NSActivityUserInitiated, idle system sleep disabled
    def __enter__(self):
        self.token=None
        if MAC:
            try:self.token=self._begin()
            except (OSError,AttributeError):pass
        return self
    def __exit__(self,*exc):
        if self.token:
            info,token=self.token
            self._send(info,b'endActivity:',None,[self.c.c_void_p],token)
            self._send(token,b'release',None,[])
            self.token=None
    def _send(self,target,name,result,types,*args):
        c=self.c
        call=c.CFUNCTYPE(result,c.c_void_p,c.c_void_p,*types)(('objc_msgSend',self.objc))
        return call(target,self.objc.sel_registerName(name),*args)
    def _begin(self):
        import ctypes as c
        self.c=c
        c.CDLL('/System/Library/Frameworks/Foundation.framework/Foundation')
        self.objc=c.CDLL('/usr/lib/libobjc.A.dylib')
        self.objc.objc_getClass.restype=self.objc.sel_registerName.restype=c.c_void_p
        self.objc.objc_getClass.argtypes=self.objc.sel_registerName.argtypes=[c.c_char_p]
        cls=self.objc.objc_getClass
        # This runs on a worker thread, which has no autorelease pool of its own.
        pool=self._send(cls(b'NSAutoreleasePool'),b'new',c.c_void_p,[])
        try:
            reason=self._send(cls(b'NSString'),b'stringWithUTF8String:',c.c_void_p,[c.c_char_p],b'CP33 ticket monitoring')
            info=self._send(cls(b'NSProcessInfo'),b'processInfo',c.c_void_p,[])
            token=self._send(info,b'beginActivityWithOptions:reason:',c.c_void_p,[c.c_uint64,c.c_void_p],self.OPTIONS,reason)
            if not token:return None
            self._send(token,b'retain',c.c_void_p,[])
            return info,token
        finally:self._send(pool,b'drain',None,[])

def button(parent,**options):
    """tk.Button on Windows. Aqua ignores its colors, so macOS uses a drawn label."""
    import tkinter as tk
    if not MAC:return tk.Button(parent,relief='flat',**options)
    return _flat(tk)(parent,**options)

_cached=None
def _flat(tk):
    global _cached
    if _cached:return _cached
    class FlatButton(tk.Label):
        def __init__(self,parent,command=None,activebackground=None,activeforeground=None,**options):
            self.command=command
            super().__init__(parent,takefocus=1,**options)
            # The default grey for disabled text vanishes on the dark buttons.
            if sum(self.winfo_rgb(self.cget('bg')))<3*0x8000:super().configure(disabledforeground='#8fb3aa')
            self.normal=self.cget('bg')
            self.pressed=activebackground or self.normal
            self.bind('<Button-1>',lambda e:self._paint(True))
            self.bind('<ButtonRelease-1>',self._release)
            self.bind('<space>',lambda e:self.invoke())
        def _paint(self,down):
            if str(self.cget('state'))!='disabled':super().configure(bg=self.pressed if down else self.normal)
        def _release(self,event):
            self._paint(False)
            if 0<=event.x<self.winfo_width() and 0<=event.y<self.winfo_height():self.invoke()
        def configure(self,cnf=None,**options):
            if 'command' in options:
                self.command=options.pop('command')
                if not cnf and not options:return None
            return super().configure(cnf,**options)
        config=configure
        def invoke(self):
            if str(self.cget('state'))!='disabled' and self.command:return self.command()
    _cached=FlatButton
    return _cached
