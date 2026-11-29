import http.server, importlib.util, json, os, sys, threading
cdir = sys.argv[1]
assert not any(k.lower().endswith('_proxy') for k in os.environ)
spec = importlib.util.spec_from_file_location('cap_copy', os.path.join(cdir, 'capture_008m.py'))
cap = importlib.util.module_from_spec(spec); spec.loader.exec_module(cap)
BIG = b'{"a":"' + b'x' * 5000 + b'"}'
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        chunked = self.path == '/chunked'
        self.send_response(200)
        if chunked:
            self.send_header('Transfer-Encoding', 'chunked'); self.end_headers()
            for i in range(0, len(BIG), 1000):
                c = BIG[i:i+1000]; self.wfile.write(b'%x\r\n' % len(c) + c + b'\r\n')
            self.wfile.write(b'0\r\n\r\n')
        else:
            self.send_header('Content-Length', str(len(BIG))); self.end_headers(); self.wfile.write(BIG)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
b = 'http://127.0.0.1:%d' % srv.server_address[1]
for path in ('/len', '/chunked'):
    st, ru, body, err, eof, hd = cap.fetch(b + path, 'Reviewer Test r@example.invalid', 1000)
    print(path, {'status': st, 'saved': len(body), 'error': err, 'eof': eof})
srv.shutdown()
