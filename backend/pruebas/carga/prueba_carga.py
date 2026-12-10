"""Prueba de carga reproducible contra una instancia activa del SGDA.

Usa únicamente `httpx` (ya incluido en el grupo `dev`) y `asyncio`, sin dependencias
externas adicionales. Simula usuarios concurrentes recorriendo los endpoints de mayor
tráfico operativo (`/salud`, `/auth/me`, `/programacion/hoy`, `/periodos`, `/novedades`,
`/reportes/consumo`) y verifica objetivos de latencia (p95) y tasa de error.

Ejemplo de uso:
    uv run --directory backend python pruebas/carga/prueba_carga.py \
        --url http://127.0.0.1:8000 \
        --usuario cgomez \
        --clave <contrasena> \
        --usuarios 20 \
        --duracion 30
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time
from dataclasses import dataclass, field

import httpx

RUTAS_LECTURA = (
    "/api/v1/salud/vivo",
    "/api/v1/auth/me",
    "/api/v1/periodos",
    "/api/v1/novedades",
    "/api/v1/reportes/consumo",
)


@dataclass
class ResumenCarga:
    latencias_ms: list[float] = field(default_factory=list)
    exitos: int = 0
    errores: int = 0
    errores_por_ruta: dict[str, int] = field(default_factory=dict)

    def percentil(self, p: float) -> float:
        if not self.latencias_ms:
            return 0.0
        ordenadas = sorted(self.latencias_ms)
        idx = min(len(ordenadas) - 1, max(0, int(round((p / 100.0) * (len(ordenadas) - 1)))))
        return ordenadas[idx]


async def _trabajador(
    url_base: str,
    cookies: httpx.Cookies,
    fin: float,
    resumen: ResumenCarga,
    timeout_s: float,
) -> None:
    async with httpx.AsyncClient(base_url=url_base, cookies=cookies, timeout=timeout_s) as cliente:
        idx = 0
        while time.monotonic() < fin:
            ruta = RUTAS_LECTURA[idx % len(RUTAS_LECTURA)]
            idx += 1
            inicio = time.perf_counter()
            try:
                resp = await cliente.get(ruta)
                ms = (time.perf_counter() - inicio) * 1000.0
                resumen.latencias_ms.append(ms)
                if 200 <= resp.status_code < 400:
                    resumen.exitos += 1
                else:
                    resumen.errores += 1
                    clave = f"{ruta} ({resp.status_code})"
                    resumen.errores_por_ruta[clave] = resumen.errores_por_ruta.get(clave, 0) + 1
            except httpx.HTTPError as exc:
                ms = (time.perf_counter() - inicio) * 1000.0
                resumen.latencias_ms.append(ms)
                resumen.errores += 1
                clave = f"{ruta} ({type(exc).__name__})"
                resumen.errores_por_ruta[clave] = resumen.errores_por_ruta.get(clave, 0) + 1


async def ejecutar_carga(
    url_base: str,
    usuario: str | None,
    clave: str | None,
    usuarios_concurrentes: int,
    duracion_s: float,
    timeout_s: float,
) -> ResumenCarga:
    cookies = httpx.Cookies()
    if usuario and clave:
        async with httpx.AsyncClient(base_url=url_base, timeout=timeout_s) as cliente:
            r = await cliente.post(
                "/api/v1/auth/login",
                json={"usuario": usuario, "contrasena": clave},
            )
            if r.status_code != 200:
                raise RuntimeError(f"Login falló con estado {r.status_code}: {r.text}")
            cookies = cliente.cookies

    resumen = ResumenCarga()
    fin = time.monotonic() + duracion_s
    tareas = [
        asyncio.create_task(_trabajador(url_base, cookies, fin, resumen, timeout_s))
        for _ in range(usuarios_concurrentes)
    ]
    await asyncio.gather(*tareas)
    return resumen


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prueba de carga HTTP para el backend SGDA.")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="URL base del backend.")
    parser.add_argument("--usuario", default=None, help="Usuario para autenticar sesión.")
    parser.add_argument("--clave", default=None, help="Contraseña del usuario.")
    parser.add_argument("--usuarios", type=int, default=15, help="Usuarios concurrentes.")
    parser.add_argument("--duracion", type=float, default=15.0, help="Duración en segundos.")
    parser.add_argument("--timeout", type=float, default=10.0, help="Timeout por petición (s).")
    parser.add_argument("--p95-max-ms", type=float, default=500.0, help="Umbral SLO p95 (ms).")
    parser.add_argument(
        "--tasa-error-max",
        type=float,
        default=0.01,
        help="Tasa máxima de error permitida (0.01 = 1%).",
    )
    args = parser.parse_args(argv)

    inicio = time.monotonic()
    resumen = asyncio.run(
        ejecutar_carga(
            url_base=args.url.rstrip("/"),
            usuario=args.usuario,
            clave=args.clave,
            usuarios_concurrentes=args.usuarios,
            duracion_s=args.duracion,
            timeout_s=args.timeout,
        )
    )
    transcurrido = max(0.001, time.monotonic() - inicio)
    total = resumen.exitos + resumen.errores
    rps = total / transcurrido
    tasa_error = (resumen.errores / total) if total else 1.0
    p50 = resumen.percentil(50)
    p95 = resumen.percentil(95)
    p99 = resumen.percentil(99)
    media = statistics.fmean(resumen.latencias_ms) if resumen.latencias_ms else 0.0

    print(
        f"SGDA · Prueba de carga ({args.usuarios} usuarios, {transcurrido:.1f}s)\n"
        f"  Peticiones : {total} ({rps:.1f} req/s)\n"
        f"  Éxitos     : {resumen.exitos} | Errores: {resumen.errores} ({tasa_error * 100:.2f}%)\n"
        f"  Latencia   : media={media:.1f}ms  p50={p50:.1f}ms  p95={p95:.1f}ms  p99={p99:.1f}ms"
    )
    if resumen.errores_por_ruta:
        print("  Detalle de errores:")
        for ruta, cuenta in sorted(resumen.errores_por_ruta.items()):
            print(f"    - {ruta}: {cuenta}")

    if tasa_error > args.tasa_error_max or p95 > args.p95_max_ms:
        print(
            f"FALLO SLO: tasa_error={tasa_error:.4f} (máx {args.tasa_error_max}), "
            f"p95={p95:.1f}ms (máx {args.p95_max_ms}ms)",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
