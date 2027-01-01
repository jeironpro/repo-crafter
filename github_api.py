import base64
import re
import time
from urllib.parse import quote

import requests

from config import GITHUB_USER, GITHUB_TOKEN

API_GITHUB = "https://api.github.com/user/repos"
GITIGNORE_REPO = "https://api.github.com/repos/github/gitignore/contents"

CABECERAS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json"
}

# Tiempo máximo de espera de cada petición HTTP (segundos)
TIMEOUT = 15

# Límite de páginas al recorrer /user/repos (100 repos por página)
MAX_PAGINAS = 100

# Nombre permitido para un template de .gitignore
NOMBRE_TEMPLATE_RE = re.compile(r"^[A-Za-z0-9._-]+$")

# TTL de la caché en memoria para lecturas de la API
CACHE_TTL_SEGUNDOS = 300
_cache = {}


def limpiar_cache():
    _cache.clear()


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


def url_repo(nombre):
    return f"https://api.github.com/repos/{GITHUB_USER}/{nombre}"


def obtener_repos():
    """Devuelve todos los repositorios del usuario recorriendo la paginación."""
    en_cache = _desde_cache("repos")
    if en_cache is not None:
        return en_cache

    repos = []
    pagina = 1

    while pagina <= MAX_PAGINAS:
        respuesta = requests.get(
            API_GITHUB,
            headers=CABECERAS,
            params={"per_page": 100, "page": pagina},
            timeout=TIMEOUT,
        )

        if respuesta.status_code != 200:
            raise RuntimeError(f"Error {respuesta.status_code}: {_mensaje_error(respuesta)}")

        datos = respuesta.json()
        if not datos:
            break

        repos.extend(datos)
        pagina += 1

    _a_cache("repos", repos)
    return repos


def obtener_templates_gitignore():
    en_cache = _desde_cache("templates_gitignore")
    if en_cache is not None:
        return en_cache

    templates = []
    try:
        respuesta = requests.get(GITIGNORE_REPO, timeout=TIMEOUT)
    except requests.RequestException:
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
        respuesta = requests.get(url, timeout=TIMEOUT)
    except requests.RequestException:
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
    return requests.post(API_GITHUB, headers=CABECERAS, json=datos, timeout=TIMEOUT)


def renombrar_repo(nombre_actual, nuevo_nombre):
    return requests.patch(
        url_repo(nombre_actual),
        headers=CABECERAS,
        json={"name": nuevo_nombre},
        timeout=TIMEOUT,
    )


def cambiar_visibilidad_repo(nombre, privado):
    return requests.patch(url_repo(nombre), headers=CABECERAS, json={"private": privado}, timeout=TIMEOUT)


def eliminar_repo(nombre):
    return requests.delete(url_repo(nombre), headers=CABECERAS, timeout=TIMEOUT)


def actualizar_topics(nombre, topics):
    return requests.put(
        f"{url_repo(nombre)}/topics",
        headers=CABECERAS,
        json={"names": topics},
        timeout=TIMEOUT,
    )


def actualizar_about(nombre, descripcion, web):
    """Actualiza el about del repositorio (descripción y página web).

    Una cadena vacía limpia el campo correspondiente en GitHub.
    """
    return requests.patch(
        url_repo(nombre),
        headers=CABECERAS,
        json={"description": descripcion, "homepage": web},
        timeout=TIMEOUT,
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

    respuesta = requests.get(f"{url_repo(nombre)}/languages", headers=CABECERAS, timeout=TIMEOUT)
    if respuesta.status_code != 200:
        raise RuntimeError(f"Error {respuesta.status_code}: {_mensaje_error(respuesta)}")

    datos = respuesta.json()
    _a_cache(clave, datos)
    return datos


def estado_pagina(nombre):
    return requests.get(f"{url_repo(nombre)}/pages", headers=CABECERAS, timeout=TIMEOUT)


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

    respuesta = requests.get(url, headers=CABECERAS, timeout=TIMEOUT)
    _a_cache(clave, respuesta)
    return respuesta


def crear_pagina(nombre, rama="main"):
    datos = {
        "source": {
            "branch": rama,
            "path": "/"
        }
    }
    return requests.post(f"{url_repo(nombre)}/pages", headers=CABECERAS, json=datos, timeout=TIMEOUT)


def eliminar_pagina(nombre):
    return requests.delete(f"{url_repo(nombre)}/pages", headers=CABECERAS, timeout=TIMEOUT)
