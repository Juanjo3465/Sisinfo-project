"""Ajustes de `cierre` (P9) sobre registros: se aplican con los servicios de los módulos
dueños [API 12 «Ajustes»], [MD 12].

| Clase | Módulo dueño | Función |
|---|---|---|
| `dieta`, `observacion` | P3 | `programacion.aplicar_ajuste_programacion` |
| `peticion` | P4 | `peticiones.aplicar_ajuste_peticion` |
| `envio` | P5 | `envios.aplicar_ajuste_envio` |
| `comida_medico` | P7 | `consumos_medicos.aplicar_ajuste_comida` |

`ajuste_detalle.tabla` guarda el **nombre de la tabla** del modelo de datos
(`dieta_programada`, `observacion_dieta`, `peticion_extra`, `envio`, `comida_medico`),
con el id real y `antes`/`despues`. El valor lo calcula el **servidor** con el costo
vigente en la fecha de cada registro: «añadir» suma, «anular» resta y «modificar» suma la
diferencia. `previsualizar` usa las mismas reglas sin escribir.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from sgda.core.errores import DatosInvalidos
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.cierre import operativas, puertos
from sgda.modulos.consumos_medicos import servicio as consumos
from sgda.modulos.envios import servicio as envios
from sgda.modulos.peticiones import servicio as peticiones
from sgda.modulos.programacion import servicio as programacion

TABLA_POR_CLASE = {
    "dieta": "dieta_programada",
    "observacion": "observacion_dieta",
    "peticion": "peticion_extra",
    "envio": "envio",
    "comida_medico": "comida_medico",
}
CERO = Decimal("0")


@dataclass
class Aplicado:
    tabla: str
    registro_id: int
    antes: dict | None
    despues: dict | None
    valor: Decimal


def valor_de_cobro(db: Session, cobro: dict | None) -> Decimal:
    """Costo vigente × cantidad de lo que se cobra de un registro (0 si nada)."""
    if not cobro:
        return CERO
    fecha = (
        cobro["fecha"]
        if isinstance(cobro["fecha"], date)
        else date.fromisoformat(str(cobro["fecha"]))
    )
    costo = puertos.costo_vigente(db, cobro["menu_dieta_id"], cobro["franja_id"], fecha)
    return costo * int(cobro.get("cantidad") or 1)


def _cobro_elemento(info: dict, *, con_franja: bool) -> dict:
    return {
        "menu_dieta_id": info["menu_dieta_id"],
        "franja_id": info["franja_id"] if con_franja else None,
        "fecha": info["fecha"],
        "cantidad": info.get("cantidad", 1),
    }


def valor_de_elementos(db: Session, elementos: dict | None) -> Decimal:
    """Valor de lo que incluye (o incluiría) un envío: dietas, observaciones y peticiones."""
    if not elementos:
        return CERO
    datos = programacion.datos_para_novedad(
        db,
        dieta_ids=elementos.get("dietas", []),
        observacion_ids=elementos.get("observaciones", []),
    )
    total = sum(
        (valor_de_cobro(db, _cobro_elemento(i, con_franja=True)) for i in datos["dietas"].values()),
        CERO,
    )
    total += sum(
        (
            valor_de_cobro(db, _cobro_elemento(i, con_franja=False))
            for i in datos["observaciones"].values()
        ),
        CERO,
    )
    for info in peticiones.datos_para_novedad(db, elementos.get("peticiones", [])).values():
        total += valor_de_cobro(db, _cobro_elemento(info, con_franja=info["es_dieta"]))
    return total


def _cobro_comida(comida: dict | None) -> dict | None:
    """Una comida de médico se paga solo si es liquidable (convenio y marcación)."""
    if not comida or not comida.get("liquidable"):
        return None
    return {
        "menu_dieta_id": comida["menu_dieta_id"],
        "franja_id": comida["franja_id"],
        "fecha": comida["fecha"],
        "cantidad": 1,
    }


def _exigir(registro, *, con_id: bool) -> None:
    if con_id and registro.id is None:
        raise DatosInvalidos({"registros": f"Indica el id del registro ({registro.clase})."})
    if not con_id and not registro.datos:
        raise DatosInvalidos({"registros": f"Indica los datos del registro ({registro.clase})."})


# --- Aplicar ------------------------------------------------------------------------------


def aplicar(
    db: Session, usuario: UsuarioActual, accion: str, registro, observacion: str
) -> Aplicado:
    """Aplica un registro del ajuste con su módulo dueño y devuelve el detalle y su valor."""
    _exigir(registro, con_id=accion != "anadir")
    clase = registro.clase
    if clase in ("dieta", "observacion"):
        r = programacion.aplicar_ajuste_programacion(
            db,
            clase=clase,
            accion=accion,
            usuario_id=usuario.id,
            registro_id=registro.id,
            datos=registro.datos,
        )
        valor = valor_de_cobro(db, r["cobro_despues"]) - valor_de_cobro(db, r["cobro_antes"])
        return Aplicado(r["tabla"], r["registro_id"], r["antes"], r["despues"], valor)
    if clase == "peticion":
        r = peticiones.aplicar_ajuste_peticion(
            db, accion=accion, usuario=usuario, peticion_id=registro.id, datos=registro.datos
        )
        valor = valor_de_cobro(db, r["cobro_despues"]) - valor_de_cobro(db, r["cobro_antes"])
        return Aplicado(r["tabla"], r["registro_id"], r["antes"], r["despues"], valor)
    if clase == "envio":
        r = envios.aplicar_ajuste_envio(
            db, accion=accion, usuario_id=usuario.id, envio_id=registro.id, datos=registro.datos
        )
        valor = valor_de_elementos(db, r["elementos_enviados"]) - valor_de_elementos(
            db, r["elementos_liberados"]
        )
        return Aplicado(r["tabla"], r["registro_id"], r["antes"], r["despues"], valor)
    # comida_medico (P7)
    datos = registro.datos or {}
    antes = consumos.obtener_comida_para_liquidacion(db, registro.id) if registro.id else None
    r = consumos.aplicar_ajuste_comida(
        db,
        usuario=usuario,
        accion=accion,
        motivo=observacion,
        comida_medico_id=registro.id,
        medico_id=datos.get("medico_id"),
        fecha=date.fromisoformat(str(datos["fecha"])) if datos.get("fecha") else None,
        franja_id=datos.get("franja_id"),
        menu_dieta_id=datos.get("menu_dieta_id"),
        marcacion_id=datos.get("marcacion_id"),
    )
    despues = consumos.obtener_comida_para_liquidacion(db, int(r["registro_id"]))
    valor = valor_de_cobro(db, _cobro_comida(despues)) - valor_de_cobro(db, _cobro_comida(antes))
    return Aplicado(r["tabla"], int(r["registro_id"]), r["antes"], r["despues"], valor)


# --- Previsualizar (mismas reglas, sin escribir) ------------------------------------------


def _con_cambios(cobro: dict | None, datos: dict) -> dict | None:
    if cobro is None:
        return None
    nuevo = dict(cobro)
    for campo in ("menu_dieta_id", "cantidad"):
        if datos.get(campo) is not None:
            nuevo[campo] = int(datos[campo])
    return nuevo


def previsualizar(db: Session, accion: str, registro) -> Decimal:
    _exigir(registro, con_id=accion != "anadir")
    datos = registro.datos or {}
    clase = registro.clase
    if clase in ("dieta", "observacion", "peticion"):
        if accion == "anadir":
            if clase == "observacion":
                dieta = programacion.datos_para_novedad(db, dieta_ids=[int(datos["dieta_id"])])
                fecha = dieta["dietas"][int(datos["dieta_id"])]["fecha"]
                nuevo = {
                    "menu_dieta_id": int(datos["menu_dieta_id"]),
                    "franja_id": None,
                    "fecha": fecha,
                    "cantidad": int(datos.get("cantidad") or 1),
                }
            else:
                nuevo = {
                    "menu_dieta_id": int(datos["menu_dieta_id"]),
                    "franja_id": int(datos["franja_id"]) if clase == "dieta" else None,
                    "fecha": datos["fecha"],
                    "cantidad": int(datos.get("cantidad") or 1),
                }
            return valor_de_cobro(db, nuevo)
        actual = (
            peticiones.cobro_de_peticion(db, registro.id)
            if clase == "peticion"
            else programacion.cobro_de_programacion(db, clase, registro.id)
        )
        nuevo = None if accion == "anular" else _con_cambios(actual, datos)
        return valor_de_cobro(db, nuevo) - valor_de_cobro(db, actual)
    if clase == "envio":
        if accion == "anadir":
            pendientes = operativas.pendientes_de_seccion(
                db,
                date.fromisoformat(str(datos["fecha"])),
                int(datos["franja_id"]),
                int(datos["seccion_id"]),
            )
            return valor_de_elementos(db, pendientes)
        if accion == "anular":
            return -valor_de_elementos(db, envios.valor_base_de_envio(db, registro.id))
        return CERO
    # comida_medico: añadir se estima con el costo del menú (si luego no es liquidable, el
    # ajuste real vale 0; el detalle del ajuste muestra el valor definitivo).
    actual = (
        _cobro_comida(consumos.obtener_comida_para_liquidacion(db, registro.id))
        if (registro.id)
        else None
    )
    if accion == "anadir":
        nuevo: dict[str, Any] | None = {
            "menu_dieta_id": datos.get("menu_dieta_id"),
            "franja_id": datos.get("franja_id"),
            "fecha": datos["fecha"],
            "cantidad": 1,
        }
    elif accion == "anular":
        nuevo = None
    else:
        nuevo = _con_cambios(actual, datos)
    return valor_de_cobro(db, nuevo) - valor_de_cobro(db, actual)


def fecha_del_registro(db: Session, accion: str, registro) -> date | None:
    """Fecha de servicio del registro, para exigir que sea del periodo del ajuste."""
    datos = registro.datos or {}
    if accion == "anadir":
        if datos.get("fecha"):
            return date.fromisoformat(str(datos["fecha"]))
        if registro.clase == "observacion" and datos.get("dieta_id"):
            info = programacion.datos_para_novedad(db, dieta_ids=[int(datos["dieta_id"])])
            return info["dietas"][int(datos["dieta_id"])]["fecha"]
        return None
    clase = registro.clase
    if clase == "dieta":
        return programacion.datos_para_novedad(db, dieta_ids=[registro.id])["dietas"][registro.id][
            "fecha"
        ]
    if clase == "observacion":
        return programacion.datos_para_novedad(db, observacion_ids=[registro.id])["observaciones"][
            registro.id
        ]["fecha"]
    if clase == "peticion":
        return peticiones.datos_para_novedad(db, [registro.id])[registro.id]["fecha"]
    if clase == "envio":
        return envios.fecha_de_envio(db, registro.id)
    comida = consumos.obtener_comida_para_liquidacion(db, registro.id)
    return date.fromisoformat(comida["fecha"]) if comida else None


__all__ = ["TABLA_POR_CLASE", "aplicar", "fecha_del_registro", "previsualizar"]
