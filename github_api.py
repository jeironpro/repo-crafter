import base64
import json
import re
import time
from urllib.parse import quote

import requests

from config import GITHUB_USER, GITHUB_TOKEN, DIR_DATOS

API_GITHUB = "https://api.github.com/user/repos"
GITIGNORE_REPO = "https://api.github.com/repos/github/gitignore/contents"

CABECERAS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json"
}

# Tiempo máximo de espera de cada petición HTTP (segundos)
TIMEOUT = 15

# Reintentos ante fallos transitorios y límites de la API
MAX_REINTENTOS = 3
ESPERA_BASE = 1
ESPERA_MAXIMA = 60

# Límite de páginas al recorrer /user/repos (100 repos por página)
MAX_PAGINAS = 100

# Nombre permitido para un template de .gitignore
NOMBRE_TEMPLATE_RE = re.compile(r"^[A-Za-z0-9._-]+$")

# TTL de la caché en memoria para lecturas de la API
CACHE_TTL_SEGUNDOS = 300
_cache = {}

# Respaldo en disco de la lista de repositorios para modo sin conexión
ARCHIVO_RESPALDO = "cache_repos.json"
_respaldo_usado = False
_respaldo_fecha = None


class LimiteAPIError(RuntimeError):
    """La API de GitHub agotó su límite de peticiones para este usuario."""


def limpiar_cache():
    _cache.clear()


def _ruta_respaldo():
    return DIR_DATOS / ARCHIVO_RESPALDO


def borrar_cache_persistente():
    """Borra el respaldo en disco (útil en pruebas)."""
    global _respaldo_usado, _respaldo_fecha
    _respaldo_usado = False
    _respaldo_fecha = None
    try:
        _ruta_respaldo().unlink()
    except OSError:
        pass


def _guardar_respaldo(repos):
    ruta = _ruta_respaldo()
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_suffix(".tmp")
        temporal.write_text(
            json.dumps({"fecha": time.time(), "repos": repos}, ensure_ascii=False),
            encoding="utf-8",
        )
        temporal.replace(ruta)
    except OSError:
        pass


def _leer_respaldo():
    try:
        datos = json.loads(_ruta_respaldo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    repos = datos.get("repos") if isinstance(datos, dict) else None
    if not isinstance(repos, list):
        return None, None
    return repos, datos.get("fecha")


def estado_respaldo():
    """Devuelve (usando_respaldo, fecha) de la última lectura de repositorios."""
    return _respaldo_usado, _respaldo_fecha


def invalidar_repo(nombre):
    """Borra de la caché todas las entradas de un repositorio.

    Cubre las claves ``lenguajes:{nombre}`` y ``contenido:{nombre}:{ruta}``
    (incluida la raíz ``contenido:{nombre}:``) y la lista ``repos``.
    """
    for clave in list(_cache):
        if clave == "repos":
            _cache.pop(clave, None)
        elif clave.startswith("lenguajes:") and clave[len("lenguajes:"):] == nombre:
            _cache.pop(clave, None)
        elif clave.startswith("contenido:") and clave[len("contenido:"):].split(":", 1)[0] == nombre:
            _cache.pop(clave, None)


def _desde_cache(clave):
    entrada = _cache.get(clave)
    if entrada and time.monotonic() - entrada["tiempo"] < CACHE_TTL_SEGUNDOS:
        return entrada["valor"]
    return None


def _a_cache(clave, valor):
    _cache[clave] = {"valor": valor, "tiempo": time.monotonic()}


def _json_seguro(respuesta):
    """Devuelve el cuerpo JSON como dict, o {} si no es JSON."""
    try:
        datos = respuesta.json()
    except ValueError:
        return {}
    return datos if isinstance(datos, dict) else {}


def _mensaje_error(respuesta):
    datos = _json_seguro(respuesta)
    return datos.get("message", "Error desconocido")


def _cabecera(respuesta, nombre):
    cabeceras = getattr(respuesta, "headers", None) or {}
    valor = cabeceras.get(nombre)
    if valor is not None:
        return valor
    for clave, contenido in cabeceras.items():
        if clave.lower() == nombre.lower():
            return contenido
    return None


def _segundos_limite(respuesta):
    """Devuelve los segundos de espera si la respuesta es un límite de API.

    Devuelve None si la respuesta no es un límite de peticiones.
    """
    if respuesta.status_code not in (403, 429):
        return None

    retry_after = _cabecera(respuesta, "Retry-After")
    if retry_after is not None:
        try:
            return max(0.0, float(retry_after))
        except (TypeError, ValueError):
            return float(ESPERA_MAXIMA)

    restantes = _cabecera(respuesta, "X-RateLimit-Remaining")
    reinicio = _cabecera(respuesta, "X-RateLimit-Reset")
    if restantes is not None and str(restantes).strip() == "0":
        if reinicio is not None:
            try:
                return max(0.0, float(reinicio) - time.time())
            except (TypeError, ValueError):
                return float(ESPERA_MAXIMA)
        return 60.0

    if respuesta.status_code == 429:
        return 60.0

    mensaje = _mensaje_error(respuesta).lower()
    if "rate limit" in mensaje:
        return 60.0

    return None


def _mensaje_limite(espera):
    minutos = max(1, int(round(espera / 60)))
    return (
        "Se agotó el límite de peticiones de la API de GitHub. "
        f"Vuelve a intentarlo en {minutos} minuto(s)."
    )


def _espera_backoff(intento):
    return ESPERA_BASE * (2 ** intento)


def _solicitar(metodo, url, **kwargs):
    """Hace una petición a GitHub con reintentos y espera ante límites.

    Reintenta errores de red, respuestas 5xx y límites de la API con espera
    corta. Si el límite sigue agotado lanza LimiteAPIError con un aviso claro.
    """
    kwargs.setdefault("timeout", TIMEOUT)

    for intento in range(MAX_REINTENTOS + 1):
        try:
            respuesta = getattr(requests, metodo)(url, **kwargs)
        except requests.RequestException as error:
            if intento < MAX_REINTENTOS:
                time.sleep(_espera_backoff(intento))
                continue
            raise RuntimeError(f"No se pudo conectar con GitHub: {error}") from error

        espera = _segundos_limite(respuesta)
        if espera is not None:
            if intento < MAX_REINTENTOS and espera <= ESPERA_MAXIMA:
                time.sleep(max(espera, 1.0))
                continue
            raise LimiteAPIError(_mensaje_limite(espera))

        if respuesta.status_code >= 500 and intento < MAX_REINTENTOS:
            time.sleep(_espera_backoff(intento))
            continue

        return respuesta

    raise RuntimeError("No se pudo completar la petición a GitHub")


def url_repo(nombre):
    return f"https://api.github.com/repos/{GITHUB_USER}/{nombre}"


def obtener_repos():
    """Devuelve todos los repositorios del usuario recorriendo la paginación.

    Si no hay conexión con GitHub y existe un respaldo en disco, devuelve el
    respaldo y marca el estado para avisar en la interfaz.
    """
    global _respaldo_usado, _respaldo_fecha
    en_cache = _desde_cache("repos")
    if en_cache is not None:
        return en_cache

    repos = []
    pagina = 1
    try:
        while pagina <= MAX_PAGINAS:
            respuesta = _solicitar(
                "get",
                API_GITHUB,
                headers=CABECERAS,
                params={"per_page": 100, "page": pagina},
            )

            if respuesta.status_code != 200:
                raise RuntimeError(f"Error {respuesta.status_code}: {_mensaje_error(respuesta)}")

            datos = respuesta.json()
            if not datos:
                break

            repos.extend(datos)
            pagina += 1
    except RuntimeError:
        repos_respaldo, fecha = _leer_respaldo()
        if repos_respaldo is not None:
            _respaldo_usado = True
            _respaldo_fecha = fecha
            _a_cache("repos", repos_respaldo)
            return repos_respaldo
        raise

    _respaldo_usado = False
    _respaldo_fecha = time.time()
    _guardar_respaldo(repos)
    _a_cache("repos", repos)
    return repos


def comprobar_token():
    """Consulta /user para validar el token y devuelve la respuesta HTTP."""
    return _solicitar("get", "https://api.github.com/user", headers=CABECERAS)


def obtener_templates_gitignore():
    en_cache = _desde_cache("templates_gitignore")
    if en_cache is not None:
        return en_cache

    templates = []
    try:
        respuesta = _solicitar("get", GITIGNORE_REPO)
    except RuntimeError:
        return templates

    if respuesta.status_code == 200:
        for archivo in respuesta.json():
            if archivo["name"].endswith(".gitignore"):
                templates.append(archivo["name"].replace(".gitignore", ""))
        _a_cache("templates_gitignore", templates)

    return templates


def descargar_template(template):
    if not NOMBRE_TEMPLATE_RE.match(template or ""):
        return ""
    archivo = template if template.endswith(".gitignore") else f"{template}.gitignore"
    url = f"{GITIGNORE_REPO}/{quote(archivo, safe='')}"
    try:
        respuesta = _solicitar("get", url)
    except RuntimeError:
        return ""

    if respuesta.status_code == 200:
        contenido = respuesta.json()["content"]
        return base64.b64decode(contenido).decode()
    return ""


def crear_repo_remoto(nombre, privado):
    datos = {
        "name": nombre,
        "description": f"Proyecto {nombre} subido automáticamente.",
        "private": privado
    }
    return _solicitar("post", API_GITHUB, headers=CABECERAS, json=datos)


def renombrar_repo(nombre_actual, nuevo_nombre):
    return _solicitar(
        "patch",
        url_repo(nombre_actual),
        headers=CABECERAS,
        json={"name": nuevo_nombre},
    )


def cambiar_visibilidad_repo(nombre, privado):
    return _solicitar("patch", url_repo(nombre), headers=CABECERAS, json={"private": privado})


def eliminar_repo(nombre):
    return _solicitar("delete", url_repo(nombre), headers=CABECERAS)


def actualizar_topics(nombre, topics):
    return _solicitar(
        "put",
        f"{url_repo(nombre)}/topics",
        headers=CABECERAS,
        json={"names": topics},
    )


def actualizar_about(nombre, descripcion, web):
    """Actualiza el about del repositorio (descripción y página web).

    Una cadena vacía limpia el campo correspondiente en GitHub.
    """
    return _solicitar(
        "patch",
        url_repo(nombre),
        headers=CABECERAS,
        json={"description": descripcion, "homepage": web},
    )


def obtener_lenguajes(nombre):
    """Devuelve el desglose completo de lenguajes del repo como {lenguaje: bytes}.

    Al contrario que el campo ``language`` de ``/user/repos`` (solo el lenguaje
    principal), este endpoint reporta todos los lenguajes presentes en el repo.
    """
    clave = f"lenguajes:{nombre}"
    en_cache = _desde_cache(clave)
    if en_cache is not None:
        return en_cache

    respuesta = _solicitar("get", f"{url_repo(nombre)}/languages", headers=CABECERAS)
    if respuesta.status_code != 200:
        raise RuntimeError(f"Error {respuesta.status_code}: {_mensaje_error(respuesta)}")

    datos = respuesta.json()
    _a_cache(clave, datos)
    return datos


def estado_pagina(nombre):
    return _solicitar("get", f"{url_repo(nombre)}/pages", headers=CABECERAS)


TAMANIO_MAXIMO_ARCHIVO = 512 * 1024


def obtener_contenido(nombre, ruta=""):
    """Devuelve la respuesta de la API de contenidos de GitHub para una ruta del repo."""
    clave = f"contenido:{nombre}:{ruta}"
    en_cache = _desde_cache(clave)
    if en_cache is not None:
        return en_cache

    if ruta:
        ruta_codificada = "/".join(quote(parte, safe="") for parte in ruta.split("/"))
        url = f"{url_repo(nombre)}/contents/{ruta_codificada}"
    else:
        url = f"{url_repo(nombre)}/contents"

    respuesta = _solicitar("get", url, headers=CABECERAS)
    _a_cache(clave, respuesta)
    return respuesta


def crear_pagina(nombre, rama="main"):
    datos = {
        "source": {
            "branch": rama,
            "path": "/"
        }
    }
    return _solicitar("post", f"{url_repo(nombre)}/pages", headers=CABECERAS, json=datos)


def eliminar_pagina(nombre):
    return _solicitar("delete", f"{url_repo(nombre)}/pages", headers=CABECERAS)
