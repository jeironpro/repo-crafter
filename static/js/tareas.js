const panelTareas = document.getElementById("panel-tareas");
const botonAbrirTareas = document.getElementById("abrir-panel-tareas");
const botonCerrarTareas = document.getElementById("cerrar-panel-tareas");
const listaTareas = document.getElementById("lista-tareas");
const tareasVacio = document.getElementById("tareas-vacio");
const contadorTareas = document.getElementById("tareas-contador");
const tokenTareas = document.getElementById("csrf-token-tareas");

const tareasConocidas = new Map();
let sondeoActivo = null;

if (panelTareas && botonAbrirTareas) {
    const abrirPanel = (abrir) => {
        panelTareas.hidden = !abrir;
        botonAbrirTareas.setAttribute("aria-expanded", String(abrir));
        if (abrir) panelTareas.scrollIntoView({ block: "nearest" });
    };

    botonAbrirTareas.addEventListener("click", () => abrirPanel(panelTareas.hidden));
    botonCerrarTareas.addEventListener("click", () => abrirPanel(false));

    const ESTADOS = {
        pendiente: "En cola",
        en_curso: "En curso",
        terminada: "Hecha",
        error: "Error",
    };

    function pintarTarea(tarea) {
        const item = document.createElement("li");
        item.className = `tarea tarea--${tarea.estado}`;

        const cabecera = document.createElement("div");
        cabecera.className = "tarea__cabecera";

        const titulo = document.createElement("span");
        titulo.className = "tarea__titulo";
        titulo.textContent = tarea.titulo;

        const estado = document.createElement("span");
        estado.className = "tarea__estado";
        estado.textContent = ESTADOS[tarea.estado] || tarea.estado;

        const meta = document.createElement("span");
        meta.className = "tarea__meta";
        if (tarea.creada) {
            const fecha = new Date(tarea.creada * 1000);
            const hora = document.createElement("span");
            hora.className = "tarea__fecha";
            hora.textContent = fecha.toLocaleString("es-ES", {
                day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
            });
            meta.appendChild(hora);
        }
        meta.appendChild(estado);

        cabecera.append(titulo, meta);
        item.appendChild(cabecera);

        const pasos = document.createElement("ul");
        pasos.className = "tarea__pasos";
        (tarea.pasos || []).forEach(paso => {
            const li = document.createElement("li");
            li.className = `tarea__paso tarea__paso--${paso.estado}`;
            li.textContent = paso.texto;
            if (paso.detalle) {
                const detalle = document.createElement("span");
                detalle.className = "tarea__detalle";
                detalle.textContent = paso.detalle;
                li.appendChild(detalle);
            }
            pasos.appendChild(li);
        });
        item.appendChild(pasos);

        if (tarea.mensaje) {
            const mensaje = document.createElement("p");
            mensaje.className = "tarea__mensaje";
            mensaje.textContent = tarea.mensaje;
            item.appendChild(mensaje);
        }

        return item;
    }

    function renderTareas() {
        const ordenadas = Array.from(tareasConocidas.values())
            .sort((a, b) => (b.creada || 0) - (a.creada || 0));

        const activas = ordenadas.filter(t => t.estado === "pendiente" || t.estado === "en_curso").length;
        contadorTareas.textContent = String(activas);
        contadorTareas.hidden = activas === 0;

        tareasVacio.hidden = ordenadas.length > 0;
        listaTareas.textContent = "";
        ordenadas.slice(0, 10).forEach(tarea => listaTareas.appendChild(pintarTarea(tarea)));
    }

    async function consultarTarea(id) {
        try {
            const respuesta = await fetch(`/tareas/${encodeURIComponent(id)}`, {
                headers: { "Accept": "application/json" }
            });
            if (!respuesta.ok) return null;
            return await respuesta.json();
        } catch {
            return null;
        }
    }

    async function sondear() {
        const pendientes = Array.from(tareasConocidas.keys())
            .filter(id => {
                const t = tareasConocidas.get(id);
                return t.estado === "pendiente" || t.estado === "en_curso";
            });

        if (pendientes.length === 0) {
            sondeoActivo = null;
            return;
        }

        const resultados = await Promise.all(pendientes.map(consultarTarea));
        resultados.forEach(tarea => {
            if (tarea && tarea.id) tareasConocidas.set(tarea.id, tarea);
        });
        renderTareas();

        sondeoActivo = setTimeout(sondear, 900);
    }

    async function registrarTarea(id) {
        const tarea = await consultarTarea(id);
        if (tarea) tareasConocidas.set(tarea.id, tarea);
        renderTareas();
        abrirPanel(true);
        if (!sondeoActivo) sondear();
    }

    function mostrarErrorTarea(mensaje) {
        tareasConocidas.set(`error-${Date.now()}`, {
            id: `error-${Date.now()}`,
            titulo: "No se pudo iniciar la tarea",
            estado: "error",
            mensaje,
            pasos: [],
            creada: Date.now() / 1000,
        });
        renderTareas();
        abrirPanel(true);
    }

    async function lanzarTarea(url, datos) {
        const cuerpo = datos instanceof FormData ? datos : new FormData();
        if (datos && !(datos instanceof FormData)) {
            Object.entries(datos).forEach(([clave, valor]) => cuerpo.append(clave, valor));
        }
        if (tokenTareas) cuerpo.set("csrf_token", tokenTareas.value);

        try {
            const respuesta = await fetch(url, {
                method: "POST",
                body: cuerpo,
                headers: { "Accept": "application/json" },
            });
            const json = await respuesta.json().catch(() => ({}));
            if (!respuesta.ok || !json.id) {
                throw new Error(json.error || `Error ${respuesta.status}`);
            }
            await registrarTarea(json.id);
        } catch (error) {
            mostrarErrorTarea(error.message || "Error de red");
        }
    }

    // Formulario: crear repositorio
    const formCreaRepo = document.getElementById("form-crea-repo");
    if (formCreaRepo) {
        formCreaRepo.addEventListener("submit", evento => {
            evento.preventDefault();
            const modal = document.getElementById("modal-crea-repo");
            if (modal) modal.style.display = "none";
            lanzarTarea("/tareas/crea_repo", new FormData(formCreaRepo));
        });
    }

    // Formulario: clonar todos los repositorios
    const formClonaRepos = document.getElementById("form-clona-repos");
    if (formClonaRepos) {
        formClonaRepos.addEventListener("submit", evento => {
            evento.preventDefault();
            const modal = document.getElementById("modal-clona-repos");
            if (modal) modal.style.display = "none";
            lanzarTarea("/tareas/clona_todos", {});
        });
    }

    // Formulario: push
    const formActualiza = document.getElementById("form-actualiza-repo");
    if (formActualiza) {
        formActualiza.addEventListener("submit", evento => {
            evento.preventDefault();
            const ruta = formActualiza.action.replace("/push_repo/", "/tareas/push_repo/");
            const modal = document.getElementById("modal-actualiza-repo");
            if (modal) modal.style.display = "none";
            lanzarTarea(ruta, {});
        });
    }

    // Formulario: pull
    const formPull = document.getElementById("form-pull-repo");
    if (formPull) {
        formPull.addEventListener("submit", evento => {
            evento.preventDefault();
            const ruta = formPull.action.replace("/pull_repo/", "/tareas/pull_repo/");
            const modal = document.getElementById("modal-pull-repo");
            if (modal) modal.style.display = "none";
            lanzarTarea(ruta, {});
        });
    }

    // Al cargar, muestra las tareas recientes del servidor
    fetch("/tareas", { headers: { "Accept": "application/json" } })
        .then(respuesta => respuesta.ok ? respuesta.json() : null)
        .then(datos => {
            if (!datos || !Array.isArray(datos.tareas)) return;
            datos.tareas.slice(0, 10).forEach(resumen => {
                if (!tareasConocidas.has(resumen.id)) tareasConocidas.set(resumen.id, resumen);
            });
            renderTareas();
            if (Array.from(tareasConocidas.values()).some(t => t.estado === "pendiente" || t.estado === "en_curso")) {
                sondear();
            }
        })
        .catch(() => {});
}
