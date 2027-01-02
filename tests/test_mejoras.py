import json
import subprocess
import time
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

import git_ops
import github_api
import tareas
from config import DIR_DATOS


# ── Estado local y respaldo ──────────────────────────────────

def _crear_repo_git(ruta, remoto):
    ruta.mkdir(parents=True)
    remoto.mkdir(parents=True)
    subprocess.run(["git", "init", "--bare", str(remoto)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(ruta), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(ruta), "config", "user.name", "Prueba"], check=True)
    subprocess.run(["git", "-C", str(ruta), "config", "user.email", "prueba@test.com"], check=True)
    (ruta / "README.md").write_text("hola\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(ruta), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(ruta), "commit", "-m", "inicial"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(ruta), "remote", "add", "origin", str(remoto)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(ruta), "push", "-u", "origin", "main"], check=True, capture_output=True)


def test_estado_local_repo_detecta_rama_cambios_y_adelanto(tmp_path):
    ruta = tmp_path / "publico" / "repo-uno"
    _crear_repo_git(ruta, tmp_path / "remoto.git")

    estado = git_ops.estado_local_repo(ruta)
    assert estado == {"rama": "main", "cambios": 0, "adelante": 0, "detras": 0}

    (ruta / "README.md").write_text("cambio\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(ruta), "commit", "-am", "cambio"], check=True, capture_output=True)
    (ruta / "nuevo.txt").write_text("sin seguimiento\n", encoding="utf-8")

    estado = git_ops.estado_local_repo(ruta)
    assert estado["rama"] == "main"
    assert estado["cambios"] == 1
    assert estado["adelante"] == 1
    assert estado["detras"] == 0

    assert git_ops.estado_local_repo(tmp_path / "no-existe") is None


def test_crear_respaldo_genera_bundle(tmp_path):
    ruta = tmp_path / "publico" / "repo-uno"
    _crear_repo_git(ruta, tmp_path / "remoto.git")

    respaldo = git_ops.crear_respaldo(ruta, "repo-uno")
    assert respaldo is not None
    assert respaldo.exists()
    assert respaldo.parent == tmp_path / ".respaldos"
    assert respaldo.stat().st_size > 0
    assert git_ops.crear_respaldo(tmp_path / "no-existe", "x") is None


# ── Caché persistente y modo sin conexión ────────────────────

def _get_paginas(respuesta_fake):
    def get_falso(url, **kwargs):
        pagina = kwargs.get("params", {}).get("page", 1)
        return respuesta_fake(datos=[{"name": "uno"}] if pagina == 1 else [])
    return get_falso


def test_obtener_repos_guarda_respaldo_y_usa_fallback_offline(respuesta_fake):
    with patch("github_api.requests.get", side_effect=_get_paginas(respuesta_fake)):
        assert github_api.obtener_repos() == [{"name": "uno"}]

    assert github_api.estado_respaldo()[0] is False
    ruta = DIR_DATOS / github_api.ARCHIVO_RESPALDO
    assert ruta.exists()

    github_api.limpiar_cache()
    with patch("github_api.requests.get", side_effect=requests.ConnectionError("sin red")), \
         patch("github_api.time.sleep"):
        assert github_api.obtener_repos() == [{"name": "uno"}]

    sin_conexion, fecha = github_api.estado_respaldo()
    assert sin_conexion is True
    assert fecha is not None


def test_obtener_repos_sin_respaldo_propaga_error():
    with patch("github_api.requests.get", side_effect=requests.ConnectionError("sin red")), \
         patch("github_api.time.sleep"):
        with pytest.raises(RuntimeError):
            github_api.obtener_repos()


def test_index_muestra_aviso_sin_conexion(cliente, repo_falso):
    with patch("app.github_api.obtener_repos", return_value=[repo_falso("repo-uno")]), \
         patch("app.github_api.obtener_templates_gitignore", return_value=[]), \
         patch("app.github_api.estado_respaldo", return_value=(True, 1700000000.0)):
        html = cliente.get("/").get_data(as_text=True)
    assert "Sin conexión con GitHub" in html
    assert "Mostrando datos guardados" in html
    assert "Sin copia local" in html


def test_index_muestra_estado_local(cliente, repo_falso, tmp_path, monkeypatch):
    (tmp_path / "publico" / "repo-uno").mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)
    estado = {"rama": "main", "cambios": 2, "adelante": 1, "detras": 0}
    with patch("app.github_api.obtener_repos", return_value=[repo_falso("repo-uno")]), \
         patch("app.github_api.obtener_templates_gitignore", return_value=[]), \
         patch("app.git_ops.estado_local_repo", return_value=estado) as estado_mock:
        html = cliente.get("/").get_data(as_text=True)
    estado_mock.assert_called_once_with(tmp_path / "publico" / "repo-uno")
    assert "main ↑1 · 2 cambios" in html


# ── Comprobación del token ───────────────────────────────────

class _RespuestaToken:
    def __init__(self, status_code=200, datos=None, scopes="repo"):
        self.status_code = status_code
        self._datos = datos if datos is not None else {"login": "yo"}
        self.headers = {"X-OAuth-Scopes": scopes} if scopes is not None else {}

    def json(self):
        return self._datos


def test_estado_token_valido(cliente):
    with patch("github_api.comprobar_token", return_value=_RespuestaToken()):
        datos = cliente.get("/estado_token").get_json()
    assert datos["valido"] is True
    assert datos["usuario"] == "yo"
    assert "Token válido" in datos["recomendacion"]


def test_estado_token_fine_grained(cliente):
    with patch("github_api.comprobar_token", return_value=_RespuestaToken(scopes=None)):
        datos = cliente.get("/estado_token").get_json()
    assert datos["valido"] is True
    assert "fine-grained" in datos["recomendacion"]


def test_estado_token_rechaza_token_invalido(cliente):
    respuesta = _RespuestaToken(status_code=401, datos={"message": "Bad credentials"})
    with patch("github_api.comprobar_token", return_value=respuesta):
        datos = cliente.get("/estado_token").get_json()
    assert datos["valido"] is False
    assert "401" in datos["mensaje"]


def test_estado_token_avisa_de_delete_repo(cliente):
    with patch("github_api.comprobar_token", return_value=_RespuestaToken(scopes="repo, delete_repo")):
        datos = cliente.get("/estado_token").get_json()
    assert datos["valido"] is True
    assert "delete_repo" in datos["recomendacion"]


# ── Persistencia de tareas ───────────────────────────────────

def _esperar_tarea(tarea_id):
    limite = time.monotonic() + 5
    while time.monotonic() < limite:
        tarea = tareas.obtener(tarea_id)
        if tarea and tarea["estado"] in {"terminada", "error"}:
            return tarea
        time.sleep(0.02)
    raise AssertionError("La tarea no terminó a tiempo")


def test_tareas_se_persisten_y_recargan():
    def trabajo(progreso):
        progreso.paso(0, "ok", "hecho")
        return "Tarea completada"

    tarea_id = tareas.lanzar("prueba", "Tarea de prueba", ["Paso uno"], trabajo)
    tarea = _esperar_tarea(tarea_id)
    assert tarea["estado"] == "terminada"

    ruta = DIR_DATOS / tareas.ARCHIVO_TAREAS
    assert ruta.exists()
    guardadas = json.loads(ruta.read_text(encoding="utf-8"))
    assert tarea_id in guardadas
    assert guardadas[tarea_id]["titulo"] == "Tarea de prueba"

    tareas._tareas.clear()
    tareas.recargar()
    recuperada = tareas.obtener(tarea_id)
    assert recuperada is not None
    assert recuperada["estado"] == "terminada"
    assert recuperada["mensaje"] == "Tarea completada"


def test_tareas_interrumpidas_se_marcan_como_error():
    tareas._tareas["vieja"] = {
        "id": "vieja",
        "tipo": "crea_repo",
        "titulo": "Crear repo",
        "estado": "en_curso",
        "mensaje": "",
        "pasos": [{"texto": "Crear", "estado": "en_curso", "detalle": ""}],
        "creada": time.time() - 10,
        "actualizada": time.time() - 10,
    }
    tareas._guardar_disco()
    tareas._tareas.clear()
    tareas.recargar()

    tarea = tareas.obtener("vieja")
    assert tarea["estado"] == "error"
    assert "reinició" in tarea["mensaje"]
    assert tarea["pasos"][0]["estado"] == "error"
