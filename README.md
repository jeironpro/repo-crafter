# repo-crafter

## Descripción
Este proyecto forma parte de mi portafolio personal.  
El objetivo es demostrar buenas prácticas de programación, organización y documentación en GitHub.  
El proyecto se mejoró visualmente usando el modelo de OpenCode.

## Características
- **Gestión de repositorios**: crear, clonar (individual, todos o por selección), renombrar y eliminar (individual o por selección) repos directamente desde la interfaz.
- **Visibilidad y despliegue**: alterna público/privado y activa/desactiva GitHub Pages por repo.
- **About de GitHub**: gestiona la descripción y la página web (homepage) del "About" de cada repo desde un modal.
- **Sincronización**: hacer `git pull` o `git fetch` en cada repo clonado, además del commit y push habituales.
- **Topics**: añade y quita topics de cada repo con validación.
- **Explorador de archivos**: navega carpetas y archivos de cada repo (vía API de GitHub) y visualiza archivos de texto plano en un visor integrado.
- **Resumen descargable**: genera un resumen clasificado (desplegados / públicos / privados / no autorizados / mi contenido) en **PDF** o **DOCX editable**, con una tabla final de todos los lenguajes presentes en los repositorios (también los secundarios), sin repetir.
- **Búsqueda y paginación**: filtro instantáneo por nombre, visibilidad, página y topic; paginación client-side. El estado (filtros, página, explorador) se mantiene en la URL.

## Uso
Para utilizar esta aplicación, sigue estos pasos:

### 1. Crea y configura un entorno virtual python:
    1. Crea el entorno:
        - python -m venv .venv

    2. Activa el entorno:
        - source .venv/bin/activate

    3. Instala las dependencias:
        - pip install -r requirements.txt

> **Nota:** la generación del PDF usa WeasyPrint, que requiere librerías del sistema.
> En Debian/Ubuntu: `sudo apt install libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf-2.0-0`

### 2. Crea un token clásico en GitHub:
    1. Accede a tu cuenta de GitHub y ve a
    **Settings → Developer settings → Personal access tokens → Tokens (classic)**

    2. Haz clic en **“Generate new token (classic)”**.

    3. Selecciona los permisos necesarios:
        - `repo`  
        - `delete_repo`

    4. Copia el token generado y guárdalo en un lugar seguro.

### 3. Crea un archivo .env 
    1. En la raíz del proyecto, crea un archivo llamado `.env` y añade las siguientes variables de entorno:
        - GITHUB_TOKEN=tu_token_aqui
        - GITHUB_USER=tu_usuario_de_github
        - GITHUB_EMAIL=tu_email_de_github
        - APP_PASSWORD=una_contrasena_local (obligatoria; protege el acceso a la app)
        - SECRET_KEY=una_clave_larga_y_aleatoria (opcional; si falta se genera una por arranque)

> **Nota:** el archivo `.env` está en `.gitignore`; no lo subas al repositorio.

### 4. Ejecuta la aplicación:
    1. Desde la raíz del proyecto:
        - python app.py

    2. Para modo debug:
        - FLASK_DEBUG=1 python app.py

## Seguridad
La aplicación pide una contraseña local (`APP_PASSWORD` en `.env`) antes de mostrar la interfaz o atender cualquier endpoint. La sesión se guarda en una cookie `HttpOnly` y se cierra con el botón **Salir**. Aun así, Flask escucha en `127.0.0.1` por defecto; no la expongas en una red pública y usa una contraseña larga.

## Scripts de utilidad
- `python buscar_readmes.py [--csv [RUTA]]`: busca en los README de todos tus repositorios la plantilla antigua del portafolio y lista las coincidencias. Con `--csv` las exporta a un archivo.
- `python reescribir_readmes.py [--raiz RUTA]`: genera README profesionales a partir de `contenido_readmes.py`. Por defecto trabaja sobre las copias locales en `~/Repositorios-copy` (subcarpetas `publico/` y `privado/`), no sobre `~/Repositorios`.

## Revisión de la interfaz sin red
Para revisar el diseño, el layout y el contraste sin tocar GitHub ni depender de internet:

1. Arranca el servidor local con datos falsos:
   - `venv/bin/python servidor_fake.py` (32 repositorios de ejemplo en el puerto 5057)
   - `venv/bin/python servidor_fake.py --vacio` (sin repositorios, para el estado vacío)
   - Opciones: `--puerto N` y `--contrasena CLAVE` (por defecto `demo`).
2. Abre `http://127.0.0.1:5057/login` e inicia sesión con la contraseña local (`demo` por defecto).
3. Comprueba el layout en escritorio (1440 px) y en móvil (390 px) con las herramientas de desarrollo del navegador. Todos los recursos (CSS, JS, fuentes Geist, Geist Mono y Material Symbols) se sirven desde `127.0.0.1`.
4. Contraste: en la consola de DevTools ejecuta:
   - `fetch('/static/js/auditor-contraste.js').then(r => r.text()).then(code => eval(code));`
   - `__auditar()`
   - Repite `__auditar()` con la paleta (`Ctrl+K`), los modales, el panel de tareas y las filas expandidas abiertos. Debe devolver `fallos: []`, `overflow: []` y `sw <= vw`.

Qué garantiza `servidor_fake.py`:
- Responde en memoria a `/user/repos`, lenguajes, contenido y plantillas de `.gitignore`. No hay peticiones a `api.github.com`.
- Bloquea cualquier petición HTTP saliente (`HTTPAdapter.send` falla con error), así que ninguna ruta puede alcanzar GitHub.
- Las rutas de escritura (`POST`, `PATCH`, `PUT`, `DELETE`) se contestan en local sin modificar el estado falso; al reiniciar vuelve a los 32 repositorios fijos.
- Cada registro queda en la salida del servidor: `[http-local]` para peticiones del navegador y `[github-falso]` para llamadas a la API simulada. En una revisión de solo lectura solo deben aparecer métodos `GET`.

## Tests
    - python -m pytest tests -q
    - Smoke test de interfaz (tema claro, offline): `python -m pytest tests/test_ui_smoke.py -q`
      Usa Playwright con Chrome del sistema o Chromium. Para preparar el entorno: `pip install -r requirements-dev.txt` y `python -m playwright install chromium`.

## Licencia
Este proyecto está bajo la licencia **MIT**.  
Consulta el archivo [LICENSE](LICENSE) para más detalles.
