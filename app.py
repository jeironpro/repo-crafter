import base64
import hmac
import os
import re
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

from flask import Flask, render_template, redirect, flash, request, abort, Response, session, url_for
from flask_wtf import CSRFProtect

from config import GITHUB_USER, CARPETA_REPOS, YEAR, SECRET_KEY, APP_PASSWORD, validar_configuracion
import github_api
import git_ops
import resumen
import tareas
import trabajos

validar_configuracion()

app = Flask(__name__)

app.secret_key = SECRET_KEY

csrf = CSRFProtect(app)

# Cookies de sesión solo accesibles por HTTP y sin envío entre sitios
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

# Rutas accesibles sin iniciar sesión
RUTAS_PUBLICAS = {"login", "static"}

# Rutas que responden JSON: si no hay sesión devuelven 401 en vez de redirigir
RUTAS_API = ("/archivos/", "/archivo/", "/about_repo/", "/estado_repo/", "/estado_token")


@app.before_request
def exigir_sesion():
    if request.endpoint in RUTAS_PUBLICAS or session.get("autenticado"):
        return None

    if request.path.startswith(RUTAS_API):
        return {"error": "No autenticado"}, 401

    if request.method == "GET" and request.path != "/resumen":
        destino = request.full_path if request.query_string else request.path
        return redirect(url_for("login", next=destino))

    return redirect(url_for("login"))


def _destino_seguro(destino):
    if not destino or not destino.startswith("/") or destino.startswith("//"):
        return "/"
    return destino


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("autenticado"):
        return redirect("/")

    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        if hmac.compare_digest(password, APP_PASSWORD):
            session.clear()
            session["autenticado"] = True
            return redirect(_destino_seguro(request.args.get("next")))
        error = "Contraseña incorrecta"

    return render_template("login.html", error=error), (401 if error else 200)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# Validación de parámetros de ruta contra path traversal
VISIBILIDADES = {"publico", "privado"}
NOMBRE_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
TOPIC_RE = re.compile(r"^[a-z0-9-]{1,50}$")
DESCRIPCION_MAX = 350


def validar_nombre(nombre):
    if (
        not nombre
        or nombre in {".", ".."}
        or nombre.startswith("-")
        or not NOMBRE_REPO_RE.match(nombre)
    ):
        abort(404)
    return nombre


def _ruta_relativa_valida(relativa):
    partes = relativa.split("/")
    return bool(relativa) and "\\" not in relativa and all(p not in {"", ".", ".."} for p in partes)


def _mensaje_api(respuesta):
    try:
        datos = respuesta.json()
    except ValueError:
        datos = {}
    if isinstance(datos, dict):
        return datos.get("message", "Error desconocido")
    return "Error desconocido"


@app.errorhandler(github_api.LimiteAPIError)
def manejar_limite_api(error):
    if request.path.startswith(("/archivos/", "/archivo/", "/about_repo/", "/estado_repo/", "/estado_token", "/tareas/")):
        return {"error": str(error)}, 429
    flash(str(error), "error")
    return redirect("/")


def ruta_repo(visibilidad, nombre):
    if visibilidad not in VISIBILIDADES:
        abort(404)
    validar_nombre(nombre)
    carpeta = CARPETA_REPOS / visibilidad / nombre
    if CARPETA_REPOS.resolve() not in carpeta.resolve().parents:
        abort(404)
    return carpeta


def seleccion_repos():
    """Devuelve la lista de pares (visibilidad, nombre) validados del formulario.

    Cada campo 'seleccionados' codifica un repo como 'visibilidad/nombre',
    lo que permite validar la visibilidad y bloquear inyecciones de ruta.
    """
    pares = []
    for codigo in request.form.getlist("seleccionados"):
        visibilidad, separador, nombre = codigo.partition("/")
        if (
            separador
            and visibilidad in VISIBILIDADES
            and nombre not in {".", ".."}
            and not nombre.startswith("-")
            and NOMBRE_REPO_RE.match(nombre or "")
        ):
            pares.append((visibilidad, nombre))
    return pares


@app.route('/', methods=["GET"])
def index():
    contador_repo_privados = 0
    contador_repo_publicos = 0
    contador_paginas_creadas = 0
    topic_count = Counter()
    lenguaje_count = Counter()

    try:
        repos = github_api.obtener_repos()
    except RuntimeError as error:
        return str(error), 503

    templates_gitignore = github_api.obtener_templates_gitignore()
    sin_conexion, fecha_respaldo = github_api.estado_respaldo()
    actualizado_texto = (
        datetime.fromtimestamp(fecha_respaldo).strftime("%d/%m/%Y %H:%M")
        if fecha_respaldo else ""
    )

    repos_vista = []
    for repo in repos:
        if repo["has_pages"]:
            contador_paginas_creadas += 1
        if repo["private"]:
            contador_repo_privados += 1
        else:
            contador_repo_publicos += 1

        topic_count.update(repo.get("topics", []))
        if repo.get("language"):
            lenguaje_count[repo["language"]] += 1

        copia = dict(repo)
        nombre_repo = repo.get("name", "")
        visibilidad_local = "privado" if repo.get("private") else "publico"
        carpeta_local = CARPETA_REPOS / visibilidad_local / nombre_repo
        copia["estado_local"] = (
            git_ops.estado_local_repo(carpeta_local) if nombre_repo and carpeta_local.exists() else None
        )
        repos_vista.append(copia)

    total_repos = contador_repo_publicos + contador_repo_privados

    return render_template(
        "index.html",
        repos=repos_vista,
        repos_publicos=contador_repo_publicos,
        paginas_creadas=contador_paginas_creadas,
        repos_privados=contador_repo_privados,
        templates_gitignore=templates_gitignore,
        total_repos=total_repos,
        topic_count=topic_count,
        lenguajes=lenguaje_count,
        sin_conexion=sin_conexion,
        actualizado_texto=actualizado_texto,
        year=YEAR
    )


@app.route("/resumen", methods=["GET"])
def descargar_resumen():
    formato = request.args.get("formato", "pdf")

    if formato not in {"pdf", "docx"}:
        abort(400)

    try:
        repos = github_api.obtener_repos()
    except RuntimeError as error:
        return str(error), 503

    grupos = resumen.clasificar_repos(repos)
    topics = {repo["name"]: resumen.topics_despliegue(repo) for repo in grupos["desplegados"]}
    topics.update({repo["name"]: resumen.topics_no_autorizado(repo) for repo in grupos["no_autorizado"]})
    topics.update({repo["name"]: resumen.topics_mi_contenido(repo) for repo in grupos["mi_contenido"]})

    def _lenguajes(nombre):
        try:
            return nombre, github_api.obtener_lenguajes(nombre)
        except RuntimeError:
            return nombre, {}

    if repos:
        with ThreadPoolExecutor(max_workers=8) as ejecutor:
            lenguajes_por_repo = dict(ejecutor.map(_lenguajes, [repo["name"] for repo in repos]))
    else:
        lenguajes_por_repo = {}

    lenguajes = resumen.lenguajes_de_repos(lenguajes_por_repo)

    if formato == "docx":
        contenido = resumen.generar_docx(grupos, topics, GITHUB_USER, lenguajes)
        mimetype = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        tokens = (Path(app.root_path) / "static" / "css" / "tokens.css").read_text(encoding="utf-8")
        html = render_template(
            "resumen.html",
            grupos=grupos,
            topics=topics,
            lenguajes=lenguajes,
            tokens=tokens,
            usuario=GITHUB_USER,
            fecha=date.today().strftime("%d/%m/%Y"),
            total=len(repos)
        )
        contenido = resumen.generar_pdf(html)
        mimetype = "application/pdf"

    return Response(
        contenido,
        mimetype=mimetype,
        headers={"Content-Disposition": f"attachment; filename={resumen.nombre_archivo(formato)}"}
    )


@app.route("/archivos/<nombre>", methods=["GET"])
def lista_archivos(nombre):
    validar_nombre(nombre)

    relativa = request.args.get("ruta", "").strip("/")
    if relativa and not _ruta_relativa_valida(relativa):
        abort(404)

    respuesta = github_api.obtener_contenido(nombre, relativa)

    if respuesta.status_code == 200:
        entradas = respuesta.json()
    elif respuesta.status_code == 404 and "empty" in _mensaje_api(respuesta).lower():
        entradas = []
    else:
        abort(404)

    if not isinstance(entradas, list):
        abort(404)

    carpetas = [{"nombre": e["name"]} for e in entradas if e.get("type") == "dir"]
    archivos = [{"nombre": e["name"], "tamano": e.get("size", 0)} for e in entradas if e.get("type") == "file"]

    return {"carpetas": carpetas, "archivos": archivos}


@app.route("/archivo/<nombre>", methods=["GET"])
def ver_archivo(nombre):
    validar_nombre(nombre)

    relativa = request.args.get("ruta", "").strip("/")
    if not _ruta_relativa_valida(relativa):
        abort(404)

    respuesta = github_api.obtener_contenido(nombre, relativa)

    if respuesta.status_code != 200:
        abort(404)

    datos = respuesta.json()

    if not isinstance(datos, dict) or datos.get("type") != "file":
        abort(404)

    if datos.get("size", 0) > github_api.TAMANIO_MAXIMO_ARCHIVO:
        return {"error": "El archivo supera el límite de 512 KB"}, 413

    if datos.get("encoding") == "none":
        return {"error": "El archivo no es texto plano"}, 415

    contenido = base64.b64decode(datos.get("content", ""))

    if b"\0" in contenido[:8192]:
        return {"error": "El archivo no es texto plano"}, 415

    return {
        "nombre": datos.get("name", relativa),
        "contenido": contenido.decode("utf-8", errors="replace")
    }


@app.route("/topics/<nombre>", methods=["POST"])
def guarda_topics(nombre):
    validar_nombre(nombre)

    crudos = request.form.get("topics", "")
    topics = [topic.strip().lower() for topic in crudos.split(",") if topic.strip()]

    if len(topics) > 20:
        flash("Un repositorio puede tener como máximo 20 topics", "error")
        return redirect("/")

    invalidos = [topic for topic in topics if not TOPIC_RE.match(topic)]
    if invalidos:
        flash(f"Topics inválidos: {', '.join(invalidos)}. Solo minúsculas, números y guiones (máx. 50 caracteres)", "error")
        return redirect("/")

    respuesta = github_api.actualizar_topics(nombre, topics)

    if respuesta.status_code in [200, 204]:
        github_api.limpiar_cache()
        flash(f"Topics de '{nombre}' actualizados correctamente", "success")
    else:
        flash(f"No se pudieron actualizar los topics de '{nombre}': {_mensaje_api(respuesta)}", "error")

    return redirect("/")


@app.route("/about_repo/<nombre>", methods=["GET"])
def about_repo(nombre):
    validar_nombre(nombre)

    try:
        repos = github_api.obtener_repos()
    except RuntimeError as error:
        return str(error), 503

    repo = next((repo for repo in repos if repo["name"] == nombre), None)

    if repo is None:
        abort(404)

    return {
        "nombre": repo["name"],
        "descripcion": repo.get("description") or "",
        "web": repo.get("homepage") or "",
    }


@app.route("/about/<nombre>", methods=["POST"])
def guarda_about(nombre):
    validar_nombre(nombre)

    descripcion = request.form.get("descripcion-about", "").strip()
    web = request.form.get("web-about", "").strip()

    if len(descripcion) > DESCRIPCION_MAX:
        flash(f"La descripción supera el máximo de {DESCRIPCION_MAX} caracteres", "error")
        return redirect("/")

    if web and not re.match(r"^https?://", web):
        flash("La página web debe comenzar por http:// o https://", "error")
        return redirect("/")

    respuesta = github_api.actualizar_about(nombre, descripcion, web)

    if respuesta.status_code in [200, 204]:
        github_api.limpiar_cache()
        flash(f"About de '{nombre}' actualizado correctamente", "success")
    else:
        flash(f"No se pudo actualizar el about de '{nombre}': {_mensaje_api(respuesta)}", "error")

    return redirect("/")


@app.route("/cambia_nombre/<nombre_actual>", methods=["POST"])
def cambia_nombre(nombre_actual):
    validar_nombre(nombre_actual)
    nuevo_nombre = request.form.get("nuevo-nombre")
    validar_nombre(nuevo_nombre)

    respuesta = github_api.renombrar_repo(nombre_actual, nuevo_nombre)

    if respuesta.ok:
        github_api.invalidar_repo(nombre_actual)
        github_api.limpiar_cache()
        flash("Repositorio renombrado correctamente", "success")
    else:
        flash(f"Ocurrió un error al renombrar el repositorio: {_mensaje_api(respuesta)}", "error")

    return redirect("/")


@app.route("/crea_repo", methods=["POST"])
def crea_repo():
    nombre = request.form.get("nombre")
    visibilidad = request.form.get("visibilidad") == "si"
    gitignore = (request.form.get("gitignore") or "").strip()

    if (
        not nombre
        or nombre in {".", ".."}
        or nombre.startswith("-")
        or not NOMBRE_REPO_RE.match(nombre)
    ):
        flash("Debes indicar un nombre de repositorio válido", "error")
        return redirect("/")

    if gitignore and gitignore not in github_api.obtener_templates_gitignore():
        flash("El template de .gitignore seleccionado no es válido", "error")
        return redirect("/")

    mensaje = git_ops.crear_repo(nombre, visibilidad, gitignore)
    flash(mensaje, "success" if "correctamente" in mensaje else "error")
    return redirect("/")


@app.route("/clona_repo/<nombre>/<visibilidad>", methods=["POST"])
def clona_repo(nombre, visibilidad):
    if visibilidad not in VISIBILIDADES:
        abort(404)
    validar_nombre(nombre)

    mensaje = git_ops.clonar_repo(nombre, visibilidad)
    flash(mensaje, "success" if "correctamente" in mensaje else "error")
    return redirect("/")


@app.route("/clona_repos", methods=["POST"])
def clona_repos():
    mensaje, categoria = git_ops.clonar_todos()
    flash(mensaje, categoria)
    return redirect("/")


@app.route("/clona_repos_seleccion", methods=["POST"])
def clona_repos_seleccion():
    pares = seleccion_repos()

    if not pares:
        flash("Debes seleccionar al menos un repositorio", "error")
        return redirect("/")

    clonados = 0
    errores = 0

    for visibilidad, nombre in pares:
        mensaje = git_ops.clonar_repo(nombre, visibilidad)
        if "correctamente" in mensaje:
            clonados += 1
        else:
            errores += 1

    if clonados and errores:
        flash(f"{clonados} repositorio(s) clonados y {errores} con errores", "success")
    elif clonados:
        flash(f"{clonados} repositorio(s) clonados correctamente", "success")
    else:
        flash("No se pudo clonar ninguno de los repositorios seleccionados", "error")

    return redirect("/")


@app.route("/estado_repo/<visibilidad>/<nombre>", methods=["GET"])
def estado_repo(visibilidad, nombre):
    carpeta_repo = ruta_repo(visibilidad, nombre)

    if not carpeta_repo.exists():
        return {"error": f"El repositorio {nombre} no existe"}, 404

    return {"archivos": git_ops.estado_archivos(carpeta_repo)}


@app.route("/commit_repo/<visibilidad>/<nombre>", methods=["POST"])
def commit_repo(visibilidad, nombre):
    archivos = request.form.getlist("archivos")
    mensaje = (request.form.get("mensaje-commit") or "").strip()

    if not archivos:
        flash("Debes seleccionar al menos un archivo", "error")
        return redirect("/")

    if not mensaje:
        flash("Debes escribir un mensaje para el commit", "error")
        return redirect("/")

    carpeta_repo = ruta_repo(visibilidad, nombre)

    if not carpeta_repo.exists():
        flash(f"El repositorio local '{nombre}' no existe", "error")
        return redirect("/")

    if git_ops.hacer_commit(carpeta_repo, archivos, mensaje):
        flash(f"Instantánea creada en {carpeta_repo} con {len(archivos)} archivo(s)", "success")
    else:
        flash(f"Error al crear la instantánea en {carpeta_repo}: revisa el mensaje y los archivos seleccionados", "error")

    return redirect("/")


@app.route("/push_repo/<visibilidad>/<nombre>", methods=["POST"])
def push_repo(visibilidad, nombre):
    carpeta_repo = ruta_repo(visibilidad, nombre)

    if not carpeta_repo.exists():
        flash(f"El repositorio local '{nombre}' no existe", "error")
    elif git_ops.hacer_push(carpeta_repo):
        flash(f"Repositorio actualizado en {carpeta_repo}", "success")
    else:
        flash(f"Error al actualizar el repositorio en {carpeta_repo}", "error")

    return redirect("/")


@app.route("/pull_repo/<visibilidad>/<nombre>", methods=["POST"])
def pull_repo(visibilidad, nombre):
    carpeta_repo = ruta_repo(visibilidad, nombre)

    if not carpeta_repo.exists():
        flash(f"El repositorio local '{nombre}' no existe", "error")
    elif git_ops.hacer_pull(carpeta_repo):
        flash(f"Pull realizado correctamente en '{nombre}'", "success")
    else:
        flash(f"Error al hacer pull en '{nombre}'", "error")

    return redirect("/")


@app.route("/fetch_repo/<visibilidad>/<nombre>", methods=["POST"])
def fetch_repo(visibilidad, nombre):
    carpeta_repo = ruta_repo(visibilidad, nombre)

    if not carpeta_repo.exists():
        flash(f"El repositorio local '{nombre}' no existe", "error")
    elif git_ops.hacer_fetch(carpeta_repo):
        flash(f"Fetch realizado correctamente en '{nombre}'", "success")
    else:
        flash(f"Error al hacer fetch en '{nombre}'", "error")

    return redirect("/")


@app.route("/cambiar_visibilidad/<nombre>", methods=["POST"])
def cambiar_visibilidad(nombre):
    validar_nombre(nombre)
    privado = request.form.get("cambia-visibilidad") == "on"

    nueva_visibilidad = "privado" if privado else "publico"
    anterior_visibilidad = "publico" if privado else "privado"

    antigua_ruta_repo = CARPETA_REPOS / anterior_visibilidad / nombre
    nueva_ruta_repo = CARPETA_REPOS / nueva_visibilidad / nombre

    respuesta = github_api.cambiar_visibilidad_repo(nombre, privado)

    if respuesta.status_code == 200:
        github_api.limpiar_cache()
        aviso = ""
        if antigua_ruta_repo.exists():
            try:
                nueva_ruta_repo.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(antigua_ruta_repo, nueva_ruta_repo)
            except OSError:
                aviso = " La copia local no se pudo mover de carpeta."
        flash(
            f"Cambiado el repo '{nombre}' de {anterior_visibilidad} a {nueva_visibilidad}." + aviso,
            "success" if not aviso else "error",
        )
        return redirect("/")

    flash(
        f"No se pudo cambiar el repo '{nombre}' de {anterior_visibilidad} a {nueva_visibilidad}: {_mensaje_api(respuesta)}",
        "error",
    )
    return redirect("/")


@app.route("/crea_elimina_pagina/<nombre>", methods=["POST"])
def crea_elimina_pagina(nombre):
    validar_nombre(nombre)

    estado = github_api.estado_pagina(nombre)

    if estado.status_code == 200:
        respuesta = github_api.eliminar_pagina(nombre)
        if respuesta.status_code == 204:
            github_api.limpiar_cache()
            flash("Página eliminada correctamente", "success")
            return redirect("/")
        flash(f"No se pudo eliminar la página: {_mensaje_api(respuesta)}", "error")
        return redirect("/")

    if estado.status_code == 404:
        rama = "main"
        try:
            repo = next((r for r in github_api.obtener_repos() if r["name"] == nombre), None)
            if repo and repo.get("default_branch"):
                rama = repo["default_branch"]
        except RuntimeError:
            pass

        respuesta = github_api.crear_pagina(nombre, rama)
        if respuesta.status_code in [201, 204]:
            github_api.limpiar_cache()
            flash("Página creada correctamente", "success")
            return redirect("/")
        flash(f"No se ha podido crear la página: {_mensaje_api(respuesta)}", "error")
        return redirect("/")

    flash(f"Error al consultar el estado de la página: {_mensaje_api(estado)}", "error")
    return redirect("/")


def _carpeta_local_existente(nombre):
    for visibilidad in ("publico", "privado"):
        carpeta = CARPETA_REPOS / visibilidad / nombre
        if carpeta.exists():
            return carpeta
    return None


def _respaldar_repo_local(nombre):
    """Crea un respaldo local si existe copia. Devuelve (ok, ruta)."""
    carpeta = _carpeta_local_existente(nombre)
    if carpeta is None:
        return True, None
    ruta = git_ops.crear_respaldo(carpeta, nombre)
    return (ruta is not None), ruta


@app.route('/elimina_repo/<nombre>', methods=["POST"])
def elimina_repo(nombre):
    validar_nombre(nombre)

    confirmacion = (request.form.get("confirmar-nombre") or "").strip()
    if confirmacion != nombre:
        flash(f"Para eliminar '{nombre}' escribe su nombre exacto en la confirmación", "error")
        return redirect("/")

    respaldo_ok, ruta_respaldo = _respaldar_repo_local(nombre)
    if not respaldo_ok:
        flash(f"No se pudo crear el respaldo local de '{nombre}'; el repositorio no se eliminó", "error")
        return redirect("/")

    respuesta = github_api.eliminar_repo(nombre)

    if respuesta.status_code != 204:
        flash(f"Error {respuesta.status_code}: {_mensaje_api(respuesta)}", "error")
        return redirect("/")

    github_api.limpiar_cache()
    flash(f"Repositorio '{nombre}' eliminado correctamente", "success")
    if ruta_respaldo:
        flash(f"Respaldo local creado en {ruta_respaldo}", "success")
    return redirect("/")


@app.route("/elimina_repos", methods=["POST"])
def elimina_repos():
    pares = seleccion_repos()

    if not pares:
        flash("Debes seleccionar al menos un repositorio", "error")
        return redirect("/")

    if (request.form.get("confirmar-eliminar") or "").strip().upper() != "ELIMINAR":
        flash("Escribe ELIMINAR para confirmar la eliminación de los repositorios seleccionados", "error")
        return redirect("/")

    eliminados = 0
    fallidos = 0
    respaldos = 0

    for _, nombre in pares:
        respaldo_ok, ruta_respaldo = _respaldar_repo_local(nombre)
        if not respaldo_ok:
            fallidos += 1
            continue
        if ruta_respaldo:
            respaldos += 1
        if github_api.eliminar_repo(nombre).status_code == 204:
            eliminados += 1
        else:
            fallidos += 1

    if eliminados:
        github_api.limpiar_cache()

    if respaldos:
        flash(f"Se crearon {respaldos} respaldo(s) local(es) antes de eliminar", "success")

    if eliminados and fallidos:
        flash(f"{eliminados} repositorio(s) eliminados y {fallidos} con errores", "error")
    elif eliminados:
        flash(f"{eliminados} repositorio(s) eliminados correctamente", "success")
    else:
        flash("No se pudo eliminar ninguno de los repositorios seleccionados", "error")

    return redirect("/")


@app.route('/crea_tag/<visibilidad>/<nombre>', methods=["POST"])
def crea_tag(visibilidad, nombre):
    mensaje = (request.form.get("mensaje-tag") or "").strip()
    version = (request.form.get("version-tag") or "").strip()

    carpeta_repo = ruta_repo(visibilidad, nombre)

    if not git_ops.VERSION_TAG_RE.match(version):
        flash("Versión inválida: usa solo letras, números, puntos, guiones y + (máx. 50)", "error")
        return redirect("/")

    if not carpeta_repo.exists():
        flash(f"El repositorio local '{nombre}' no existe", "error")
        return redirect("/")

    if git_ops.crear_tag(carpeta_repo, version, mensaje):
        flash("Repositorio tagueado correctamente", "success")
    else:
        flash("Error al crear o enviar el tag", "error")

    return redirect("/")


@app.route("/estado_token", methods=["GET"])
def estado_token():
    try:
        respuesta = github_api.comprobar_token()
    except RuntimeError as error:
        return {"valido": False, "mensaje": str(error)}

    if respuesta.status_code != 200:
        return {
            "valido": False,
            "mensaje": f"Token no válido. GitHub respondió {respuesta.status_code}: {_mensaje_api(respuesta)}",
        }

    try:
        datos = respuesta.json()
    except ValueError:
        datos = {}
    cabeceras = getattr(respuesta, "headers", None) or {}
    alcance = cabeceras.get("X-OAuth-Scopes") or cabeceras.get("x-oauth-scopes")

    if alcance is None:
        recomendacion = "Token válido (fine-grained). Revisa que solo tenga los permisos mínimos necesarios."
        alcance_texto = ""
    else:
        alcance_texto = alcance.strip()
        if "delete_repo" in alcance_texto:
            recomendacion = "Token clásico con permiso delete_repo: cámbialo por uno fine-grained con permisos mínimos."
        else:
            recomendacion = f"Token válido. Permisos: {alcance_texto or 'ninguno'}"

    return {
        "valido": True,
        "usuario": datos.get("login", "") if isinstance(datos, dict) else "",
        "alcance": alcance_texto,
        "recomendacion": recomendacion,
    }


@app.route("/tareas", methods=["GET"])
def listar_tareas():
    return {"tareas": tareas.listar()}


@app.route("/tareas/<tarea_id>", methods=["GET"])
def ver_tarea(tarea_id):
    tarea = tareas.obtener(tarea_id)
    if tarea is None:
        abort(404)
    return tarea


@app.route("/tareas/crea_repo", methods=["POST"])
def tarea_crea_repo():
    nombre = request.form.get("nombre")
    visibilidad = request.form.get("visibilidad") == "si"
    gitignore = (request.form.get("gitignore") or "").strip()

    if (
        not nombre
        or nombre in {".", ".."}
        or nombre.startswith("-")
        or not NOMBRE_REPO_RE.match(nombre)
    ):
        return {"error": "Debes indicar un nombre de repositorio válido"}, 400

    if gitignore and gitignore not in github_api.obtener_templates_gitignore():
        return {"error": "El template de .gitignore seleccionado no es válido"}, 400

    tarea_id = trabajos.lanzar_crea_repo(nombre, visibilidad, gitignore)
    return {"id": tarea_id}, 202


@app.route("/tareas/clona_todos", methods=["POST"])
def tarea_clona_todos():
    tarea_id = trabajos.lanzar_clonar_todos()
    return {"id": tarea_id}, 202


@app.route("/tareas/push_repo/<visibilidad>/<nombre>", methods=["POST"])
def tarea_push_repo(visibilidad, nombre):
    carpeta_repo = ruta_repo(visibilidad, nombre)
    if not carpeta_repo.exists():
        return {"error": f"El repositorio local '{nombre}' no existe"}, 404

    tarea_id = trabajos.lanzar_push(carpeta_repo, nombre)
    return {"id": tarea_id}, 202


@app.route("/tareas/pull_repo/<visibilidad>/<nombre>", methods=["POST"])
def tarea_pull_repo(visibilidad, nombre):
    carpeta_repo = ruta_repo(visibilidad, nombre)
    if not carpeta_repo.exists():
        return {"error": f"El repositorio local '{nombre}' no existe"}, 404

    tarea_id = trabajos.lanzar_pull(carpeta_repo, nombre)
    return {"id": tarea_id}, 202


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1")
