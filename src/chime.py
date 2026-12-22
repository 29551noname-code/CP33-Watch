"""A short, local bell. No player app, network access or system volume changes."""
from array import array
from functools import lru_cache
from io import BytesIO
from math import exp, pi, sin
from threading import Thread
import wave
import winsound

@lru_cache(maxsize=2)
def bell(payment=False):
    rate=24000
    times=(0.,.36) if payment else (0.,)
    pcm=array('h')
    for i in range(int(rate*(times[-1]+.78))):
        t=i/rate
        value=0.
        for n,start in enumerate(times):
            x=t-start
            if x<0:continue
            w=2*pi*(1318.51 if n else 1046.50)*x
            value+=min(1,x/.006)*exp(-6.8*x)*(sin(w)+.23*sin(w*2.01)+.075*sin(w*3.99))
        pcm.append(round(15800*value))
    out=BytesIO()
    with wave.open(out,'wb') as f:
        f.setparams((1,2,rate,0,'NONE','not compressed'))
        f.writeframes(pcm.tobytes())
    return out.getvalue()

def sound(payment=False):
    try:
        winsound.PlaySound(bell(payment),winsound.SND_MEMORY|winsound.SND_NODEFAULT)
    except (RuntimeError,OSError):
        try:winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except (RuntimeError,OSError):pass

def notify(*,payment=False,test=False):
    if test:
        # Validate the same bytes silently on the target computer.
        with wave.open(BytesIO(bell(payment)),'rb') as f:
            if f.getnframes()==0:raise ValueError('empty notification')
        return
    Thread(target=sound,args=(payment,),name='CP33-chime',daemon=True).start()
