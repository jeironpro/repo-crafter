function eliminarAcentos(texto) {
    return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}

const buscador = document.getElementById("buscador");
const filtroTema = document.getElementById("filtro-tema");
const filtroLenguaje = document.getElementById("filtro-lenguaje");
const ordenRepos = document.getElementById("orden-repos");
const contenedorListaRepos = document.querySelector(".contenedor-repos");
const tarjetasRepo = document.querySelectorAll(".tarjeta-repo");

function filtrarRepos() {
    const texto = eliminarAcentos(buscador.value.toLowerCase());
    const tema = filtroTema.value;
    const lenguaje = filtroLenguaje ? filtroLenguaje.value : "";

    tarjetasRepo.forEach(tarjeta => {
        const enlace = tarjeta.querySelector(".enlace-repo");
        const nombre = eliminarAcentos((enlace ? enlace.textContent : "").toLowerCase());
        const visibilidad = tarjeta.dataset.visibilidad || "";
        const pagina = (tarjeta.dataset.pagina || "").replace(/-/g, " ");
        const topics = tarjeta.dataset.topics ? tarjeta.dataset.topics.split(",") : [];

        const coincideTexto = nombre.includes(texto) || visibilidad.includes(texto) || pagina.includes(texto);
        const coincideTema = !tema || topics.includes(tema);
        const coincideLenguaje = !lenguaje || (tarjeta.dataset.lenguaje || "") === lenguaje;

        tarjeta.classList.toggle("oculta", !(coincideTexto && coincideTema && coincideLenguaje));
    });

    if (typeof window.actualizarPaginacion === "function") {
        window.actualizarPaginacion();
    }
    if (typeof window.actualizarVacio === "function") {
        window.actualizarVacio();
    }
}

function ordenarRepos() {
    if (!ordenRepos || !contenedorListaRepos) return;
    const criterio = ordenRepos.value;
    const tarjetas = Array.from(contenedorListaRepos.querySelectorAll(".tarjeta-repo"));
    if (tarjetas.length === 0) return;

    const nombreDe = tarjeta => (tarjeta.dataset.nombre || "").toLowerCase();
    const fechaDe = tarjeta => Date.parse(tarjeta.dataset.actualizado || "") || 0;

    tarjetas.sort((a, b) => {
        if (criterio === "nombre-az") return nombreDe(a).localeCompare(nombreDe(b), "es");
        if (criterio === "nombre-za") return nombreDe(b).localeCompare(nombreDe(a), "es");
        if (criterio === "actualizado") return fechaDe(b) - fechaDe(a) || Number(a.dataset.indice || 0) - Number(b.dataset.indice || 0);
        return Number(a.dataset.indice || 0) - Number(b.dataset.indice || 0);
    });

    tarjetas.forEach(tarjeta => contenedorListaRepos.appendChild(tarjeta));
}

function valorValido(select, valor) {
    if (!select) return "";
    return Array.from(select.options).some(opcion => opcion.value === valor) ? valor : "";
}

function sincronizarFiltros() {
    const estado = window.estadoUrl ? window.estadoUrl.leer() : {};
    buscador.value = estado.q || "";

    const tema = estado.tema || "";
    const temaValido = valorValido(filtroTema, tema);
    if (tema && !temaValido) {
        filtroTema.value = "";
        window.estadoUrl?.escribir({ tema: null }, true);
    } else {
        filtroTema.value = temaValido;
    }

    if (filtroLenguaje) {
        const lenguaje = estado.lenguaje || "";
        const lenguajeValido = valorValido(filtroLenguaje, lenguaje);
        if (lenguaje && !lenguajeValido) {
            filtroLenguaje.value = "";
            window.estadoUrl?.escribir({ lenguaje: null }, true);
        } else {
            filtroLenguaje.value = lenguajeValido;
        }
    }

    if (ordenRepos) {
        const orden = estado.orden || "";
        const ordenValido = valorValido(ordenRepos, orden);
        if (orden && !ordenValido) {
            ordenRepos.value = "";
            window.estadoUrl?.escribir({ orden: null }, true);
        } else {
            ordenRepos.value = ordenValido;
        }
    }

    ordenarRepos();
    filtrarRepos();
}

buscador.addEventListener("input", () => {
    filtrarRepos();
    window.estadoUrl?.escribir({ q: buscador.value || null, page: null }, true);
});

filtroTema.addEventListener("change", () => {
    filtrarRepos();
    window.estadoUrl?.escribir({ tema: filtroTema.value || null, page: null });
});

if (filtroLenguaje) {
    filtroLenguaje.addEventListener("change", () => {
        filtrarRepos();
        window.estadoUrl?.escribir({ lenguaje: filtroLenguaje.value || null, page: null });
    });
}

if (ordenRepos) {
    ordenRepos.addEventListener("change", () => {
        ordenarRepos();
        filtrarRepos();
        window.estadoUrl?.escribir({ orden: ordenRepos.value || null, page: null });
    });
}

window.addEventListener("popstate", sincronizarFiltros);

sincronizarFiltros();
