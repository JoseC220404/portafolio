# Proyectos

Cada subcarpeta es un proyecto independiente con este contrato mínimo:

```text
projects/<nombre>/
├── README.md          # qué hace, cómo ejecutarlo, resultados y limitaciones
├── backend/           # aplicación / pipelines (opcional)
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── tests/         # pytest
├── frontend/          # demo estática (opcional)
├── docs/              # decisiones técnicas, model card, diagramas
└── .gitignore         # datos pesados y entornos
```

## Añadir uno nuevo

1. Crear `projects/<nombre>/` con la estructura anterior.
2. Documentar en su README el propósito, el stack y cómo reproducirlo.
3. Añadir la fila correspondiente en el README raíz y una tarjeta en `docs/index.html`.
4. Si tiene tests Python, ampliar `.github/workflows/ci.yml` con su
   `requirements-dev.txt` y comando de pytest.

## Convenciones

- Nombres en `kebab-case`, en inglés.
- Dependencias fijadas con `==` en `requirements.txt`.
- Proyectos Node usan `package.json`, `npm test` y `tools/serve.mjs`
  (ver `password-auditor`), sin dependencias en runtime.
- Nada de credenciales ni datasets crudos: `.env` y `*.csv` grandes se ignoran.
- Todo resultado reportable lleva su comando de reproducción.
