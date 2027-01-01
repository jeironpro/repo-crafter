/* Repo Crafter · paleta de comandos (Ctrl+K)
 * Navega repositorios y ejecuta acciones sin salir del teclado. */
(function () {
    const modal = document.getElementById("paleta");
    const input = document.getElementById("input-paleta");
    const lista = document.getElementById("lista-paleta");
    const vacio = document.getElementById("paleta-vacio");
    const botonAbrir = document.getElementById("abrir-paleta");
    if (!modal || !input || !lista) return;

    let elementos = [];
    let activo = -1;
    let focoPrevio = null;

    function normalizar(texto) {
        return (texto || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    }

    function cerrar() {
        modal.hidden = true;
        input.value = "";
        focoPrevio?.focus?.();
    }

    function enfocarBuscador() {
        const buscador = document.getElementById("buscador");
        if (!buscador) return;
        buscador.focus();
        buscador.select?.();
    }

    function ejecutarAccionSeleccion(nombre) {
        const buscador = document.getElementById("buscador");
        if (!buscador) return;
        buscador.value = nombre;
        buscador.dispatchEvent(new Event("input", { bubbles: true }));
        document.querySelectorAll(".vista").forEach(v => v.classList.remove("is-activo"));
    }

    function resaltarRepositorio(tarjeta) {
        tarjeta.scrollIntoView({ behavior: "smooth", block: "center" });
        tarjeta.animate(
            [
                { background: "oklch(87% 0.19 128 / 0.18)" },
                { background: "transparent" }
            ],
            { duration: 1400, easing: "ease-out" }
        );
    }

    function comandosFijos() {
        const acciones = [
            { icono: "add", texto: "Crear repositorio", tipo: "Acción", run: () => document.getElementById("abrir-modal-crea-repo")?.click() },
            { icono: "content_copy", texto: "Clonar todos los repositorios", tipo: "Acción", run: () => document.getElementById("abrir-modal-clona-repos")?.click() },
            { icono: "checklist", texto: "Seleccionar repositorios", tipo: "Acción", run: () => document.getElementById("abrir-seleccion")?.click() },
            { icono: "translate", texto: "Cambiar idioma", tipo: "Acción", run: () => document.getElementById("boton-idioma")?.click() },
            { icono: "docs", texto: "Generar resumen PDF", tipo: "Acción", run: () => { window.location.href = "/resumen"; } },
            { icono: "description", texto: "Generar resumen Word (.docx)", tipo: "Acción", run: () => { window.location.href = "/resumen?formato=docx"; } },
            { icono: "list", texto: "Vista: todos los repos", tipo: "Vista", run: () => { ejecutarAccionSeleccion(""); document.querySelector('.vista[data-vista=""]')?.classList.add("is-activo"); } },
            { icono: "public", texto: "Vista: repos públicos", tipo: "Vista", run: () => { ejecutarAccionSeleccion("publico"); document.querySelector('.vista[data-vista="publico"]')?.classList.add("is-activo"); } },
            { icono: "lock", texto: "Vista: repos privados", tipo: "Vista", run: () => { ejecutarAccionSeleccion("privado"); document.querySelector('.vista[data-vista="privado"]')?.classList.add("is-activo"); } },
            { icono: "language", texto: "Vista: repos con Pages", tipo: "Vista", run: () => { ejecutarAccionSeleccion("creada"); document.querySelector('.vista[data-vista="creada"]')?.classList.add("is-activo"); } },
            { icono: "search", texto: "Enfocar el buscador", tipo: "Ir", run: enfocarBuscador },
            { icono: "left_panel_close", texto: "Colapsar o expandir la barra lateral", tipo: "Ir", run: () => document.getElementById("boton-colapsar")?.click() },
            { icono: "logout", texto: "Salir", tipo: "Sesión", run: () => document.querySelector(".form-logout")?.submit() }
        ];
        return acciones.map(a => ({ ...a, grupo: "Acciones" }));
    }

    function comandosRepo() {
        return Array.from(document.querySelectorAll(".tarjeta-repo")).map(tarjeta => {
            const enlace = tarjeta.querySelector(".enlace-repo");
            const nombre = enlace ? enlace.textContent.trim() : "Repo";
            const visibilidad = tarjeta.dataset.visibilidad === "privado" ? "Privado" : "Público";
            return {
                icono: "folder",
                texto: nombre,
                tipo: visibilidad,
                grupo: "Repositorios",
                run: () => {
                    const filtro = document.getElementById("filtro-tema");
                    const buscador = document.getElementById("buscador");
                    if (filtro) filtro.value = "";
                    if (buscador) buscador.value = "";
                    document.querySelectorAll(".tarjeta-repo.oculta").forEach(t => t.classList.remove("oculta"));
                    window.actualizarPaginacion?.();
                    window.actualizarVacio?.();
                    resaltarRepositorio(tarjeta);
                }
            };
        });
    }

    function pintar() {
        const consulta = normalizar(input.value.trim());
        const todos = [...comandosRepo(), ...comandosFijos()];
        const filtrados = consulta
            ? todos.filter(c => normalizar(c.texto).includes(consulta) || normalizar(c.tipo).includes(consulta))
            : todos;

        lista.innerHTML = "";
        elementos = [];
        activo = -1;

        let grupoActual = null;
        filtrados.forEach(comando => {
            if (comando.grupo !== grupoActual) {
                grupoActual = comando.grupo;
                const liGrupo = document.createElement("li");
                liGrupo.className = "paleta__grupo";
                liGrupo.textContent = grupoActual;
                liGrupo.setAttribute("aria-hidden", "true");
                lista.appendChild(liGrupo);
            }
            const li = document.createElement("li");
            li.className = "paleta__item";
            li.setAttribute("role", "option");
            li.innerHTML = `
                <span class="material-symbols-outlined" aria-hidden="true"></span>
                <span class="paleta__item__texto"></span>
                <span class="paleta__item__tipo"></span>`;
            li.querySelector(".material-symbols-outlined").textContent = comando.icono;
            li.querySelector(".paleta__item__texto").textContent = comando.texto;
            li.querySelector(".paleta__item__tipo").textContent = comando.tipo;
            li.addEventListener("mouseenter", () => marcar(elementos.indexOf(li)));
            li.addEventListener("click", () => elegir(comando));
            lista.appendChild(li);
            elementos.push({ el: li, comando });
        });

        vacio.hidden = elementos.length > 0;
        if (elementos.length) marcar(0);
    }

    function marcar(indice) {
        if (!elementos.length) return;
        activo = (indice + elementos.length) % elementos.length;
        elementos.forEach((item, i) => {
            item.el.classList.toggle("is-activo", i === activo);
            item.el.setAttribute("aria-selected", String(i === activo));
        });
        elementos[activo].el.scrollIntoView({ block: "nearest" });
    }

    function elegir(comando) {
        cerrar();
        if (comando) setTimeout(() => comando.run(), 0);
    }

    function abrir() {
        if (!modal.hidden) return;
        focoPrevio = document.activeElement;
        modal.hidden = false;
        input.value = "";
        pintar();
        input.focus();
    }

    function elegirActivo() {
        if (activo >= 0 && elementos[activo]) elegir(elementos[activo].comando);
    }

    input.addEventListener("input", pintar);
    input.addEventListener("keydown", evento => {
        if (evento.key === "ArrowDown") { evento.preventDefault(); marcar(activo + 1); }
        else if (evento.key === "ArrowUp") { evento.preventDefault(); marcar(activo - 1); }
        else if (evento.key === "Enter") { evento.preventDefault(); elegirActivo(); }
        else if (evento.key === "Escape") { evento.preventDefault(); cerrar(); }
    });

    modal.addEventListener("mousedown", evento => {
        if (evento.target === modal) cerrar();
    });

    botonAbrir?.addEventListener("click", abrir);

    document.addEventListener("keydown", evento => {
        if ((evento.ctrlKey || evento.metaKey) && (evento.key || "").toLowerCase() === "k") {
            evento.preventDefault();
            if (modal.hidden) abrir(); else cerrar();
        } else if (evento.key === "Escape" && !modal.hidden) {
            cerrar();
        }
    });
})();
