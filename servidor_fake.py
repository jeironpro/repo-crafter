"""Servidor local con datos falsos de GitHub para revisar la interfaz sin red.

Uso:
    venv/bin/python servidor_fake.py                 # 32 repos de ejemplo
    venv/bin/python servidor_fake.py --vacio         # sin repositorios
    venv/bin/python servidor_fake.py --puerto 5057

Todas las peticiones a la API de GitHub se responden con datos fijos y
deterministas. Cualquier intento de salir a la red hace fallar la petición.
Contraseña de acceso: valor de --contrasena (por defecto "demo").
"""

import argparse
import base64
import os
import tempfile
from datetime import date, timedelta

# Credenciales ficticias para arrancar sin .env ni configuración real
os.environ.setdefault("GITHUB_USER", "usuario-demo")
os.environ.setdefault("GITHUB_EMAIL", "demo@example.invalid")
os.environ.setdefault("GITHUB_TOKEN", "token-demo")
os.environ.setdefault("APP_PASSWORD", "demo")
os.environ.setdefault("SECRET_KEY", "clave-sesion-demo")
os.environ.setdefault("REPO_CRAFTER_DATOS", tempfile.mkdtemp(prefix="rc-fake-datos-"))
os.environ.setdefault("REPO_CRAFTER_REPOS", tempfile.mkdtemp(prefix="rc-fake-repos-"))

import requests.adapters

import github_api


class RespuestaFalsa:
    def __init__(self, datos=None, status_code=200, texto="", cabeceras=None):
        self._datos = datos if datos is not None else {}
        self.status_code = status_code
        self.text = texto
        self.headers = cabeceras or {}

    def json(self):
        return self._datos

    @property
    def ok(self):
        return 200 <= self.status_code < 300


def _cabecera_archivo(nombre, contenido="", tipo="file", tamano=None):
    return {
        "name": nombre,
        "type": tipo,
        "size": tamano if tamano is not None else len(contenido.encode()),
        "encoding": "base64",
        "content": base64.b64encode(contenido.encode()).decode(),
    }


def construir_repos(usuario):
    """Devuelve 32 repositorios de ejemplo con estados variados."""
    fijos = [
        ("gestor-de-tareas", False, True, ["flask", "python", "htmx", "sqlite", "docker"]),
        ("api-facturacion", True, False, ["fastapi", "python", "postgresql", "stripe"]),
        ("portfolio-web", False, True, ["astro", "typescript", "tailwind", "github-pages"]),
        (
            "monitorizacion-de-servicios-internos-y-alertas",
            True,
            False,
            ["prometheus", "grafana", "docker", "python", "observabilidad", "alertas", "linux", "systemd"],
        ),
        ("cli-atajos", False, False, ["bash", "cli", "productividad"]),
        ("panel-de-control", False, True, ["react", "vite", "typescript", "charts"]),
        ("bot-avisos", True, False, ["python", "telegram-bot"]),
        ("web-comunidad", False, False, ["django", "python", "tailwindcss"]),
        ("infra-homelab", True, False, ["ansible", "docker-compose", "nginx", "linux", "cloudflare"]),
        ("datos-abiertos", False, True, ["pandas", "jupyter", "datos-abiertos"]),
        ("extension-notas", True, False, ["javascript", "chrome-extension"]),
        ("juegos-retro", False, False, ["canvas", "javascript", "html5", "arcade"]),
    ]

    temas_extra = [
        ("flask", "python", "docker"),
        ("typescript", "react", "vite"),
        ("python", "automatizacion"),
        ("css", "html", "tailwind"),
        ("go", "cli"),
    ]

    lenguajes = ["Python", "TypeScript", "JavaScript", "Go", "HTML"]

    repos = []
    for indice in range(32):
        if indice < len(fijos):
            nombre, privado, paginas, topics = fijos[indice]
        else:
            numero = indice - len(fijos) + 1
            nombre = f"proyecto-ejemplo-{numero:02d}"
            privado = numero % 3 == 0
            paginas = not privado and numero % 2 == 0
            topics = list(temas_extra[numero % len(temas_extra)])
        repos.append(
            {
                "name": nombre,
                "full_name": f"{usuario}/{nombre}",
                "private": privado,
                "has_pages": paginas,
                "topics": topics,
                "description": f"Descripción de ejemplo para {nombre}",
                "homepage": "" if privado else f"https://{usuario}.github.io/{nombre}",
                "default_branch": "main",
                "language": lenguajes[indice % len(lenguajes)],
                "pushed_at": (date(2027, 1, 1) - timedelta(days=indice)).isoformat() + "T10:00:00Z",
                "svn_url": f"https://github.com/{usuario}/{nombre}",
                "ssh_url": f"git@github.com:{usuario}/{nombre}.git",
                "owner": {"login": usuario},
            }
        )
    return repos


def instalar_falso_github(usuario, vacio=False):
    """Sustituye las salidas HTTP de github_api por respuestas locales."""
    repos = [] if vacio else construir_repos(usuario)

    def buscar(nombre):
        for repo in repos:
            if repo["name"] == nombre:
                return repo
        return None

    def crear_dict(nombre, privado=False):
        return {
            "name": nombre,
            "full_name": f"{usuario}/{nombre}",
            "private": privado,
            "has_pages": False,
            "topics": [],
            "description": "",
            "homepage": "",
            "default_branch": "main",
            "language": "Python",
            "pushed_at": date(2027, 1, 1).isoformat() + "T10:00:00Z",
            "svn_url": f"https://github.com/{usuario}/{nombre}",
            "ssh_url": f"git@github.com:{usuario}/{nombre}.git",
            "owner": {"login": usuario},
        }

    plantillas_gitignore = [
        {"name": "Python.gitignore"},
        {"name": "Node.gitignore"},
        {"name": "Go.gitignore"},
        {"name": "Java.gitignore"},
    ]

    def bloqueo_externo(*args, **kwargs):
        raise AssertionError("Petición externa bloqueada por servidor_fake.py")

    requests.adapters.HTTPAdapter.send = bloqueo_externo

    def responder(metodo, url, **kwargs):
        params = kwargs.get("params") or {}
        print(f"[github-falso] {metodo.upper()} {url}", flush=True)

        if url == github_api.API_GITHUB and metodo == "get":
            pagina = int(params.get("page", 1) or 1)
            por_pagina = int(params.get("per_page", 100) or 100)
            inicio = (pagina - 1) * por_pagina
            return RespuestaFalsa(repos[inicio:inicio + por_pagina])

        if url == "https://api.github.com/user" and metodo == "get":
            return RespuestaFalsa({"login": usuario}, cabeceras={"X-OAuth-Scopes": "repo"})

        if url == github_api.GITIGNORE_REPO and metodo == "get":
            return RespuestaFalsa(plantillas_gitignore)

        if url.startswith(github_api.GITIGNORE_REPO + "/") and metodo == "get":
            nombre = url.rsplit("/", 1)[-1]
            contenido = f"# {nombre}\n__pycache__/\n.env\n"
            return RespuestaFalsa(_cabecera_archivo(nombre, contenido))

        prefijo = f"https://api.github.com/repos/{usuario}/"
        if url.startswith(prefijo):
            resto = url[len(prefijo):]
            nombre, _, sufijo = resto.partition("/")
            repo = buscar(nombre)
            if repo is None:
                return RespuestaFalsa({"message": "Not Found"}, status_code=404)

            if sufijo == "languages" and metodo == "get":
                return RespuestaFalsa({"Python": 12800, "HTML": 3200, "JavaScript": 900})

            if sufijo == "pages" and metodo == "get":
                if repo.get("has_pages"):
                    return RespuestaFalsa({"status": "built"})
                return RespuestaFalsa({"message": "Not Found"}, status_code=404)

            if sufijo == "contents" and metodo == "get":
                return RespuestaFalsa(
                    [
                        {"name": "README.md", "type": "file", "size": 120},
                        {"name": "src", "type": "dir", "size": 0},
                    ]
                )

            if sufijo.startswith("contents/") and metodo == "get":
                ruta = sufijo[len("contents/"):]
                if ruta == "README.md":
                    contenido = f"# {nombre}\n\nRepositorio de ejemplo.\n"
                    return RespuestaFalsa(_cabecera_archivo("README.md", contenido))
                return RespuestaFalsa({"message": "Not Found"}, status_code=404)

            if sufijo == "topics" and metodo == "put":
                nuevos = (kwargs.get("json") or {}).get("names", [])
                repo["topics"] = list(nuevos)
                return RespuestaFalsa({"names": repo["topics"]})

            if sufijo == "" and metodo == "patch":
                datos = kwargs.get("json") or {}
                nuevo_nombre = datos.get("name")
                if nuevo_nombre and nuevo_nombre != repo["name"]:
                    repo["name"] = nuevo_nombre
                    repo["full_name"] = f"{usuario}/{nuevo_nombre}"
                    repo["svn_url"] = f"https://github.com/{usuario}/{nuevo_nombre}"
                    repo["ssh_url"] = f"git@github.com:{usuario}/{nuevo_nombre}.git"
                if "description" in datos:
                    repo["description"] = datos["description"] or ""
                if "homepage" in datos:
                    repo["homepage"] = datos["homepage"] or ""
                if "private" in datos:
                    repo["private"] = bool(datos["private"])
                return RespuestaFalsa(repo)

            if sufijo == "" and metodo == "delete":
                repos.remove(repo)
                return RespuestaFalsa(None, status_code=204)

            if sufijo == "pages" and metodo == "post":
                repo["has_pages"] = True
                return RespuestaFalsa({}, status_code=201)

            if sufijo == "pages" and metodo == "delete":
                repo["has_pages"] = False
                return RespuestaFalsa(None, status_code=204)

            if sufijo == "fork" and metodo == "post":
                return RespuestaFalsa({}, status_code=201)

            return RespuestaFalsa({"message": "No encontrado en datos falsos"}, status_code=404)

        if url == github_api.API_GITHUB and metodo == "post":
            datos = kwargs.get("json") or {}
            nombre = datos.get("name", "nuevo")
            nuevo = crear_dict(nombre, privado=bool(datos.get("private")))
            nuevo["description"] = datos.get("description") or ""
            repos.append(nuevo)
            return RespuestaFalsa(nuevo, status_code=201)

        raise AssertionError(f"URL no soportada en datos falsos: {metodo.upper()} {url}")

    def crear_metodo(metodo):
        def metodo_falso(url, **kwargs):
            return responder(metodo, url, **kwargs)
        return metodo_falso

    for metodo in ("get", "post", "put", "patch", "delete"):
        setattr(github_api.requests, metodo, crear_metodo(metodo))

    github_api.limpiar_cache()


def main():
    parser = argparse.ArgumentParser(description="Servidor local de Repo Crafter con datos falsos de GitHub")
    parser.add_argument("--puerto", type=int, default=5057, help="Puerto local (por defecto 5057)")
    parser.add_argument("--vacio", action="store_true", help="Servir sin repositorios para probar el estado vacío")
    parser.add_argument("--contrasena", default=None, help="Contraseña de acceso local (por defecto 'demo')")
    args = parser.parse_args()

    if args.contrasena:
        os.environ["APP_PASSWORD"] = args.contrasena

    import config
    import app as modulo_app
    from flask import request

    config.APP_PASSWORD = os.environ["APP_PASSWORD"]
    modulo_app.APP_PASSWORD = config.APP_PASSWORD

    instalar_falso_github(os.environ["GITHUB_USER"], vacio=args.vacio)

    @modulo_app.app.after_request
    def _registrar_peticion_local(respuesta):
        print(f"[http-local] {request.method} {request.path} -> {respuesta.status_code}", flush=True)
        return respuesta

    repos = modulo_app.github_api.obtener_repos()
    print(f"Datos falsos: {len(repos)} repositorios (usuario {os.environ['GITHUB_USER']})")
    print(f"Contraseña local: {config.APP_PASSWORD}")
    print(f"Abre http://127.0.0.1:{args.puerto}/ tras iniciar sesión en /login")

    modulo_app.app.run(host="127.0.0.1", port=args.puerto, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
