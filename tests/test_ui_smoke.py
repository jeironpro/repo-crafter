"""Smoke test de la interfaz (tema claro) contra un servidor local offline.

Arranca ``servidor_fake.py`` en un puerto libre (datos falsos, sin red) y
revisa con Playwright: layout de escritorio y móvil, interacciones básicas,
contraste WCAG AA y que no salga ninguna petición externa ni escritura a
GitHub.
"""

import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

import pytest
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
PASSWORD_LOCAL = "demo"
HOSTS_LOCALES = {"127.0.0.1", "localhost"}


def _puerto_libre():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def servidor_fake(tmp_path):
    puerto = _puerto_libre()
    url = f"http://127.0.0.1:{puerto}"
    carpeta_logs = tmp_path / "ui_smoke"
    carpeta_logs.mkdir()
    ruta_log = carpeta_logs / "servidor.log"

    entorno = os.environ.copy()
    entorno.update(
        {
            "GITHUB_USER": "usuario-demo",
            "GITHUB_EMAIL": "demo@example.invalid",
            "GITHUB_TOKEN": "token-demo",
            "APP_PASSWORD": PASSWORD_LOCAL,
            "SECRET_KEY": "clave-sesion-demo",
            "REPO_CRAFTER_DATOS": str(tmp_path / "datos"),
            "REPO_CRAFTER_REPOS": str(tmp_path / "repos"),
        }
    )

    archivo_log = open(ruta_log, "w", encoding="utf-8")
    proceso = subprocess.Popen(
        [sys.executable, str(RAIZ / "servidor_fake.py"), "--puerto", str(puerto)],
        cwd=RAIZ,
        env=entorno,
        stdout=archivo_log,
        stderr=subprocess.STDOUT,
    )

    limite = time.monotonic() + 20
    try:
        while True:
            if proceso.poll() is not None:
                archivo_log.flush()
                raise RuntimeError("servidor_fake.py terminó antes de tiempo:\n" + ruta_log.read_text(encoding="utf-8"))
            try:
                with urllib.request.urlopen(url + "/login", timeout=1) as respuesta:
                    if respuesta.status == 200:
                        break
            except OSError:
                if time.monotonic() > limite:
                    raise RuntimeError("servidor_fake.py no respondió en 20 s")
                time.sleep(0.15)
        yield {"url": url, "puerto": puerto, "log": ruta_log}
    finally:
        proceso.terminate()
        try:
            proceso.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proceso.kill()
            proceso.wait()
        archivo_log.close()


@pytest.fixture(scope="module")
def navegador():
    with sync_playwright() as playwright:
        opciones = {
            "headless": True,
            "args": ["--no-sandbox", "--disable-dev-shm-usage"],
        }
        try:
            browser = playwright.chromium.launch(channel="chrome", **opciones)
        except Exception:
            browser = playwright.chromium.launch(**opciones)
        try:
            yield browser
        finally:
            browser.close()


@contextmanager
def sesion_ui(navegador, base_url, ancho, alto):
    contexto = navegador.new_context(
        viewport={"width": ancho, "height": alto},
        locale="es-ES",
        reduced_motion="reduce",
    )
    externas = []

    def interceptar(ruta):
        host = urlparse(ruta.request.url).hostname
        if host in HOSTS_LOCALES:
            ruta.continue_()
        else:
            externas.append(ruta.request.url)
            ruta.abort()

    contexto.route("**/*", interceptar)
    pagina = contexto.new_page()
    try:
        pagina.goto(base_url + "/login", wait_until="load")
        pagina.fill("#password", PASSWORD_LOCAL)
        pagina.click("button[type=submit]")
        pagina.wait_for_url(re.compile(r"^" + re.escape(base_url) + r"/(\?.*)?$"))
        pagina.wait_for_selector(".tarjeta-repo")
        # Espera a que la animación de entrada deje las filas opacas
        pagina.wait_for_function(
            "() => [...document.querySelectorAll('.tarjeta-repo')].every(t => parseFloat(getComputedStyle(t).opacity) === 1)"
        )
        yield pagina, externas
    finally:
        contexto.close()


def auditar(pagina):
    pagina.evaluate(
        "() => fetch('/static/js/auditor-contraste.js').then(r => r.text()).then(code => eval(code))"
    )
    return pagina.evaluate("() => window.__auditar()")


def comprobar_auditoria(pagina, estado):
    resultado = auditar(pagina)
    assert resultado["fallos"] == [], f"Contraste WCAG AA fallido en {estado}: {resultado['fallos']}"
    assert resultado["overflow"] == [], f"Desborde horizontal en {estado}: {resultado['overflow']}"
    assert resultado["sw"] <= resultado["vw"], f"Contenido más ancho que la ventana en {estado}: {resultado}"
    return resultado


def tarjetas_visibles(pagina):
    return pagina.evaluate(
        """() => [...document.querySelectorAll('.tarjeta-repo')]
            .filter(t => !t.classList.contains('oculta') && t.style.display !== 'none').length"""
    )


def test_smoke_ui_tema_claro(servidor_fake, navegador):
    base = servidor_fake["url"]

    # ── Escritorio ────────────────────────────────────────────
    with sesion_ui(navegador, base, 1440, 900) as (pagina, externas_desktop):
        assert pagina.locator(".tarjeta-repo").count() == 32

        barra = pagina.locator(".sidebar").bounding_box()
        assert barra and 240 <= barra["width"] <= 260, f"Ancho de barra lateral inesperado: {barra}"

        fuentes = pagina.evaluate(
            """() => ({
                geist: document.fonts.check('16px Geist'),
                mono: document.fonts.check('16px "Geist Mono"'),
                iconos: document.fonts.check('16px "Material Symbols Outlined"'),
            })"""
        )
        assert all(fuentes.values()), f"Faltan fuentes locales: {fuentes}"

        tema = pagina.evaluate(
            """() => {
                const canvas = document.createElement('canvas');
                canvas.width = canvas.height = 1;
                const ctx = canvas.getContext('2d');
                const rgb = (color) => {
                    ctx.clearRect(0, 0, 1, 1);
                    ctx.fillStyle = color;
                    ctx.fillRect(0, 0, 1, 1);
                    const d = ctx.getImageData(0, 0, 1, 1).data;
                    return [d[0], d[1], d[2]];
                };
                const lum = (c) => {
                    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
                    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
                };
                const cs = getComputedStyle(document.body);
                return {
                    fondo: lum(rgb(cs.backgroundColor)),
                    texto: lum(rgb(cs.color)),
                };
            }"""
        )
        assert tema["fondo"] > 0.75, f"El tema claro no tiene fondo claro: {tema}"
        assert tema["texto"] < 0.2, f"El texto del tema claro no es oscuro: {tema}"

        comprobar_auditoria(pagina, "escritorio")

        # Vista rápida: públicos
        pagina.click('.vista[data-vista="publico"]')
        pagina.wait_for_function("() => document.getElementById('buscador').value === 'publico'")
        assert tarjetas_visibles(pagina) == 21
        assert "Públicos" in pagina.locator(".vista.is-activo").inner_text()
        assert "1–21 de 21" in pagina.locator(".paginacion__info").text_content()

        # Vista rápida: todos
        pagina.click('.vista[data-vista=""]')
        pagina.wait_for_function("() => document.getElementById('buscador').value === ''")
        assert tarjetas_visibles(pagina) == 25
        assert "1–25 de 32" in pagina.locator(".paginacion__info").text_content()

        # Buscador
        pagina.fill("#buscador", "facturacion")
        assert tarjetas_visibles(pagina) == 1
        assert pagina.locator(".tarjeta-repo:not(.oculta) .enlace-repo").inner_text().strip() == "api-facturacion"
        pagina.fill("#buscador", "")
        assert tarjetas_visibles(pagina) == 25

        # Filtro por lenguaje
        pagina.select_option("#filtro-lenguaje", "Python")
        pagina.wait_for_function(
            "() => document.querySelectorAll('.tarjeta-repo:not(.oculta)').length === 7"
        )
        assert "1–7 de 7" in pagina.locator(".paginacion__info").text_content()
        pagina.select_option("#filtro-lenguaje", "")
        pagina.wait_for_function(
            "() => document.querySelectorAll('.tarjeta-repo:not(.oculta)').length === 32"
        )

        # Orden por nombre y por actualizado
        pagina.select_option("#orden-repos", "nombre-az")
        primer_nombre = pagina.evaluate(
            "() => document.querySelector('.contenedor-repos .tarjeta-repo .enlace-repo').textContent.trim()"
        )
        assert primer_nombre == "api-facturacion", primer_nombre
        pagina.select_option("#orden-repos", "nombre-za")
        primer_nombre = pagina.evaluate(
            "() => document.querySelector('.contenedor-repos .tarjeta-repo .enlace-repo').textContent.trim()"
        )
        assert primer_nombre == "web-comunidad", primer_nombre
        pagina.select_option("#orden-repos", "actualizado")
        primer_nombre = pagina.evaluate(
            "() => document.querySelector('.contenedor-repos .tarjeta-repo .enlace-repo').textContent.trim()"
        )
        assert primer_nombre == "gestor-de-tareas", primer_nombre
        pagina.select_option("#orden-repos", "")
        primer_nombre = pagina.evaluate(
            "() => document.querySelector('.contenedor-repos .tarjeta-repo .enlace-repo').textContent.trim()"
        )
        assert primer_nombre == "gestor-de-tareas", primer_nombre

        # Comprobación del token
        pagina.click("#boton-comprobar-token")
        pagina.wait_for_function(
            "() => document.getElementById('estado-token').textContent.includes('Token válido')"
        )

        # Barra lateral colapsable
        pagina.click("#boton-colapsar")
        pagina.wait_for_function(
            "() => document.querySelector('.sidebar').getBoundingClientRect().width <= 80"
        )
        plegada = pagina.locator(".sidebar").bounding_box()
        assert plegada and 56 <= plegada["width"] <= 72, f"Barra lateral plegada incorrecta: {plegada}"
        pagina.click("#boton-colapsar")
        pagina.wait_for_function(
            "() => document.querySelector('.sidebar').getBoundingClientRect().width >= 240"
        )
        expandida = pagina.locator(".sidebar").bounding_box()
        assert expandida and 240 <= expandida["width"] <= 260

        # Paleta de comandos
        pagina.keyboard.press("Control+k")
        pagina.wait_for_selector("#paleta:not([hidden])")
        pagina.fill("#input-paleta", "resumen")
        textos = pagina.locator(".paleta__item__texto").all_inner_texts()
        assert any("resumen PDF" in texto for texto in textos), textos
        comprobar_auditoria(pagina, "paleta")
        pagina.keyboard.press("Escape")
        pagina.wait_for_selector("#paleta", state="hidden")

        # Modal de crear repositorio: foco atrapado, Esc y devolución del foco
        pagina.click("#abrir-modal-crea-repo")
        pagina.wait_for_selector("#modal-crea-repo", state="visible")
        pagina.wait_for_function(
            "() => parseFloat(getComputedStyle(document.querySelector('#modal-crea-repo .modal')).opacity) === 1"
        )
        comprobar_auditoria(pagina, "modal crear")
        assert pagina.evaluate(
            "() => document.getElementById('modal-crea-repo').contains(document.activeElement)"
        ), "El foco no entró en el modal"
        for _ in range(20):
            pagina.keyboard.press("Tab")
            assert pagina.evaluate(
                "() => document.getElementById('modal-crea-repo').contains(document.activeElement)"
            ), "El foco se escapó del modal"
        pagina.keyboard.press("Escape")
        pagina.wait_for_selector("#modal-crea-repo", state="hidden")
        assert pagina.evaluate("() => document.activeElement.id") == "abrir-modal-crea-repo"

        # Modo selección
        pagina.click("#abrir-seleccion")
        pagina.wait_for_selector("#barra-seleccion", state="visible")
        comprobar_auditoria(pagina, "selección")
        pagina.click("#boton-cancelar-seleccion")
        pagina.wait_for_selector("#barra-seleccion", state="hidden")

        assert externas_desktop == [], f"Peticiones externas en escritorio: {externas_desktop}"

    # ── Móvil ─────────────────────────────────────────────────
    with sesion_ui(navegador, base, 390, 844) as (pagina, externas_movil):
        assert tarjetas_visibles(pagina) == 25
        barra_movil = pagina.locator(".sidebar").bounding_box()
        assert barra_movil and barra_movil["height"] <= 320, f"Barra lateral móvil demasiado alta: {barra_movil}"
        assert pagina.locator(".form-logout button").is_visible(), "El botón Salir no se ve en móvil"
        comprobar_auditoria(pagina, "móvil")

        # Fila expandible
        pagina.click(".tarjeta-repo:nth-child(1) .chevron-acordeon")
        pagina.wait_for_selector(".tarjeta-repo.expandido .botones", state="visible")
        assert pagina.locator(".tarjeta-repo.expandido .botones").is_visible()
        comprobar_auditoria(pagina, "móvil con fila expandida")

        # Paleta en móvil
        pagina.click("#abrir-paleta")
        pagina.wait_for_selector("#paleta:not([hidden])")
        comprobar_auditoria(pagina, "paleta móvil")
        pagina.keyboard.press("Escape")
        pagina.wait_for_selector("#paleta", state="hidden")

        assert externas_movil == [], f"Peticiones externas en móvil: {externas_movil}"

    # ── Auditoría del servidor: solo lecturas y sin errores ──
    time.sleep(0.2)
    registro = servidor_fake["log"].read_text(encoding="utf-8")

    llamadas_falsas = re.findall(r"^\[github-falso\] (\w+)", registro, re.M)
    assert llamadas_falsas, "No se registró ninguna llamada a la API simulada"
    assert set(llamadas_falsas) <= {"GET"}, f"Escrituras a la API simulada: {llamadas_falsas}"

    peticiones_locales = re.findall(r"^\[http-local\] (\w+) (\S+)", registro, re.M)
    assert peticiones_locales, "No se registraron peticiones locales"
    for metodo, ruta in peticiones_locales:
        if metodo == "GET":
            continue
        assert metodo == "POST" and ruta == "/login", f"Petición local no permitida: {metodo} {ruta}"

    assert "Traceback" not in registro, "El servidor falso registró un error"
    assert "bloqueada por servidor_fake" not in registro, "Se intentó una petición externa"


def test_smoke_flujos_escritura(servidor_fake, navegador):
    """Flujos de escritura contra el servidor falso (renombrar, topics, visibilidad, borrar)."""
    base = servidor_fake["url"]
    with sesion_ui(navegador, base, 1440, 900) as (pagina, externas):
        # Renombrar repositorio
        pagina.click('.tarjeta-repo[data-nombre="cli-atajos"] .boton-cambiar-nombre-repo')
        pagina.wait_for_selector("#modal-cambiar-nombre-repo", state="visible")
        pagina.fill("#nuevo-nombre", "cli-atajos-v2")
        with pagina.expect_navigation():
            pagina.click("#form-cambiar-nombre-repo button[type=submit]")
        pagina.wait_for_selector(".tarjeta-repo[data-nombre=\"cli-atajos-v2\"]")
        assert "Repositorio renombrado correctamente" in pagina.locator(".contenedor-mensaje").inner_text()

        # Editar topics
        pagina.click('.tarjeta-repo[data-nombre="cli-atajos-v2"] .boton-topics')
        pagina.wait_for_selector("#modal-topics-repo", state="visible")
        pagina.fill("#entrada-topic", "nuevo-tema")
        pagina.keyboard.press("Enter")
        with pagina.expect_navigation():
            pagina.click("#form-topics-repo button[type=submit]")
        assert "Topics de 'cli-atajos-v2' actualizados correctamente" in pagina.locator(".contenedor-mensaje").inner_text()
        assert "nuevo-tema" in pagina.locator('.tarjeta-repo[data-nombre="cli-atajos-v2"]').inner_text()

        # Cambiar visibilidad con confirmación
        pagina.click('.tarjeta-repo[data-nombre="portfolio-web"] .visibilidad .deslizante')
        pagina.wait_for_selector(".confirmacion-modal", state="visible")
        with pagina.expect_navigation():
            pagina.get_by_role("button", name="Hacer privado").click()
        assert "Cambiado el repo 'portfolio-web' de publico a privado." in pagina.locator(".contenedor-mensaje").inner_text()
        assert pagina.locator('.tarjeta-repo[data-nombre="portfolio-web"]').get_attribute("data-visibilidad") == "privado"

        # Eliminar con nombre exacto
        pagina.click('.tarjeta-repo[data-nombre="cli-atajos-v2"] .boton-eliminar')
        pagina.wait_for_selector("#modal-elimina-repo", state="visible")
        assert pagina.locator("#boton-confirmar-elimina-repo").is_disabled()
        pagina.fill("#confirmar-elimina-nombre", "cli-atajos")
        assert pagina.locator("#boton-confirmar-elimina-repo").is_disabled()
        pagina.fill("#confirmar-elimina-nombre", "cli-atajos-v2")
        assert pagina.locator("#boton-confirmar-elimina-repo").is_enabled()
        with pagina.expect_navigation():
            pagina.click("#boton-confirmar-elimina-repo")
        assert "Repositorio 'cli-atajos-v2' eliminado correctamente" in pagina.locator(".contenedor-mensaje").inner_text()
        assert pagina.locator('.tarjeta-repo[data-nombre="cli-atajos-v2"]').count() == 0

        # Eliminar selección con confirmación ELIMINAR
        pagina.click("#abrir-seleccion")
        pagina.wait_for_selector("#barra-seleccion", state="visible")
        pagina.click('.tarjeta-repo[data-nombre="datos-abiertos"] .seleccion-checkbox')
        pagina.click("#boton-elimina-seleccion")
        pagina.wait_for_selector("#modal-elimina-seleccion", state="visible")
        assert pagina.locator("#boton-confirmar-elimina-seleccion").is_disabled()
        pagina.fill("#confirmar-elimina-seleccion", "ELIMINAR")
        assert pagina.locator("#boton-confirmar-elimina-seleccion").is_enabled()
        with pagina.expect_navigation():
            pagina.click("#boton-confirmar-elimina-seleccion")
        assert "1 repositorio(s) eliminados correctamente" in pagina.locator(".contenedor-mensaje").inner_text()
        assert pagina.locator('.tarjeta-repo[data-nombre="datos-abiertos"]').count() == 0

        assert externas == [], f"Peticiones externas en flujos de escritura: {externas}"

    time.sleep(0.2)
    registro = servidor_fake["log"].read_text(encoding="utf-8")
    llamadas_falsas = re.findall(r"^\[github-falso\] (\w+)", registro, re.M)
    assert {"PATCH", "PUT", "DELETE"} <= set(llamadas_falsas), llamadas_falsas
    assert "Traceback" not in registro, "El servidor falso registró un error"
    assert "bloqueada por servidor_fake" not in registro, "Se intentó una petición externa"
