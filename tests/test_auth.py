from unittest.mock import patch

from tests.conftest import RespuestaFake


def test_index_sin_sesion_redirige_a_login(cliente_anonimo):
    respuesta = cliente_anonimo.get("/")
    assert respuesta.status_code == 302
    assert "/login" in respuesta.headers["Location"]


def test_elimina_repo_sin_sesion_no_llama_a_github(cliente_anonimo):
    with patch("github_api.eliminar_repo") as eliminar:
        respuesta = cliente_anonimo.post("/elimina_repo/repo-uno", data={})

    eliminar.assert_not_called()
    assert respuesta.status_code == 302
    assert "/login" in respuesta.headers["Location"]


def test_endpoints_json_sin_sesion_devuelven_401(cliente_anonimo):
    assert cliente_anonimo.get("/estado_repo/publico/repo-uno").status_code == 401
    assert cliente_anonimo.get("/archivos/repo-uno").status_code == 401
    assert cliente_anonimo.get("/about_repo/repo-uno").status_code == 401


def test_login_con_contrasena_correcta_abre_sesion(cliente_anonimo):
    respuesta = cliente_anonimo.post("/login", data={"password": "clave-test"})
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"] == "/"

    with cliente_anonimo.session_transaction() as sesion:
        assert sesion.get("autenticado") is True


def test_login_con_contrasena_incorrecta_no_abre_sesion(cliente_anonimo):
    respuesta = cliente_anonimo.post("/login", data={"password": "mala"})
    assert respuesta.status_code == 401
    assert b"Contrase\xc3\xb1a incorrecta" in respuesta.data

    with cliente_anonimo.session_transaction() as sesion:
        assert sesion.get("autenticado") is None


def test_login_rechaza_destino_externo(cliente_anonimo):
    respuesta = cliente_anonimo.post("/login?next=//evil.example", data={"password": "clave-test"})
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"] == "/"


def test_login_mantiene_destino_local(cliente_anonimo):
    respuesta = cliente_anonimo.post("/login?next=/about_repo/repo-uno", data={"password": "clave-test"})
    assert respuesta.headers["Location"] == "/about_repo/repo-uno"


def test_logout_cierra_sesion(cliente):
    respuesta = cliente.post("/logout")
    assert respuesta.status_code == 302
    assert "/login" in respuesta.headers["Location"]

    siguiente = cliente.get("/")
    assert siguiente.status_code == 302
    assert "/login" in siguiente.headers["Location"]


def test_cliente_autenticado_accede_al_index(cliente, repo_falso, respuesta_fake):
    with patch("github_api.obtener_repos", return_value=[repo_falso("repo-uno")]), \
         patch("github_api.obtener_templates_gitignore", return_value=[]):
        respuesta = cliente.get("/")

    assert respuesta.status_code == 200


def test_login_con_sesion_ya_abierta_redirige_al_index(cliente):
    respuesta = cliente.get("/login")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"] == "/"
