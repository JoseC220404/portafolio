import { createReadStream } from 'node:fs';
import { stat } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, join, normalize, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const DEFAULT_ROOT = fileURLToPath(new URL('..', import.meta.url));

const MIME_TYPES = new Map([
  ['.html', 'text/html; charset=utf-8'],
  ['.css', 'text/css; charset=utf-8'],
  ['.js', 'text/javascript; charset=utf-8'],
  ['.mjs', 'text/javascript; charset=utf-8'],
  ['.md', 'text/markdown; charset=utf-8'],
  ['.png', 'image/png'],
  ['.svg', 'image/svg+xml'],
]);

/**
 * Cabeceras de seguridad. La CSP va como cabecera real (no solo meta) porque
 * `frame-ancestors` se ignora en el meta. Cualquier despliegue estático debe
 * replicar estas cabeceras; ver `docs/05-seguridad.md`.
 */
export const SECURITY_HEADERS = Object.freeze({
  'Content-Security-Policy':
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; " +
    "connect-src 'none'; font-src 'none'; object-src 'none'; base-uri 'none'; " +
    "form-action 'none'; frame-ancestors 'none'",
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Permissions-Policy':
    'camera=(), microphone=(), geolocation=(), payment=(), usb=(), ' +
    'clipboard-read=(), clipboard-write=()',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Resource-Policy': 'same-origin',
});

/**
 * Servidor estático mínimo para desarrollo local:
 * - escucha solo en loopback por defecto;
 * - sin listado de directorios y con lista blanca de extensiones;
 * - rechaza rutas con `..`, segmentos ocultos y métodos distintos de GET/HEAD;
 * - sirve el HTML con `Cache-Control: no-store`.
 */
export function createStaticServer({ root = DEFAULT_ROOT, logger = null } = {}) {
  const rootPath = normalize(resolve(root)).replace(/[\\/]+$/, '');
  const rootPrefix = rootPath + sep;

  return createServer(async (request, response) => {
    if (logger) {
      const loggedPath = String(request.url ?? '/').split('?')[0];
      response.on('finish', () => {
        logger(`${request.method} ${loggedPath} ${response.statusCode}`);
      });
    }

    const send = (status, headers = {}) => {
      response.writeHead(status, { ...SECURITY_HEADERS, ...headers });
      response.end();
    };

    if (request.method !== 'GET' && request.method !== 'HEAD') {
      send(405, { Allow: 'GET, HEAD' });
      return;
    }

    let pathname;
    try {
      const url = new URL(request.url ?? '/', 'http://localhost');
      pathname = decodeURIComponent(url.pathname);
    } catch {
      send(400);
      return;
    }

    if (pathname === '/') {
      send(302, { Location: '/frontend/' });
      return;
    }
    if (pathname.endsWith('/')) pathname += 'index.html';
    if (pathname.includes('\0')) {
      send(400);
      return;
    }

    const segments = pathname.split('/').filter(Boolean);
    if (segments.some((part) => part === '..' || part.startsWith('.'))) {
      send(404);
      return;
    }

    const filePath = join(rootPath, ...segments);
    if (!filePath.startsWith(rootPrefix)) {
      send(404);
      return;
    }

    const contentType = MIME_TYPES.get(extname(filePath).toLowerCase());
    if (!contentType) {
      send(404);
      return;
    }

    let info;
    try {
      info = await stat(filePath);
    } catch {
      send(404);
      return;
    }
    if (!info.isFile()) {
      send(404);
      return;
    }

    const isHtml = contentType.startsWith('text/html');
    response.writeHead(200, {
      ...SECURITY_HEADERS,
      'Content-Type': contentType,
      'Content-Length': String(info.size),
      'Cache-Control': isHtml ? 'no-store' : 'no-cache',
    });

    if (request.method === 'HEAD') {
      response.end();
      return;
    }

    createReadStream(filePath)
      .on('error', () => response.destroy())
      .pipe(response);
  });
}

function parseArgs(argv) {
  const options = { port: 8080, host: '127.0.0.1', log: false };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    const [flag, inline] = argument.split('=');
    const value = inline ?? argv[index + 1];
    if (flag === '--port' && value) {
      options.port = Number(value);
      if (!inline) index += 1;
    } else if (flag === '--host' && value) {
      options.host = value;
      if (!inline) index += 1;
    } else if (flag === '--log') {
      options.log = true;
    } else if (flag === '--help' || flag === '-h') {
      options.help = true;
    }
  }
  return options;
}

const isEntryPoint =
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href;

if (isEntryPoint) {
  const { port, host, help, log } = parseArgs(process.argv.slice(2));
  if (help) {
    console.log(
      'Uso: node tools/serve.mjs [--port 8080] [--host 127.0.0.1] [--log]',
    );
    process.exit(0);
  }

  const server = createStaticServer({
    logger: log ? (line) => console.log(line) : null,
  });
  server.listen(port, host, () => {
    console.log(`Auditor de contraseñas: http://${host}:${port}/frontend/`);
    console.log('Ctrl+C para detener. Solo responde en loopback por defecto.');
  });
}
