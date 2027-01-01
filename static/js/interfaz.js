/* Repo Crafter · interacciones de la consola
 * Barra lateral colapsable, vistas rápidas, estado vacío, acordeón móvil y atajos. */
(function () {
    const shell = document.getElementById("app-shell");
    const botonColapsar = document.getElementById("boton-colapsar");
    const CLAVE = "rc-sidebar-colapsada";

    // ── Barra lateral colapsable ─────────────────────────────
    function aplicarColapso(colapsada) {
        if (!shell || !botonColapsar) return;
        shell.classList.toggle("sidebar-colapsada", colapsada);
        botonColapsar.setAttribute("aria-expanded", String(!colapsada));
        botonColapsar.setAttribute("aria-label", colapsada ? "Expandir barra lateral" : "Colapsar barra lateral");
        botonColapsar.title = colapsada ? "Expandir barra (Ctrl+B)" : "Colapsar barra (Ctrl+B)";
        const icono = botonColapsar.querySelector(".material-symbols-outlined");
        if (icono) icono.textContent = colapsada ? "left_panel_open" : "left_panel_close";
    }

    let colapsada = false;
    try { colapsada = localStorage.getItem(CLAVE) === "1"; } catch (_) { /* almacenamiento no disponible */ }
    aplicarColapso(colapsada);

    function alternarColapso() {
        colapsada = !colapsada;
        aplicarColapso(colapsada);
        try { localStorage.setItem(CLAVE, colapsada ? "1" : "0"); } catch (_) { /* sin persistencia */ }
    }
    if (botonColapsar) botonColapsar.addEventListener("click", alternarColapso);

    // ── Vistas rápidas (filtros predefinidos) ────────────────
    const vistas = Array.from(document.querySelectorAll(".vista"));
    const buscador = document.getElementById("buscador");
    const filtroTema = document.getElementById("filtro-tema");

    function marcarVista(valor) {
        vistas.forEach(v => v.classList.toggle("is-activo", (v.dataset.vista || "") === valor));
    }

    vistas.forEach(vista => {
        vista.addEventListener("click", () => {
            const valor = vista.dataset.vista || "";
            if (buscador) {
                buscador.value = valor;
                buscador.dispatchEvent(new Event("input", { bubbles: true }));
            }
            marcarVista(valor);
        });
    });

    function vistaDesdeTexto(texto) {
        const normal = (texto || "").trim().toLowerCase();
        return ["", "publico", "privado", "creada"].includes(normal) ? normal : null;
    }

    if (buscador) {
        buscador.addEventListener("input", () => {
            const v = vistaDesdeTexto(buscador.value);
            if (v !== null) marcarVista(v);
            else marcarVista(null);
            requestAnimationFrame(actualizarVacio);
        });
    }
    if (filtroTema) {
        filtroTema.addEventListener("change", () => requestAnimationFrame(actualizarVacio));
    }

    // ── Estado vacío de la consola ───────────────────────────
    const vacio = document.getElementById("vacio-repos");
    function actualizarVacio() {
        if (!vacio) return;
        const tarjetas = Array.from(document.querySelectorAll(".tarjeta-repo"));
        if (!tarjetas.length) {
            vacio.classList.add("is-visible");
            vacio.textContent = "Aún no tienes repositorios. Crea el primero desde la barra lateral.";
            return;
        }
        const visibles = tarjetas.filter(t => !t.classList.contains("oculta") && t.style.display !== "none");
        vacio.classList.toggle("is-visible", visibles.length === 0);
        if (visibles.length === 0) vacio.textContent = "Ningún repositorio coincide con el filtro actual.";
    }
    window.actualizarVacio = actualizarVacio;

    // ── Animación de entrada escalonada ──────────────────────
    const reduceMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const tarjetas = Array.from(document.querySelectorAll(".tarjeta-repo"));
    if (!reduceMovimiento) {
        tarjetas.slice(0, 12).forEach((tarjeta, indice) => {
            tarjeta.style.transitionDelay = `${Math.min(indice * 22, 220)}ms`;
            requestAnimationFrame(() => tarjeta.classList.add("is-in"));
        });
        tarjetas.slice(12).forEach(tarjeta => tarjeta.classList.add("is-in"));
    } else {
        tarjetas.forEach(tarjeta => tarjeta.classList.add("is-in"));
    }

    // ── Acordeón en pantallas estrechas ──────────────────────
    const mqEstrecha = window.matchMedia("(max-width: 768px)");
    tarjetas.forEach(tarjeta => {
        const cabecera = tarjeta.querySelector(".tarjeta-header");
        if (!cabecera) return;
        cabecera.addEventListener("click", evento => {
            if (!mqEstrecha.matches) return;
            if (evento.target.closest("button, a, input, label, form")) return;
            tarjeta.classList.toggle("expandido");
        });
    });

    // ── Atajos de teclado ────────────────────────────────────
    function escribiendo(evento) {
        const el = evento.target;
        return el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);
    }
    function hayModalAbierto() {
        return document.querySelector(".contenedor-modal[style*='flex'], .confirmacion-modal[style*='flex']") !== null
            || !document.getElementById("paleta")?.hidden;
    }

    document.addEventListener("keydown", evento => {
        if (evento.ctrlKey || evento.metaKey || evento.altKey) {
            if ((evento.key || "").toLowerCase() === "b" && !evento.shiftKey) {
                evento.preventDefault();
                alternarColapso();
            }
            return;
        }
        if (escribiendo(evento) || hayModalAbierto()) return;

        if (evento.key === "/" && buscador) {
            evento.preventDefault();
            buscador.focus();
            buscador.select?.();
            return;
        }
        if ((evento.key || "").toLowerCase() === "s") {
            const botonSeleccion = document.getElementById("abrir-seleccion");
            if (botonSeleccion && !evento.repeat) {
                evento.preventDefault();
                botonSeleccion.click();
            }
        }
    });

    actualizarVacio();
})();
