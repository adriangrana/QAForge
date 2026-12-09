"""Independent deterministic HTTP application with no database or outbound calls."""
import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import TCPServer
import json
import ssl
import time

PATHS = ("/", "/catalog", "/orders", "/support")
VARIANTS = ("clean", "defective")
PILOT_HOSTS = {profile: f"northstar-{profile}.qaforge.example" for profile in VARIANTS}
PRODUCTS = (
    {"sku": "LAB-001", "name": "Cuaderno Atlas", "price_cents": 1290, "stock": 12},
    {"sku": "LAB-002", "name": "Lampara Nova", "price_cents": 2490, "stock": 8},
)
STYLE = """*{box-sizing:border-box}body{margin:0;background:#f4f6fa;color:#19263c;font:16px system-ui,sans-serif}
header{background:#15263e;color:white;padding:24px max(5%,calc((100% - 1040px)/2))}
nav{display:flex;flex-wrap:wrap;gap:16px;margin-top:18px}nav a{color:white;text-decoration:none}
main{max-width:1040px;margin:32px auto;padding:0 20px}section{background:white;border:1px solid #dfe5ee;
border-radius:12px;padding:24px;margin:16px 0}.eyebrow{font-size:13px;font-weight:700;color:#455873;
letter-spacing:1px;text-transform:uppercase}h1{font-size:32px}h2{font-size:21px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px}
a{color:#174c95}label,input,textarea{display:block;width:100%;margin:8px 0}input,textarea{padding:10px;
border:1px solid #acbacd;border-radius:6px}button{padding:10px 18px;border:0;border-radius:6px}
footer{padding:24px;text-align:center;color:#455873}table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:12px;border-bottom:1px solid #dfe5ee}"""


def page(title, content):
    return ("<!doctype html><html lang='es'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{escape(title)} | Northstar Lab</title><style>{STYLE}</style></head>"
            "<body><header><strong>Northstar | QAForge Test Lab</strong>"
            '<nav aria-label="Principal"><a href="/">Inicio</a><a href="/catalog">Catalogo</a>'
            '<a href="/orders">Pedidos</a><a href="/support">Soporte</a></nav></header>'
            f"<main><p class='eyebrow'>Entorno ficticio de pruebas</p><h1>{escape(title)}</h1>{content}</main>"
            "<footer>Datos inventados | Solo lectura | Sin compras reales</footer></body></html>").encode("utf-8")


def response(variant, path):
    if variant not in VARIANTS:
        raise ValueError("Unknown lab variant")
    if path == "/healthz":
        return 200, "application/json", b'{"ok":true}'
    if path == "/api/products":
        products = [dict(p) for p in PRODUCTS]
        if variant == "defective":
            products[0]["stock"] = -1
        return 200, "application/json", json.dumps({"products": products}, separators=(",", ":")).encode("ascii")
    if path == "/api/summary":
        return 200, "application/json", json.dumps({"available": variant == "clean", "order_count": 1}, separators=(",", ":")).encode("ascii")
    status = 200
    if path == "/":
        title = "Panel de tienda"
        content = ("<section><h2>Bienvenido a Northstar</h2><p>Una tienda ficticia de material de oficina.</p></section>"
                   '<div class="grid"><section><h2>Productos</h2><p>2 referencias</p><a href="/catalog">Ver catalogo</a></section>'
                   '<section><h2>Pedidos</h2><p>1 pedido demo</p><a href="/orders">Consultar pedidos</a></section>'
                   '<section><h2>Ayuda</h2><a href="/support">Centro de soporte</a></section></div>')
    elif path == "/catalog":
        title = "Catalogo"
        if variant == "defective":
            status, content = 404, "<section><h2>Catalogo no disponible</h2><p>Error de prueba 404.</p></section>"
        else:
            content = '<div class="grid">' + "".join(
                f"<section><h2>{escape(p['name'])}</h2><p>{p['price_cents']/100:.2f} EUR</p>"
                f"<p>Stock: {p['stock']}</p><small>{escape(p['sku'])}</small></section>" for p in PRODUCTS) + "</div>"
    elif path == "/orders":
        title = "Pedidos"
        if variant == "defective":
            status, content = 500, "<section><h2>No se pudieron cargar los pedidos</h2><p>Error de prueba 500.</p></section>"
        else:
            content = ("<section><table><thead><tr><th>Referencia</th><th>Estado</th><th>Total</th></tr></thead>"
                       "<tbody><tr><td>DEMO-1001</td><td>Entregado</td><td>12.90 EUR</td></tr></tbody></table></section>")
    elif path == "/support":
        title = "Soporte"
        content = ("<section><h2>Formulario de muestra</h2><p>No se guarda ni se envia informacion.</p>"
                   "<form><label for='email'>Correo de prueba</label><input id='email' type='email' disabled>"
                   "<label for='message'>Mensaje</label><textarea id='message' disabled></textarea>"
                   "<button type='button' disabled>Enviar (deshabilitado)</button></form></section>")
    else:
        status, title, content = 404, "Pagina no encontrada", "<section>Ruta inexistente.</section>"
    return status, "text/html; charset=utf-8", page(title, content)


class LabHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def send_body(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self.close_connection = True

    def do_GET(self):
        if self.server.pilot:
            valid = (self.headers.get("Host") == self.server.pilot_host
                     and not self.headers.get("Authorization")
                     and not self.headers.get("Cookie")
                     and self.path in PATHS)
            self.server.observed.append((self.path, valid))
            if not valid:
                self.send_body(400, "text/plain", b"Pilot request denied")
                return
        self.send_body(*response(self.server.variant, self.path))

    def do_HEAD(self):
        if self.server.pilot:
            self.server.observed.append(("HEAD", False))
            self.send_body(405, "text/plain", b"Read-only lab")
        else:
            self.send_body(*response(self.server.variant, self.path))

    def reject_write(self):
        if self.server.pilot:
            self.server.observed.append(("write", False))
        self.send_body(405, "text/plain", b"Read-only lab")

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = reject_write


class LabServer(HTTPServer):
    def __init__(self, address, variant, *, pilot=False, pilot_host="example.com"):
        if variant not in VARIANTS or pilot_host not in ("example.com", PILOT_HOSTS[variant]):
            raise ValueError("Invalid fixed lab identity")
        self.variant = variant
        self.pilot = pilot
        self.pilot_host = pilot_host
        self.observed = []
        self.sni = []
        self.context = None
        super().__init__(address, LabHandler)

    def server_bind(self):
        # HTTPServer normally performs getfqdn() on bind. No name resolution
        # is needed for this deterministic numeric-address lab.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def get_request(self):
        raw, address = super().get_request()
        raw.settimeout(5)
        if self.context is None:
            return raw, address
        try:
            return self.context.wrap_socket(raw, server_side=True), address
        except BaseException:
            raw.close()
            raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", choices=VARIANTS, required=True)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--pilot-host", default="example.com")
    args = parser.parse_args()
    if args.pilot and args.port != 443:
        parser.error("Isolated TLS pilot requires port 443")
    with LabServer(("0.0.0.0", args.port), args.variant, pilot=args.pilot, pilot_host=args.pilot_host) as server:
        if not args.pilot:
            server.serve_forever()
            return
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain("/cert/cert.pem", "/cert/key.pem")
        context.set_servername_callback(lambda sock, name, ctx: server.sni.append(name))
        server.context = context
        server.timeout = 0.5
        print("Split TLS upstream ready", flush=True)
        deadline = time.monotonic() + 75
        while len(server.observed) < len(PATHS) and time.monotonic() < deadline:
            server.handle_request()
        if server.observed != [(path, True) for path in PATHS] or server.sni != [server.pilot_host] * len(PATHS):
            raise RuntimeError("Lab pilot request sequence or TLS identity mismatch")
        print("Lab upstream verified four exact GETs and TLS SNI", flush=True)


if __name__ == "__main__":
    main()
