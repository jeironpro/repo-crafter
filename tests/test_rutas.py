from unittest.mock import patch

import pytest
from werkzeug.exceptions import NotFound

import github_api
from app import ruta_repo


def test_index_muestra_repos_y_estadisticas(cliente, repo_falso, respuesta_fake):
    repos = [
        repo_falso("publico-uno", topics=["flask"]),
        repo_falso("privado-uno", privado=True),
        repo_falso("con-paginas", paginas=True),
    ]

    def get_falso(url, **kwargs):
        if url.startswith("https://api.github.com/user/repos"):
            pagina = kwargs["params"].get("page", 1)
            return respuesta_fake(datos=repos if pagina == 1 else [])
        if "gitignore" in url:
            return respuesta_fake(datos=[{"name": "Python.gitignore"}, {"name": "README.md"}])
        return respuesta_fake(status_code=404, texto="no encontrado")

    with patch("github_api.requests.get", side_effect=get_falso):
        respuesta = cliente.get("/")

    assert respuesta.status_code == 200
    cuerpo = respuesta.data.decode()
    assert "publico-uno" in cuerpo
    assert "privado-uno" in cuerpo
    assert "Python" in cuerpo
    assert "boton-about-repo" in cuerpo
    assert "boton-pull-repo" in cuerpo
    assert "boton-fetch-repo" in cuerpo
    assert "modal-about-repo" in cuerpo
    assert "modal-pull-repo" in cuerpo
    assert "modal-fetch-repo" in cuerpo
    assert "form-clona-seleccion" in cuerpo
    assert "form-elimina-seleccion" in cuerpo
    assert 'id="barra-seleccion"' in cuerpo


def test_ruta_repo_rechaza_traversal():
    with pytest.raises(NotFound):
        ruta_repo("../../etc", "passwd")

    with pytest.raises(NotFound):
        ruta_repo("publico", "../escape")


def test_estado_repo_valida_parametros(cliente):
    assert cliente.get("/estado_repo/inexistente/repo-uno").status_code == 404
    assert cliente.get("/estado_repo/publico/nombre%20invalido").status_code == 404


def test_cambiar_visibilidad_envia_booleano(cliente, respuesta_fake):
    with patch("github_api.requests.patch", return_value=respuesta_fake(status_code=200)) as patch_mock, \
         patch("app.shutil.move"):
        cliente.post("/cambiar_visibilidad/repo-uno", data={"cambia-visibilidad": "on"})
        _, kwargs = patch_mock.call_args
        assert kwargs["json"] == {"private": True}

        cliente.post("/cambiar_visibilidad/repo-uno", data={})
        _, kwargs = patch_mock.call_args
        assert kwargs["json"] == {"private": False}


def test_cambia_nombre_rechaza_nombre_invalido(cliente):
    respuesta = cliente.post("/cambia_nombre/repo-uno", data={"nuevo-nombre": "../malo"})
    assert respuesta.status_code == 404


def test_elimina_repo_exito_y_error(cliente, respuesta_fake, flashes):
    with patch("github_api.requests.delete", return_value=respuesta_fake(status_code=204)):
        respuesta = cliente.post("/elimina_repo/repo-uno", data={"confirmar-nombre": "repo-uno"})
    assert respuesta.status_code == 302
    assert flashes()[-1] == ("success", "Repositorio 'repo-uno' eliminado correctamente")

    error = respuesta_fake(datos={"message": "prohibido"}, status_code=403)
    with patch("github_api.requests.delete", return_value=error):
        cliente.post("/elimina_repo/repo-uno", data={"confirmar-nombre": "repo-uno"})
    assert flashes()[-1][0] == "error"
    assert "prohibido" in flashes()[-1][1]


def test_elimina_repo_exige_nombre_exacto(cliente, respuesta_fake, flashes):
    with patch("github_api.requests.delete", return_value=respuesta_fake(status_code=204)) as delete_mock:
        cliente.post("/elimina_repo/repo-uno", data={"confirmar-nombre": "otro"})
        cliente.post("/elimina_repo/repo-uno", data={})
    delete_mock.assert_not_called()
    assert flashes()[-1][0] == "error"
    assert "repo-uno" in flashes()[-1][1]


def test_elimina_repo_con_respaldo_local(cliente, tmp_path, monkeypatch, respuesta_fake, flashes):
    carpeta = tmp_path / "publico" / "repo-uno"
    carpeta.mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)
    respaldo = tmp_path / ".respaldos" / "repo-uno.bundle"
    respaldo.parent.mkdir()
    respaldo.write_text("bundle")

    with patch("git_ops.crear_respaldo", return_value=respaldo) as respaldo_mock, \
         patch("github_api.requests.delete", return_value=respuesta_fake(status_code=204)):
        cliente.post("/elimina_repo/repo-uno", data={"confirmar-nombre": "repo-uno"})

    respaldo_mock.assert_called_once_with(carpeta, "repo-uno")
    assert flashes()[-1] == ("success", f"Respaldo local creado en {respaldo}")


def test_elimina_repo_no_borra_si_falla_respaldo(cliente, tmp_path, monkeypatch, respuesta_fake, flashes):
    (tmp_path / "publico" / "repo-uno").mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)

    with patch("git_ops.crear_respaldo", return_value=None), \
         patch("github_api.requests.delete", return_value=respuesta_fake(status_code=204)) as delete_mock:
        cliente.post("/elimina_repo/repo-uno", data={"confirmar-nombre": "repo-uno"})

    delete_mock.assert_not_called()
    assert flashes()[-1][0] == "error"
    assert "respaldo" in flashes()[-1][1].lower()


def test_commit_repo_exige_archivos(cliente, flashes):
    respuesta = cliente.post("/commit_repo/publico/repo-uno", data={})
    assert respuesta.status_code == 302
    assert flashes()[-1] == ("error", "Debes seleccionar al menos un archivo")


def test_push_repo_reporta_error(cliente, tmp_path, monkeypatch, flashes):
    (tmp_path / "publico" / "repo-uno").mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)

    with patch("git_ops.subprocess.run") as run_mock:
        run_mock.return_value.returncode = 1
        respuesta = cliente.post("/push_repo/publico/repo-uno")

    assert respuesta.status_code == 302
    categoria, mensaje = flashes()[-1]
    assert categoria == "error"
    assert "Error al actualizar" in mensaje


def test_crea_tag_comprueba_resultados(cliente, tmp_path, monkeypatch, flashes):
    (tmp_path / "publico" / "repo-uno").mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)

    with patch("git_ops.subprocess.run") as run_mock:
        run_mock.return_value.returncode = 0
        datos = {"version-tag": "v1.0", "mensaje-tag": "release"}
        respuesta = cliente.post("/crea_tag/publico/repo-uno", data=datos)
        assert respuesta.status_code == 302
        assert flashes()[-1][0] == "success"

        run_mock.return_value.returncode = 1
        cliente.post("/crea_tag/publico/repo-uno", data=datos)
        assert flashes()[-1] == ("error", "Error al crear o enviar el tag")


def test_obtener_repos_y_templates_usan_cache(respuesta_fake):
    llamadas = []

    def get_falso(url, **kwargs):
        llamadas.append(url)
        if url.startswith("https://api.github.com/user/repos"):
            pagina = kwargs["params"].get("page", 1)
            return respuesta_fake(datos=[{"name": "uno"}] if pagina == 1 else [])
        return respuesta_fake(datos=[{"name": "Python.gitignore"}])

    with patch("github_api.requests.get", side_effect=get_falso):
        assert len(github_api.obtener_repos()) == 1
        assert github_api.obtener_templates_gitignore() == ["Python"]
        assert len(llamadas) == 3

        github_api.obtener_repos()
        github_api.obtener_templates_gitignore()
        assert len(llamadas) == 3


def test_index_devuelve_503_si_falla_la_api(cliente):
    with patch("github_api.obtener_repos", side_effect=RuntimeError("Error 500: fallo")):
        respuesta = cliente.get("/")
    assert respuesta.status_code == 503


def test_validar_nombre_rechaza_puntos_y_guion(cliente):
    assert cliente.get("/archivos/..").status_code == 404
    assert cliente.get("/archivos/-repo").status_code == 404


def test_crea_repo_rechaza_gitignore_no_valido(cliente, flashes):
    with patch("github_api.obtener_templates_gitignore", return_value=["Python"]), \
         patch("git_ops.crear_repo") as crear:
        cliente.post("/crea_repo", data={"nombre": "repo-uno", "gitignore": "../otro"})
    crear.assert_not_called()
    assert flashes()[-1] == ("error", "El template de .gitignore seleccionado no es válido")


def test_crea_tag_rechaza_version_invalida(cliente, tmp_path, monkeypatch, flashes):
    (tmp_path / "publico" / "repo-uno").mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)

    with patch("git_ops.subprocess.run") as run_mock:
        cliente.post("/crea_tag/publico/repo-uno", data={"version-tag": "--upload-pack=mal", "mensaje-tag": "x"})

    run_mock.assert_not_called()
    assert flashes()[-1][0] == "error"
    assert "Versión inválida" in flashes()[-1][1]


def test_commit_repo_exige_mensaje(cliente, flashes):
    cliente.post("/commit_repo/publico/repo-uno", data={"archivos": ["README.md"]})
    assert flashes()[-1] == ("error", "Debes escribir un mensaje para el commit")


def test_commit_repo_rechaza_archivos_como_opcion(cliente, tmp_path, monkeypatch, flashes):
    (tmp_path / "publico" / "repo-uno").mkdir(parents=True)
    monkeypatch.setattr("app.CARPETA_REPOS", tmp_path)

    with patch("git_ops.estado_archivos", return_value=[{"estado": "M", "archivo": "README.md"}]):
        cliente.post("/commit_repo/publico/repo-uno", data={"archivos": ["--all"], "mensaje-commit": "cambio"})

    assert flashes()[-1][0] == "error"


def test_elimina_repo_tolera_respuesta_no_json(cliente, flashes):
    class RespuestaSinJson:
        status_code = 502
        text = "<html>Bad Gateway</html>"

        def json(self):
            raise ValueError("no es json")

    with patch("github_api.eliminar_repo", return_value=RespuestaSinJson()):
        cliente.post("/elimina_repo/repo-uno", data={"confirmar-nombre": "repo-uno"})

    assert flashes()[-1][0] == "error"
    assert "Error 502" in flashes()[-1][1]


def test_invalidar_repo_borra_todas_sus_claves(respuesta_fake):
    def get_falso(url, **kwargs):
        if url.startswith("https://api.github.com/user/repos"):
            pagina = kwargs["params"].get("page", 1)
            return respuesta_fake(datos=[{"name": "repo-uno"}] if pagina == 1 else [])
        if "/languages" in url:
            return respuesta_fake(datos={"Python": 10})
        return respuesta_fake(datos={"type": "file", "content": ""})

    with patch("github_api.requests.get", side_effect=get_falso):
        github_api.obtener_repos()
        github_api.obtener_lenguajes("repo-uno")
        github_api.obtener_lenguajes("repo-dos")
        github_api.obtener_contenido("repo-uno", "")
        github_api.obtener_contenido("repo-uno", "src/main.py")
        github_api.obtener_contenido("repo-uno-extra", "README.md")

    github_api.invalidar_repo("repo-uno")

    assert "repos" not in github_api._cache
    assert "lenguajes:repo-uno" not in github_api._cache
    assert "contenido:repo-uno:" not in github_api._cache
    assert "contenido:repo-uno:src/main.py" not in github_api._cache
    # Las claves de otros repos (incluido uno con prefijo parecido) se conservan
    assert "lenguajes:repo-dos" in github_api._cache
    assert "contenido:repo-uno-extra:README.md" in github_api._cache


def test_cambia_nombre_invalida_cache_del_repo_antiguo(cliente, respuesta_fake, flashes):
    def get_falso(url, **kwargs):
        if "/languages" in url:
            return respuesta_fake(datos={"Python": 10})
        return respuesta_fake(datos={"type": "file", "content": ""})

    with patch("github_api.requests.get", side_effect=get_falso):
        github_api.obtener_lenguajes("repo-uno")
        github_api.obtener_contenido("repo-uno", "README.md")
        github_api.obtener_lenguajes("repo-dos")

    with patch("github_api.requests.patch", return_value=respuesta_fake(status_code=200)), \
         patch("github_api.limpiar_cache"):
        cliente.post("/cambia_nombre/repo-uno", data={"nuevo-nombre": "repo-nuevo"})

    assert flashes()[-1] == ("success", "Repositorio renombrado correctamente")
    assert "lenguajes:repo-uno" not in github_api._cache
    assert "contenido:repo-uno:README.md" not in github_api._cache
    assert "lenguajes:repo-dos" in github_api._cache


def test_limpiar_cache_fuerza_nuevas_peticiones(respuesta_fake):
    llamadas = []

    def get_falso(url, **kwargs):
        llamadas.append(url)
        return respuesta_fake(datos=[{"name": "Python.gitignore"}])

    with patch("github_api.requests.get", side_effect=get_falso):
        github_api.obtener_templates_gitignore()
        github_api.limpiar_cache()
        github_api.obtener_templates_gitignore()

    assert len(llamadas) == 2
