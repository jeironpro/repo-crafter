import os
import secrets
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()

GITHUB_USER = os.getenv("GITHUB_USER")
GITHUB_EMAIL = os.getenv("GITHUB_EMAIL")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# Contraseña de acceso local a la interfaz (obligatoria)
APP_PASSWORD = os.getenv("APP_PASSWORD")

# Clave fija de sesiones/CSRF (si falta, se genera una aleatoria por arranque)
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)


def validar_configuracion():
    """Comprueba que las variables de GitHub estén definidas."""
    faltan = [
        nombre
        for nombre, valor in (
            ("GITHUB_USER", GITHUB_USER),
            ("GITHUB_EMAIL", GITHUB_EMAIL),
            ("GITHUB_TOKEN", GITHUB_TOKEN),
            ("APP_PASSWORD", APP_PASSWORD),
        )
        if not valor
    ]
    if faltan:
        raise RuntimeError(
            "Faltan variables de entorno: " + ", ".join(faltan) + ". Revísalas en el archivo .env"
        )

HOME = Path.home()
CARPETA_REPOS = Path(os.getenv("REPO_CRAFTER_REPOS", str(HOME / "Repositorios")))
# Carpeta para datos persistentes (tareas, caché de GitHub, respaldos)
DIR_DATOS = Path(os.getenv("REPO_CRAFTER_DATOS", str(HOME / ".repo-crafter")))

# Año actual para la licencia
YEAR = datetime.now().year

# Plantilla mínima de README
README_TEMPLATE = """# {project_name}

## 📜 Licencia
Este proyecto está bajo la licencia **MIT**.  
Consulta el archivo [LICENSE](LICENSE) para más detalles.
"""

# Plantilla de licencia MIT
LICENSE_TEMPLATE = """MIT License

Copyright (c) {year} {user}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
