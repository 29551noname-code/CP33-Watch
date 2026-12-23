"""Read-only live status for the local user. No paths map to arbitrary files."""
import json,threading,time,socket
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

BASE=Path(__file__).resolve().parent
HOST='127.0.0.1'
PORT=17333
condition=threading.Condition()
latest=None
sequence=0

def publish(status):
    global sequence,latest
    encoded=json.dumps(status,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
    with condition:
        latest=encoded
        sequence+=1
        condition.notify_all()
    return encoded.decode('utf-8')

class Local(ThreadingHTTPServer):
    daemon_threads=True
    # On POSIX this only skips TIME_WAIT after a restart, it never shares a live port.
    allow_reuse_address=not hasattr(socket,'SO_EXCLUSIVEADDRUSE')
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

class Page(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*a):pass
    def do_GET(self):
        expected='%s:%d'%(HOST,self.server.server_port)
        if (self.headers.get('Host')!=expected or self.headers.get('Origin') not in
            (None,'http://'+expected) or self.headers.get('Sec-Fetch-Site')=='cross-site'):
            self.send_error(403)
            return
        path=self.path.partition('?')[0]
        try:
            if path in ('/','/status.html') and (BASE/'panel.html').is_file():
                body=(BASE/'panel.html').read_bytes()
                kind='text/html; charset=utf-8'
            elif path=='/events':
                body=None
                kind='text/event-stream; charset=utf-8'
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type',kind)
            self.send_header('Cache-Control','no-cache, no-store, no-transform')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.send_header('Connection','close')
            self.close_connection=True
            if body is not None:self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            if body is not None:
                self.wfile.write(body)
                return
            last=-1
            self.connection.settimeout(5)
            self.wfile.write(b'retry: 1500\n\n')
            while True:
                with condition:
                    condition.wait_for(lambda: sequence!=last,timeout=8)
                    seq,data=sequence,latest
                if last!=seq and data is not None:
                    event=b'id: '+str(seq).encode()+b'\ndata: '+data+b'\n\n'
                else:event=b': ping\n\n'
                self.wfile.write(event)
                self.wfile.flush()
                last=seq
        except (ConnectionError,OSError):pass

def start(port=PORT):
    s=Local((HOST,port),Page)
    threading.Thread(target=s.serve_forever,name='status-view',daemon=True).start()
    return s
