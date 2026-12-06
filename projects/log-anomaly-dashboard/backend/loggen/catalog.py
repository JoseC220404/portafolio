"""Catálogos estáticos usados por el generador de logs.

Los rangos de IP pertenecen a TEST-NET-1/2/3 (RFC 5737): son direcciones
reservadas para documentación, así que el dataset no contiene IPs reales.
"""

from __future__ import annotations

# (path, peso relativo, método)
NORMAL_PATHS: tuple[tuple[str, float, str], ...] = (
    ("/", 18.0, "GET"),
    ("/index.html", 5.0, "GET"),
    ("/assets/app.js", 6.0, "GET"),
    ("/assets/styles.css", 5.0, "GET"),
    ("/assets/logo.svg", 3.0, "GET"),
    ("/favicon.ico", 4.0, "GET"),
    ("/robots.txt", 1.5, "GET"),
    ("/sitemap.xml", 0.8, "GET"),
    ("/about", 3.0, "GET"),
    ("/pricing", 2.5, "GET"),
    ("/blog", 3.5, "GET"),
    ("/product/{id}", 9.0, "GET"),
    ("/search?q=shoes", 4.0, "GET"),
    ("/login", 4.0, "POST"),
    ("/signup", 1.2, "POST"),
    ("/api/v1/products", 10.0, "GET"),
    ("/api/v1/products/{id}", 7.0, "GET"),
    ("/api/v1/orders", 3.0, "POST"),
    ("/api/v1/checkout", 2.0, "POST"),
    ("/api/v1/export", 0.4, "GET"),
    ("/admin", 0.3, "GET"),
)

# Rutas típicas de escaneo automatizado.
SENSITIVE_PATHS: tuple[str, ...] = (
    "/.env",
    "/.git/config",
    "/wp-login.php",
    "/wp-admin/",
    "/phpmyadmin/",
    "/server-status",
    "/actuator/env",
    "/console",
    "/vendor/phpunit/phpunit/src/Util/PHP/eval-stdin.php",
    "/../../etc/passwd",
    "/api/v1/users/1",
    "/admin/config",
)

# (user-agent, peso relativo, tipo)
USER_AGENTS: tuple[tuple[str, float, str], ...] = (
    (
        (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        24.0,
        "desktop",
    ),
    (
        (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/18.2 Safari/605.1.15"
        ),
        10.0,
        "desktop",
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
        8.0,
        "desktop",
    ),
    (
        (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1"
        ),
        9.0,
        "mobile",
    ),
    (
        (
            "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
        ),
        7.0,
        "mobile",
    ),
    ("python-requests/2.32.3", 3.0, "bot"),
    ("curl/8.11.1", 2.0, "bot"),
    ("Go-http-client/2.0", 1.5, "bot"),
    ("sqlmap/1.8.7#stable (https://sqlmap.org)", 0.8, "bot"),
    ("Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)", 0.7, "bot"),
)

STATUS_CODES: tuple[int, ...] = (200, 301, 304, 401, 403, 404, 429, 500)
STATUS_PROBS: tuple[float, ...] = (0.812, 0.040, 0.070, 0.015, 0.010, 0.045, 0.003, 0.005)
