import time
from unittest.mock import patch

import tareas


def esperar_tarea(tarea_id, timeout=3.0):
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        tarea = tareas.obtener(tarea_id)
        if tarea and tarea["estado"] in {"terminada", "error"}:
            return tarea
        time.sleep(0.02)
    raise AssertionError(f"La tarea {tarea_id} no terminó a tiempo")


def test_lanzar_tarea_registra_pasos_y_mensaje():
    def trabajo(progreso):
        progreso.paso(0, "ok")
        progreso.paso(1, "ok", "detalle final")
        return "Tarea completada"

    tarea_id = tareas.lanzar("prueba", "Tarea de prueba", ["Paso 1", "Paso 2"], trabajo)
    tarea = esperar_tarea(tarea_id)

    assert tarea["estado"] == "terminada"
    assert tarea["mensaje"] == "Tarea completada"
    assert [paso["estado"] for paso in tarea["pasos"]] == ["ok", "ok"]
    assert tarea["pasos"][1]["detalle"] == "detalle final"


def test_tarea_marca_error_si_la_funcion_falla():
    def trabajo(progreso):
        progreso.paso(0, "en_curso")
        raise RuntimeError("boom")

    tarea_id = tareas.lanzar("prueba", "Tarea que falla", ["Paso 1"], trabajo)
    tarea = esperar_tarea(tarea_id)

    assert tarea["estado"] == "error"
    assert "boom" in tarea["mensaje"]


def test_tarea_marca_error_si_funcion_devuelve_exito_falso():
    def trabajo(progreso):
        return "Algo salió mal", False

    tarea_id = tareas.lanzar("prueba", "Tarea con fallo controlado", ["Paso 1"], trabajo)
    tarea = esperar_tarea(tarea_id)

    assert tarea["estado"] == "error"
    assert tarea["mensaje"] == "Algo salió mal"


def test_endpoint_crea_repo_valida_nombre(cliente):
    respuesta = cliente.post("/tareas/crea_repo", data={"nombre": "../malo"})
    assert respuesta.status_code == 400
    assert "error" in respuesta.get_json()


def test_endpoint_crea_repo_rechaza_gitignore_invalido(cliente):
    with patch("github_api.obtener_templates_gitignore", return_value=["Python"]):
        respuesta = cliente.post(
            "/tareas/crea_repo",
            data={"nombre": "repo-uno", "gitignore": "../otro"},
        )
    assert respuesta.status_code == 400


def test_endpoint_crea_repo_lanza_tarea_y_termina(cliente):
    pasos_vistos = []

    def crear_falso(nombre, visibilidad, gitignore, progreso=None):
        pasos_vistos.append((nombre, visibilidad, gitignore))
        progreso(0, "ok")
        progreso(1, "ok")
        progreso(2, "ok")
        progreso(3, "ok")
        return f"Repositorio '{nombre}' creado y subido correctamente."

    with patch("github_api.obtener_templates_gitignore", return_value=[]), \
         patch("git_ops.crear_repo", side_effect=crear_falso):
        respuesta = cliente.post(
            "/tareas/crea_repo",
            data={"nombre": "repo-uno", "visibilidad": "si"},
        )
        tarea = esperar_tarea(respuesta.get_json()["id"])

    assert respuesta.status_code == 202

    assert pasos_vistos == [("repo-uno", True, "")]
    assert tarea["estado"] == "terminada"
    assert all(paso["estado"] == "ok" for paso in tarea["pasos"])


def test_endpoint_clona_todos_lanza_tarea(cliente):
    def clonar_falso(progreso=None):
        progreso(0, "ok", "2 repositorios")
        progreso(1, "ok", "2 clonado(s)")
        return "Todos los repositorios han sido clonados correctamente", "success"

    with patch("git_ops.clonar_todos", side_effect=clonar_falso):
        respuesta = cliente.post("/tareas/clona_todos")
        tarea = esperar_tarea(respuesta.get_json()["id"])

    assert respuesta.status_code == 202
    assert tarea["estado"] == "terminada"
    assert tarea["pasos"][0]["detalle"] == "2 repositorios"


def test_endpoint_push_devuelve_404_si_no_hay_copia_local(cliente, tmp_path, monkeypatch):
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)
    respuesta = cliente.post("/tareas/push_repo/publico/repo-uno")
    assert respuesta.status_code == 404


def test_endpoint_push_lanza_tarea_y_refleja_error(cliente, tmp_path, monkeypatch):
    (tmp_path / "publico" / "repo-uno").mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)

    def push_falso(carpeta, progreso=None):
        progreso(0, "error", "fatal: no upstream")
        return False

    with patch("git_ops.hacer_push", side_effect=push_falso):
        respuesta = cliente.post("/tareas/push_repo/publico/repo-uno")
        tarea = esperar_tarea(respuesta.get_json()["id"])

    assert respuesta.status_code == 202
    assert tarea["estado"] == "error"
    assert "Error al actualizar" in tarea["mensaje"]
    assert tarea["pasos"][0]["detalle"] == "fatal: no upstream"


def test_endpoint_pull_lanza_tarea_y_termina(cliente, tmp_path, monkeypatch):
    (tmp_path / "privado" / "repo-dos").mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)

    def pull_falso(carpeta, progreso=None):
        progreso(0, "ok")
        return True

    with patch("git_ops.hacer_pull", side_effect=pull_falso):
        respuesta = cliente.post("/tareas/pull_repo/privado/repo-dos")
        tarea = esperar_tarea(respuesta.get_json()["id"])

    assert respuesta.status_code == 202
    assert tarea["estado"] == "terminada"
    assert "Pull realizado correctamente" in tarea["mensaje"]


def test_endpoint_ver_tarea_inexistente_devuelve_404(cliente):
    assert cliente.get("/tareas/noexiste").status_code == 404


def test_endpoint_listar_tareas_devuelve_lista(cliente):
    respuesta = cliente.get("/tareas")
    assert respuesta.status_code == 200
    assert isinstance(respuesta.get_json()["tareas"], list)
