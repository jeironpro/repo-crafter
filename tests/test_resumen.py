import threading
from io import BytesIO
from unittest.mock import patch

from docx import Document

import resumen
from tests.conftest import RespuestaFake


def test_topics_despliegue_detecta_cualquier_topic_con_pages(repo_falso):
    repo = repo_falso(topics=["flask", "github-pages", "cloudflare-pages", "api"])
    assert resumen.topics_despliegue(repo) == ["github-pages", "cloudflare-pages"]


def test_esta_desplegado_es_insensible_a_mayusculas(repo_falso):
    assert resumen.esta_desplegado(repo_falso(topics=["GitHub-Pages"]))
    assert not resumen.esta_desplegado(repo_falso(topics=["frontend"]))


def test_topics_no_autorizado_es_insensible_a_mayusculas(repo_falso):
    repo = repo_falso(topics=["api", "Unauthorized", "x-unauthorized-app"])
    assert resumen.topics_no_autorizado(repo) == ["Unauthorized", "x-unauthorized-app"]
    assert resumen.no_autorizado(repo)
    assert not resumen.no_autorizado(repo_falso(topics=["frontend"]))


def test_clasificar_repos_separa_en_cinco_grupos(repo_falso):
    repos = [
        repo_falso(nombre="desplegado-publico", privado=False, topics=["github-pages"]),
        repo_falso(nombre="desplegado-privado", privado=True, topics=["cloudflare-pages"]),
        repo_falso(nombre="normal-publico", privado=False),
        repo_falso(nombre="normal-privado", privado=True),
        repo_falso(nombre="sin-acceso", topics=["unauthorized"]),
        repo_falso(nombre="con-mi-contenido", topics=["my-content"]),
    ]

    grupos = resumen.clasificar_repos(repos)

    nombres = {grupo: [r["name"] for r in lista] for grupo, lista in grupos.items()}
    assert set(nombres["desplegados"]) == {"desplegado-publico", "desplegado-privado"}
    assert nombres["publicos"] == ["normal-publico"]
    assert nombres["privados"] == ["normal-privado"]
    assert nombres["no_autorizado"] == ["sin-acceso"]
    assert nombres["mi_contenido"] == ["con-mi-contenido"]


def test_clasificar_repos_ordena_alfabeticamente(repo_falso):
    repos = [
        repo_falso(nombre="zeta"),
        repo_falso(nombre="Alfa"),
        repo_falso(nombre="media"),
    ]

    grupos = resumen.clasificar_repos(repos)

    assert [r["name"] for r in grupos["publicos"]] == ["Alfa", "media", "zeta"]


def test_nombre_archivo_incluye_fecha():
    assert resumen.nombre_archivo().startswith("resumen-repos-")
    assert resumen.nombre_archivo().endswith(".pdf")
    assert resumen.nombre_archivo("docx").endswith(".docx")


def test_lenguajes_de_repos_une_desgloses_sin_repetir(repo_falso):
    datos = {
        "a": {"Python": 100, "HTML": 50},
        "b": {"Python": 200, "Markdown": 10},
        "c": {"HTML": 80},
        "d": {},
    }

    assert resumen.lenguajes_de_repos(datos) == [
        ("HTML", 2), ("Python", 2), ("Markdown", 1)
    ]


def test_lenguajes_de_repos_solo_define_desgloses_vacios():
    assert resumen.lenguajes_de_repos({"a": {}, "b": {}}) == []


def test_generar_docx_produce_documento_con_seis_tablas(repo_falso):
    repos = [
        repo_falso(nombre="b-pages", topics=["github-pages"]),
        repo_falso(nombre="a-privado", privado=True),
        repo_falso(nombre="sin-acceso", topics=["unauthorized"]),
        repo_falso(nombre="mi-contenido", topics=["my-content"]),
    ]
    grupos = resumen.clasificar_repos(repos)
    topics = {r["name"]: resumen.topics_despliegue(r) for r in grupos["desplegados"]}
    topics.update({r["name"]: resumen.topics_no_autorizado(r) for r in grupos["no_autorizado"]})
    topics.update({r["name"]: resumen.topics_mi_contenido(r) for r in grupos["mi_contenido"]})

    lenguajes = resumen.lenguajes_de_repos({
        "b-pages": {"Python": 120, "HTML": 200},
        "a-privado": {"HTML": 80},
        "sin-acceso": {"Python": 300},
        "mi-contenido": {},
    })

    documento = Document(BytesIO(
        resumen.generar_docx(grupos, topics, "usuario-test", lenguajes)
    ))

    assert len(documento.tables) == 6

    desplegados = documento.tables[0]
    assert [celda.text for celda in desplegados.rows[0].cells] == [
        "Nombre", "Visibilidad", "Topics de despliegue"
    ]
    assert desplegados.rows[1].cells[0].text == "b-pages"
    assert desplegados.rows[1].cells[1].text == "Público"
    assert "github-pages" in desplegados.rows[1].cells[2].text

    assert documento.tables[1].rows[1].cells[0].text == "Ninguno"
    assert documento.tables[2].rows[1].cells[0].text == "a-privado"

    no_autorizados = documento.tables[3]
    assert [celda.text for celda in no_autorizados.rows[0].cells] == [
        "Nombre", "Visibilidad", "Topics no autorizados"
    ]
    assert no_autorizados.rows[1].cells[0].text == "sin-acceso"
    assert no_autorizados.rows[1].cells[1].text == "Público"
    assert "unauthorized" in no_autorizados.rows[1].cells[2].text

    mi_contenido = documento.tables[4]
    assert [celda.text for celda in mi_contenido.rows[0].cells] == [
        "Nombre", "Visibilidad", "Topics mi contenido"
    ]
    assert mi_contenido.rows[1].cells[0].text == "mi-contenido"
    assert "my-content" in mi_contenido.rows[1].cells[2].text

    lenguajes = documento.tables[5]
    assert [celda.text for celda in lenguajes.rows[0].cells] == ["Lenguaje", "Repositorios"]
    assert lenguajes.rows[1].cells[0].text == "HTML"
    assert lenguajes.rows[1].cells[1].text == "2"
    assert lenguajes.rows[2].cells[0].text == "Python"
    assert lenguajes.rows[2].cells[1].text == "2"


def _respuestas_resumen(repos, lenguajes_por_repo):
    """Fake de requests.get que sirve /user/repos paginado y /languages por repo."""
    def _obtener(url, **kwargs):
        if "languages" in url:
            nombre = url.split("/")[-2]
            return RespuestaFake(datos=lenguajes_por_repo.get(nombre, {}))
        if "user/repos" in url and kwargs.get("params", {}).get("page") == 2:
            return RespuestaFake(datos=[])
        return RespuestaFake(datos=repos)

    return _obtener


def test_ruta_resumen_formato_docx_devuelve_word_valido(cliente, repo_falso):
    repos = [repo_falso(nombre="con-pages", topics=["github-pages"])]
    lenguajes = {"con-pages": {"Python": 150, "HTML": 60}}

    with patch("github_api.requests.get", side_effect=_respuestas_resumen(repos, lenguajes)):
        respuesta = cliente.get("/resumen?formato=docx")

    assert respuesta.status_code == 200
    assert "wordprocessingml" in respuesta.mimetype
    assert resumen.nombre_archivo("docx") in respuesta.headers["Content-Disposition"]

    documento = Document(BytesIO(respuesta.data))
    assert len(documento.tables) == 6
    assert documento.tables[0].rows[1].cells[0].text == "con-pages"
    assert documento.tables[5].rows[1].cells[0].text == "HTML"
    assert documento.tables[5].rows[1].cells[1].text == "1"
    assert documento.tables[5].rows[2].cells[0].text == "Python"


def test_ruta_resumen_formato_invalido_rechaza(cliente):
    assert cliente.get("/resumen?formato=xls").status_code == 400


def test_ruta_resumen_devuelve_pdf(cliente, repo_falso):
    repos = [
        repo_falso(nombre="con-pages", topics=["github-pages"]),
        repo_falso(nombre="sin-pages"),
        repo_falso(nombre="privado-sin-pages", privado=True),
    ]
    lenguajes = {
        "con-pages": {"JavaScript": 300, "HTML": 100},
        "sin-pages": {"JavaScript": 50},
        "privado-sin-pages": {},
    }

    with patch("github_api.requests.get", side_effect=_respuestas_resumen(repos, lenguajes)), \
         patch("resumen.generar_pdf", return_value=b"%PDF-fake") as generar:
        respuesta = cliente.get("/resumen")

    assert respuesta.status_code == 200
    assert respuesta.mimetype == "application/pdf"
    assert respuesta.data == b"%PDF-fake"
    assert "attachment" in respuesta.headers["Content-Disposition"]
    assert resumen.nombre_archivo() in respuesta.headers["Content-Disposition"]

    html_renderizado = generar.call_args[0][0]
    assert "Repositorios desplegados" in html_renderizado
    assert "Repositorios públicos no desplegados" in html_renderizado
    assert "Repositorios privados no desplegados" in html_renderizado
    assert "Repositorios no autorizados" in html_renderizado
    assert "Repositorios con mi contenido" in html_renderizado
    assert "con-pages" in html_renderizado
    assert "Lenguajes de los repositorios" in html_renderizado


def test_ruta_resumen_sin_repos_devuelve_pdf_vacio_de_datos(cliente):
    with patch("github_api.requests.get", return_value=RespuestaFake(datos=[])), \
         patch("resumen.generar_pdf", return_value=b"%PDF-vacio") as generar:
        respuesta = cliente.get("/resumen")

    assert respuesta.status_code == 200
    html_renderizado = generar.call_args[0][0]
    assert html_renderizado.count("Ninguno") == 6


def test_ruta_resumen_docx_sin_repos(cliente):
    with patch("github_api.requests.get", return_value=RespuestaFake(datos=[])):
        respuesta = cliente.get("/resumen?formato=docx")

    assert respuesta.status_code == 200
    documento = Document(BytesIO(respuesta.data))
    assert len(documento.tables) == 6
    for tabla in documento.tables:
        assert tabla.rows[1].cells[0].text == "Ninguno"


def test_ruta_resumen_descarga_lenguajes_en_paralelo(cliente, repo_falso):
    repos = [
        repo_falso(nombre="repo-a"),
        repo_falso(nombre="repo-b"),
        repo_falso(nombre="repo-c"),
    ]
    # Si las descargas fueran secuenciales, el barrier fallaría por timeout
    barrera = threading.Barrier(len(repos))
    nombres_vistos = []
    candado = threading.Lock()

    def obtener_lenguajes_falso(nombre):
        with candado:
            nombres_vistos.append(nombre)
        barrera.wait(timeout=2)
        return {"Python": 10} if nombre != "repo-b" else {"HTML": 5}

    with patch("github_api.requests.get", side_effect=_respuestas_resumen(repos, {})), \
         patch("github_api.obtener_lenguajes", side_effect=obtener_lenguajes_falso):
        respuesta = cliente.get("/resumen?formato=docx")

    assert respuesta.status_code == 200
    assert sorted(nombres_vistos) == ["repo-a", "repo-b", "repo-c"]

    documento = Document(BytesIO(respuesta.data))
    filas = {fila.cells[0].text: fila.cells[1].text for fila in documento.tables[5].rows[1:]}
    assert filas == {"Python": "2", "HTML": "1"}


def test_ruta_resumen_ignora_error_de_lenguajes_de_un_repo(cliente, repo_falso):
    repos = [
        repo_falso(nombre="repo-ok", topics=["github-pages"]),
        repo_falso(nombre="repo-falla", topics=["github-pages"]),
    ]
    lenguajes = {"repo-ok": {"Python": 100}, "repo-falla": {"Ruby": 50}}

    def obtener_lenguajes_falso(nombre):
        if nombre == "repo-falla":
            raise RuntimeError("Error 500: Internal Server Error")
        return lenguajes[nombre]

    with patch("github_api.requests.get", side_effect=_respuestas_resumen(repos, {})), \
         patch("github_api.obtener_lenguajes", side_effect=obtener_lenguajes_falso):
        respuesta = cliente.get("/resumen?formato=docx")

    assert respuesta.status_code == 200
    documento = Document(BytesIO(respuesta.data))

    # La tabla de desplegados conserva ambos repos
    assert documento.tables[0].rows[1].cells[0].text == "repo-falla"
    assert documento.tables[0].rows[2].cells[0].text == "repo-ok"

    # Solo aparece el lenguaje del repo que respondió bien
    filas = {fila.cells[0].text: fila.cells[1].text for fila in documento.tables[5].rows[1:]}
    assert filas == {"Python": "1"}
    assert "Ruby" not in filas
