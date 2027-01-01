import re
import shutil
import subprocess

from config import GITHUB_USER, GITHUB_EMAIL, CARPETA_REPOS, YEAR, README_TEMPLATE, LICENSE_TEMPLATE
from github_api import descargar_template, crear_repo_remoto, obtener_repos

TIMEOUT_GIT = 120

# Formato de versión de tag permitido (sin guion inicial ni opciones)
VERSION_TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,49}$")


def _git(carpeta, *argumentos, check=True, capturar=False):
    return subprocess.run(
        ["git", "-C", str(carpeta), *argumentos],
        check=check,
        capture_output=capturar,
        text=capturar,
        timeout=TIMEOUT_GIT,
    )


def _git_con_usuario(carpeta, *argumentos):
    return _git(
        carpeta,
        "-c", f"user.name={GITHUB_USER}",
        "-c", f"user.email={GITHUB_EMAIL}",
        *argumentos,
        check=False,
        capturar=True,
    )


def _detalle(resultado):
    """Resumen legible de un error de git."""
    salida = (resultado.stderr or resultado.stdout or "").strip() if hasattr(resultado, "stderr") else ""
    return salida.splitlines()[-1][:200] if salida else ""


def crear_repo(nombre, visibilidad, gitignore, progreso=None):
    def avisar(indice, estado, detalle=""):
        if progreso:
            progreso(indice, estado, detalle)

    carpeta_repo = CARPETA_REPOS / ("privado" if visibilidad else "publico") / nombre

    if carpeta_repo.exists():
        avisar(0, "error", "La carpeta ya existe localmente")
        return f"Error: La carpeta '{carpeta_repo}' ya existe localmente."

    avisar(0, "en_curso")
    carpeta_repo.mkdir(parents=True)

    (carpeta_repo / "README.md").write_text(
        README_TEMPLATE.format(project_name=nombre), encoding="utf-8"
    )
    (carpeta_repo / "LICENSE").write_text(
        LICENSE_TEMPLATE.format(year=YEAR, user=GITHUB_USER), encoding="utf-8"
    )

    if gitignore:
        contenido_gitignore = descargar_template(gitignore)

        if contenido_gitignore:
            (carpeta_repo / ".gitignore").write_text(contenido_gitignore, encoding="utf-8")
        else:
            print(f"Aviso: No se pudo descargar el template '{gitignore}'. Se omitirá el .gitignore.")

    archivos = ["LICENSE", "README.md"]
    if gitignore and (carpeta_repo / ".gitignore").exists():
        archivos.append(".gitignore")

    try:
        _git(carpeta_repo, "init", capturar=True)
        _git(carpeta_repo, "branch", "-M", "main", capturar=True)
        _git(carpeta_repo, "add", *archivos, capturar=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        shutil.rmtree(carpeta_repo, ignore_errors=True)
        avisar(0, "error", "No se pudo inicializar el repositorio local")
        return f"Error: No se pudo inicializar el repositorio local '{carpeta_repo}'."
    avisar(0, "ok")

    avisar(1, "en_curso")
    commit = _git_con_usuario(carpeta_repo, "commit", "-m", "Creando estructura inicial")
    if commit.returncode != 0:
        shutil.rmtree(carpeta_repo, ignore_errors=True)
        avisar(1, "error", "No se pudo crear el commit inicial")
        return f"Error: No se pudo crear el commit inicial en '{carpeta_repo}'."
    avisar(1, "ok")

    avisar(2, "en_curso")
    respuesta = crear_repo_remoto(nombre, visibilidad)

    if respuesta.status_code != 201:
        shutil.rmtree(carpeta_repo, ignore_errors=True)
        avisar(2, "error", f"GitHub respondió {respuesta.status_code}")
        return f"Error creando repo en GitHub: {respuesta.status_code} {respuesta.text[:200]}"
    avisar(2, "ok")

    avisar(3, "en_curso")
    try:
        _git(carpeta_repo, "remote", "remove", "origin", check=False, capturar=True)
        _git(carpeta_repo, "remote", "add", "origin", f"git@github.com:{GITHUB_USER}/{nombre}.git", capturar=True)
        push = _git(carpeta_repo, "push", "-u", "origin", "main", check=False, capturar=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        avisar(3, "error", "Falló el push inicial")
        return f"Error: Repositorio '{nombre}' creado en GitHub, pero falló el push inicial."

    if push.returncode != 0:
        avisar(3, "error", _detalle(push) or "Falló el push inicial")
        return f"Error: Repositorio '{nombre}' creado en GitHub, pero falló el push inicial: {_detalle(push)}"

    avisar(3, "ok")
    return f"Repositorio '{nombre}' creado y subido correctamente."


def clonar_repo(nombre, visibilidad, progreso=None):
    def avisar(estado, detalle=""):
        if progreso:
            progreso(0, estado, detalle)

    carpeta_repo = CARPETA_REPOS / visibilidad / nombre
    url_clona = f"git@github.com:{GITHUB_USER}/{nombre}.git"

    avisar("en_curso", nombre)
    try:
        subprocess.run(
            ["git", "clone", url_clona, str(carpeta_repo)],
            check=True,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_GIT,
        )
        avisar("ok", nombre)
        return f"Repositorio '{nombre}' clonado en {carpeta_repo} correctamente."
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        avisar("error", nombre)
        return f"Error al clonar '{nombre}'"


def clonar_todos(progreso=None):
    def avisar(indice, estado, detalle=""):
        if progreso:
            progreso(indice, estado, detalle)

    avisar(0, "en_curso")
    try:
        repos = obtener_repos()
    except RuntimeError as error:
        avisar(0, "error", str(error))
        return str(error), "error"
    avisar(0, "ok", f"{len(repos)} repositorio(s)")

    avisar(1, "en_curso")
    clonados = 0
    errores = 0
    total = len(repos)

    for posicion, repo in enumerate(repos, start=1):
        nombre = repo["name"]
        carpeta_repo = CARPETA_REPOS / ("privado" if repo["private"] else "publico") / nombre
        avisar(1, "en_curso", f"{posicion}/{total} · {nombre}")

        if carpeta_repo.exists():
            continue

        try:
            subprocess.run(
                ["git", "clone", repo["ssh_url"], str(carpeta_repo)],
                check=True,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_GIT,
            )
            clonados += 1
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            errores += 1

    if errores:
        avisar(1, "error", f"{clonados} clonados, {errores} con errores")
        return f"{clonados} repositorio(s) clonados y {errores} con errores en {CARPETA_REPOS}", "error"
    avisar(1, "ok", f"{clonados} clonado(s)")
    return f"Todos los repositorios han sido clonados en {CARPETA_REPOS} correctamente", "success"


def estado_archivos(carpeta_repo):
    """Devuelve la lista de archivos con cambios pendientes según git status."""
    resultado = subprocess.run(
        ["git", "-C", str(carpeta_repo), "status", "--porcelain", "-z"],
        capture_output=True, text=True, timeout=TIMEOUT_GIT,
    )

    archivos = []
    entradas = resultado.stdout.split("\0")
    indice = 0
    while indice < len(entradas):
        entrada = entradas[indice]
        indice += 1
        if len(entrada) < 3:
            continue

        estado = entrada[:2].strip()
        archivo = entrada[3:]

        # En renombrados/copiados git añade una segunda entrada con el origen
        if "R" in estado or "C" in estado:
            indice += 1

        archivos.append({"estado": estado, "archivo": archivo})

    return archivos


def hacer_commit(carpeta_repo, archivos, mensaje):
    if not mensaje or not mensaje.strip():
        return False

    # Solo se admiten archivos con cambios pendientes; nunca opciones de git
    pendientes = {item["archivo"] for item in estado_archivos(carpeta_repo)}
    validos = [
        archivo for archivo in archivos
        if archivo and not archivo.startswith("-") and (archivo in pendientes or f"{archivo}/" in pendientes)
    ]
    if not validos:
        return False

    add = _git(carpeta_repo, "add", "--", *validos, check=False, capturar=True)
    if add.returncode != 0:
        return False

    commit = _git_con_usuario(carpeta_repo, "commit", "-m", mensaje.strip())
    return commit.returncode == 0


def hacer_push(carpeta_repo, progreso=None):
    def avisar(estado, detalle=""):
        if progreso:
            progreso(0, estado, detalle)

    avisar("en_curso")
    push = _git(carpeta_repo, "push", "origin", "main", check=False, capturar=True)
    if push.returncode == 0:
        avisar("ok")
        return True
    avisar("error", _detalle(push) or "git push falló")
    return False


def hacer_pull(carpeta_repo, progreso=None):
    """Trae los cambios remotos de la rama actual del repo local."""
    def avisar(estado, detalle=""):
        if progreso:
            progreso(0, estado, detalle)

    avisar("en_curso")
    pull = _git(carpeta_repo, "pull", check=False, capturar=True)
    if pull.returncode == 0:
        avisar("ok")
        return True
    avisar("error", _detalle(pull) or "git pull falló")
    return False


def hacer_fetch(carpeta_repo):
    """Descarga las referencias remotas sin integrarlas en la rama local."""
    fetch = _git(carpeta_repo, "fetch", check=False, capturar=True)
    return fetch.returncode == 0


def crear_tag(carpeta_repo, version, mensaje):
    if not version or not VERSION_TAG_RE.match(version):
        return False

    mensaje = (mensaje or "").strip() or f"Versión {version}"

    tag = _git_con_usuario(carpeta_repo, "tag", "-a", version, "-m", mensaje)
    if tag.returncode != 0:
        return False

    push_tag = _git(carpeta_repo, "push", "origin", version, check=False, capturar=True)
    return push_tag.returncode == 0
