import time
from unittest.mock import patch

import pytest
import requests

import github_api
from github_api import LimiteAPIError


class RespuestaConCabeceras:
    def __init__(self, status_code=200, datos=None, headers=None):
        self.status_code = status_code
        self.datos = datos if datos is not None else {}
        self.headers = headers or {}

    def json(self):
        return self.datos


def test_reintenta_tras_limite_con_retry_after(respuesta_fake):
    respuestas = [
        RespuestaConCabeceras(429, {"message": "API rate limit exceeded"}, {"Retry-After": "3"}),
        respuesta_fake(datos={"type": "file", "size": 1, "content": ""}),
    ]
    with patch("github_api.requests.get", side_effect=respuestas) as get_mock, \
         patch("github_api.time.sleep") as sleep_mock:
        respuesta = github_api.obtener_contenido("repo-uno", "")

    assert respuesta.status_code == 200
    assert get_mock.call_count == 2
    sleep_mock.assert_called_once_with(3.0)


def test_limite_agotado_avisa_con_minutos_y_no_reintenta_mas(respuesta_fake):
    reinicio = time.time() + 45
    limite = RespuestaConCabeceras(
        403,
        {"message": "API rate limit exceeded"},
        {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(int(reinicio))},
    )

    with patch("github_api.requests.get", return_value=limite) as get_mock, \
         patch("github_api.time.sleep") as sleep_mock:
        with pytest.raises(LimiteAPIError) as error:
            github_api.obtener_contenido("repo-uno", "")

    assert get_mock.call_count == github_api.MAX_REINTENTOS + 1
    assert sleep_mock.call_count == github_api.MAX_REINTENTOS
    mensaje = str(error.value)
    assert "límite" in mensaje.lower()
    assert "minuto" in mensaje


def test_limite_con_reset_lejano_avisa_sin_esperar():
    reinicio = time.time() + 3600
    limite = RespuestaConCabeceras(
        403,
        {"message": "API rate limit exceeded"},
        {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(int(reinicio))},
    )

    with patch("github_api.requests.get", return_value=limite) as get_mock, \
         patch("github_api.time.sleep") as sleep_mock:
        with pytest.raises(LimiteAPIError) as error:
            github_api.obtener_contenido("repo-uno", "")

    assert get_mock.call_count == 1
    sleep_mock.assert_not_called()
    assert "minuto" in str(error.value)


def test_error_500_reintenta_con_espera_creciente(respuesta_fake):
    respuestas = [
        RespuestaConCabeceras(502, {}),
        RespuestaConCabeceras(503, {}),
        respuesta_fake(datos={"type": "file", "size": 1, "content": ""}),
    ]
    with patch("github_api.requests.get", side_effect=respuestas) as get_mock, \
         patch("github_api.time.sleep") as sleep_mock:
        respuesta = github_api.obtener_contenido("repo-uno", "README.md")

    assert respuesta.status_code == 200
    assert get_mock.call_count == 3
    assert [llamada.args[0] for llamada in sleep_mock.call_args_list] == [1, 2]


def test_error_de_conexion_reintenta_y_falla_con_mensaje():
    with patch("github_api.requests.get", side_effect=requests.ConnectionError("sin red")) as get_mock, \
         patch("github_api.time.sleep") as sleep_mock:
        with pytest.raises(RuntimeError, match="No se pudo conectar con GitHub"):
            github_api.obtener_contenido("repo-uno", "")

    assert get_mock.call_count == github_api.MAX_REINTENTOS + 1
    assert [llamada.args[0] for llamada in sleep_mock.call_args_list] == [1, 2, 4]


def test_limite_en_ruta_post_avisa_con_flash(cliente, flashes):
    with patch("github_api.actualizar_topics", side_effect=LimiteAPIError("Se agotó el límite de peticiones de la API de GitHub.")):
        respuesta = cliente.post("/topics/repo-uno", data={"topics": "flask"})

    assert respuesta.status_code == 302
    categoria, mensaje = flashes()[-1]
    assert categoria == "error"
    assert "límite" in mensaje.lower()


def test_limite_en_ruta_json_devuelve_429(cliente):
    with patch("github_api.obtener_contenido", side_effect=LimiteAPIError("Se agotó el límite de peticiones de la API de GitHub.")):
        respuesta = cliente.get("/archivos/repo-uno")

    assert respuesta.status_code == 429
    assert "límite" in respuesta.get_json()["error"].lower()


def test_limite_en_index_devuelve_503_con_mensaje(cliente):
    with patch("github_api.obtener_repos", side_effect=LimiteAPIError("Se agotó el límite de peticiones de la API de GitHub.")):
        respuesta = cliente.get("/")

    assert respuesta.status_code == 503
    assert "límite" in respuesta.data.decode().lower()
