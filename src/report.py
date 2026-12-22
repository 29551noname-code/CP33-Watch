"""Publish immediately, with an offline fallback for the existing file link."""
import json,time
from rules import BASE,ROOT,TZ,datetime
import stream
def stamp(t=None):
    return datetime.fromtimestamp(t or time.time(),TZ).strftime('%m-%d %H:%M:%S')

def write(name,text):
    p=BASE/name
    tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(text,encoding='utf-8')
    for i in range(8):
        try:tmp.replace(p);return
        except PermissionError:
            if i==7:raise
            time.sleep(.08)

def update(status):
    data=stream.publish(status)
    write('status.json',json.dumps(status,ensure_ascii=False,indent=2))
    try:
        write('panel-data.js','window.cp33Update('+data+');\n')
        template=ROOT/'panel.html'
        page=BASE/'status.html'
        if template.is_file() and (not page.exists() or template.read_bytes()!=page.read_bytes()):
            write('status.html',template.read_text(encoding='utf-8'))
    except OSError:
        # Local preview locks must not stop the actual observer.
        pass
