function eliminarAcentos(texto) {
    return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}

const buscador = document.getElementById("buscador");
const filtroTema = document.getElementById("filtro-tema");
const tarjetasRepo = document.querySelectorAll(".tarjeta-repo");

function filtrarRepos() {
    const texto = eliminarAcentos(buscador.value.toLowerCase());
    const tema = filtroTema.value;

    tarjetasRepo.forEach(tarjeta => {
        const enlace = tarjeta.querySelector(".enlace-repo");
        const nombre = eliminarAcentos((enlace ? enlace.textContent : "").toLowerCase());
        const visibilidad = tarjeta.dataset.visibilidad || "";
        const pagina = (tarjeta.dataset.pagina || "").replace(/-/g, " ");
        const topics = tarjeta.dataset.topics ? tarjeta.dataset.topics.split(",") : [];

        const coincideTexto = nombre.includes(texto) || visibilidad.includes(texto) || pagina.includes(texto);
        const coincideTema = !tema || topics.includes(tema);

        tarjeta.classList.toggle("oculta", !(coincideTexto && coincideTema));
    });

    if (typeof window.actualizarPaginacion === "function") {
        window.actualizarPaginacion();
    }
}

function sincronizarFiltros() {
    const estado = window.estadoUrl ? window.estadoUrl.leer() : {};
    buscador.value = estado.q || "";

    const tema = estado.tema || "";
    const existe = Array.from(filtroTema.options).some(opcion => opcion.value === tema);
    if (tema && !existe) {
        filtroTema.value = "";
        window.estadoUrl?.escribir({ tema: null }, true);
    } else {
        filtroTema.value = tema;
    }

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

window.addEventListener("popstate", sincronizarFiltros);

sincronizarFiltros();
