"""Gestor de tareas en segundo plano con progreso por pasos.

Las tareas se ejecutan en un ThreadPoolExecutor y su estado vive en memoria.
Cada tarea tiene una lista de pasos con estado: pendiente, en_curso, ok o error.
"""
import copy
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

MAX_TAREAS = 50
RETENCION_SEGUNDOS = 3600
MAX_WORKERS = 2

_ejecutor = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="tarea")
_lock = threading.Lock()
_tareas = {}


class Progreso:
    """Objeto que reciben las tareas para informar de su avance."""

    def __init__(self, tarea_id):
        self.id = tarea_id

    def paso(self, indice, estado, detalle=""):
        with _lock:
            tarea = _tareas.get(self.id)
            if not tarea:
                return
            if 0 <= indice < len(tarea["pasos"]):
                paso = tarea["pasos"][indice]
                paso["estado"] = estado
                if detalle:
                    paso["detalle"] = str(detalle)[:300]
            tarea["actualizada"] = time.time()

    def agregar(self, textos):
        with _lock:
            tarea = _tareas.get(self.id)
            if not tarea:
                return
            for texto in textos:
                tarea["pasos"].append({"texto": texto, "estado": "pendiente", "detalle": ""})
            tarea["actualizada"] = time.time()


def _limpiar_antiguas():
    ahora = time.time()
    for tarea_id, tarea in list(_tareas.items()):
        if tarea["estado"] in {"terminada", "error"} and ahora - tarea["actualizada"] > RETENCION_SEGUNDOS:
            _tareas.pop(tarea_id, None)

    if len(_tareas) >= MAX_TAREAS:
        acabadas = sorted(
            (t for t in _tareas.values() if t["estado"] in {"terminada", "error"}),
            key=lambda t: t["actualizada"],
        )
        while len(_tareas) >= MAX_TAREAS and acabadas:
            _tareas.pop(acabadas.pop(0)["id"], None)


def _resumen(tarea):
    total = len(tarea["pasos"])
    hechos = sum(1 for paso in tarea["pasos"] if paso["estado"] in {"ok", "error"})
    return {
        "id": tarea["id"],
        "tipo": tarea["tipo"],
        "titulo": tarea["titulo"],
        "estado": tarea["estado"],
        "mensaje": tarea["mensaje"],
        "pasos_hechos": hechos,
        "pasos_totales": total,
        "creada": tarea["creada"],
        "actualizada": tarea["actualizada"],
    }


def lanzar(tipo, titulo, pasos, funcion):
    """Crea una tarea, la inicia en segundo plano y devuelve su id.

    `funcion(progreso)` debe devolver un mensaje de texto o una tupla
    (mensaje, exito). Si lanza una excepción la tarea termina con error.
    """
    tarea_id = uuid.uuid4().hex[:12]
    with _lock:
        _limpiar_antiguas()
        _tareas[tarea_id] = {
            "id": tarea_id,
            "tipo": tipo,
            "titulo": titulo,
            "estado": "pendiente",
            "mensaje": "",
            "pasos": [{"texto": texto, "estado": "pendiente", "detalle": ""} for texto in pasos],
            "creada": time.time(),
            "actualizada": time.time(),
        }
        _ejecutor.submit(_ejecutar, tarea_id, funcion)
    return tarea_id


def _cerrar(tarea_id, estado, mensaje):
    with _lock:
        tarea = _tareas.get(tarea_id)
        if not tarea:
            return
        tarea["estado"] = estado
        tarea["mensaje"] = str(mensaje)[:500]
        tarea["actualizada"] = time.time()


def _ejecutar(tarea_id, funcion):
    with _lock:
        tarea = _tareas.get(tarea_id)
        if not tarea:
            return
        tarea["estado"] = "en_curso"
        tarea["actualizada"] = time.time()

    try:
        resultado = funcion(Progreso(tarea_id))
    except Exception as error:  # noqa: BLE001 - la tarea debe registrar cualquier fallo
        _cerrar(tarea_id, "error", error)
        return

    if isinstance(resultado, tuple):
        mensaje, exito = resultado
    else:
        mensaje, exito = resultado, True

    _cerrar(tarea_id, "terminada" if exito else "error", mensaje)


def obtener(tarea_id):
    with _lock:
        tarea = _tareas.get(tarea_id)
        return copy.deepcopy(tarea) if tarea else None


def listar():
    with _lock:
        ordenadas = sorted(_tareas.values(), key=lambda t: t["creada"], reverse=True)
        return [_resumen(t) for t in ordenadas]
