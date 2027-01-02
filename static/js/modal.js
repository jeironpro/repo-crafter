// Accesibilidad de modales: role dialog y cierre como botón real
[...document.querySelectorAll('.contenedor-modal')].forEach(contenedor => {
    const modal = contenedor.querySelector('.modal');
    if (modal) {
        modal.setAttribute('role', 'dialog');
        modal.setAttribute('aria-modal', 'true');
    }

    contenedor.querySelectorAll('.cabecera-modal > span.material-symbols-outlined[id]').forEach(icono => {
        const boton = document.createElement('button');
        boton.type = 'button';
        boton.id = icono.id;
        boton.className = icono.className;
        boton.setAttribute('aria-label', 'Cerrar');
        boton.textContent = icono.textContent;
        icono.replaceWith(boton);
    });
});

const botonesCambiaNombreRepo = document.querySelectorAll(".boton-cambiar-nombre-repo");
const modalCambiaNombreRepo = document.getElementById('modal-cambiar-nombre-repo');
const formularioCambiaNombreRepo = document.getElementById('form-cambiar-nombre-repo');
const inputCambiaNombreRepo = document.getElementById("nuevo-nombre");

botonesCambiaNombreRepo.forEach(boton => {
    boton.addEventListener("click", async () => {
        const nombre = boton.dataset.nuevo_nombre;
        inputCambiaNombreRepo.value = nombre;
        formularioCambiaNombreRepo.action = `/cambia_nombre/${nombre}`;
        modalCambiaNombreRepo.style.display = "flex";
    });
});

const cerrarModalCambiaNombreRepo = document.getElementById('cerrar-modal-cambiar-nombre-repo');
cerrarModalCambiaNombreRepo.addEventListener('click', () => {
    modalCambiaNombreRepo.style.display = 'none';
});

const modalCreaRepo = document.getElementById('modal-crea-repo');
const abrirModalCreaRepo = document.getElementById('abrir-modal-crea-repo');
const cerrarModalCreaRepo = document.getElementById('cerrar-modal-crea-repo');

abrirModalCreaRepo.addEventListener("click", () => {
    modalCreaRepo.style.display = 'flex';
});

cerrarModalCreaRepo.addEventListener('click', () => {
    modalCreaRepo.style.display = 'none';
});

modalCreaRepo.addEventListener('click', (e) => {
    if (e.target === modalCreaRepo) {
        modalCreaRepo.style.display = 'none';
    }
});


const modalClonaRepos = document.getElementById('modal-clona-repos');
const abrirModalClonaRepos = document.getElementById('abrir-modal-clona-repos');
const cerrarModalClonaRepos = document.getElementById('cerrar-modal-clona-repos');
const botonCerrarModalClonaRepos = document.getElementById('boton-cerrar-modal-clona-repos');

abrirModalClonaRepos.addEventListener("click", () => {
    modalClonaRepos.style.display = 'flex';
});

botonCerrarModalClonaRepos.addEventListener("click", () => {
    modalClonaRepos.style.display = 'none';
});

cerrarModalClonaRepos.addEventListener('click', () => {
    modalClonaRepos.style.display = 'none';
});

modalClonaRepos.addEventListener('click', (e) => {
    if (e.target === modalClonaRepos) {
        modalClonaRepos.style.display = 'none';
    }
});

const botonesConfirmaRepo = document.querySelectorAll(".boton-confirmar");
const modalConfirmaRepo = document.getElementById('modal-confirma-repo');
const formularioCommit = document.getElementById('form-confirma-repo');

botonesConfirmaRepo.forEach(boton => {
    boton.addEventListener("click", async () => {
        const nombre = boton.dataset.nombre;
        const visibilidad = boton.dataset.visibilidad;

        try {
            const respuesta = await fetch(`/estado_repo/${visibilidad}/${nombre}`);

            if (!respuesta.ok) {
                const texto = await respuesta.text();
                throw new Error(`Error: ${texto} - Estado: ${respuesta.status}`);
            }
            const datos = await respuesta.json();

            const lista = document.getElementById("lista-archivos");
            lista.textContent = "";

            if (datos.archivos.length === 0) {
                const elemento = document.createElement("li");
                elemento.classList.add("elemento");
                elemento.textContent = "No hay cambios pendientes";
                lista.appendChild(elemento);
            } else {
                datos.archivos.forEach(({ archivo, estado }) => {
                    const elemento = document.createElement("li");
                    elemento.classList.add("elemento");

                    const inputSelecciona = document.createElement("input");
                    inputSelecciona.type = "checkbox";
                    inputSelecciona.value = archivo;
                    inputSelecciona.checked = true;
                    inputSelecciona.name = "archivos";
                    elemento.appendChild(inputSelecciona);

                    const estadoEl = document.createElement("strong");
                    estadoEl.textContent = estado;
                    elemento.appendChild(estadoEl);

                    const archivoEl = document.createElement("span");
                    archivoEl.textContent = archivo;
                    elemento.appendChild(archivoEl);

                    lista.appendChild(elemento);
                });
            }

            formularioCommit.action = `/commit_repo/${visibilidad}/${nombre}`;
            modalConfirmaRepo.style.display = 'flex';
        } catch (error) {
            console.error("Error obteniendo estado del repo:", error);
        }
    });
});


const cerrarModalConfirmaRepo = document.getElementById('cerrar-modal-confirma-repo');
cerrarModalConfirmaRepo.addEventListener('click', () => {
    modalConfirmaRepo.style.display = 'none';
});


const botonesActualizaRepo = document.querySelectorAll(".boton-actualizar");
const modalActualizaRepo = document.getElementById('modal-actualiza-repo');
const formularioActualiza = document.getElementById('form-actualiza-repo');

botonesActualizaRepo.forEach(boton => {
    boton.addEventListener("click", async () => {
        const visibilidad = boton.dataset.visibilidad;
        const nombre = boton.dataset.nombre;

        formularioActualiza.action = `/push_repo/${visibilidad}/${nombre}`;
        modalActualizaRepo.style.display = "flex";
    });
});

const cerrarModalActualizaRepo = document.getElementById('cerrar-modal-actualiza-repo');
cerrarModalActualizaRepo.addEventListener('click', () => {
    modalActualizaRepo.style.display = 'none';
});


const botonesTagueaRepo = document.querySelectorAll(".boton-taguear");
const modalTagueaRepo = document.getElementById('modal-taguea-repo');
const formularioTaguea = document.getElementById('form-taguea-repo');

botonesTagueaRepo.forEach(boton => {
    boton.addEventListener("click", async () => {
        const nombre = boton.dataset.nombre;
        const visibilidad = boton.dataset.visibilidad;

        formularioTaguea.action = `/crea_tag/${visibilidad}/${nombre}`;
        modalTagueaRepo.style.display = 'flex';
    });
});


const cerrarModalTagueaRepo = document.getElementById('cerrar-modal-taguea-repo');
cerrarModalTagueaRepo.addEventListener('click', () => {
    modalTagueaRepo.style.display = 'none';
});


const botonesEliminaRepo = document.querySelectorAll(".boton-eliminar");
const modalEliminaRepo = document.getElementById('modal-elimina-repo');
const formularioElimina = document.getElementById('form-elimina-repo');

botonesEliminaRepo.forEach(boton => {
    boton.addEventListener("click", async () => {
        const nombre = boton.dataset.nombre;

        formularioElimina.action = `/elimina_repo/${nombre}`;
        const inputConfirmar = document.getElementById("confirmar-elimina-nombre");
        const botonConfirmar = document.getElementById("boton-confirmar-elimina-repo");
        if (inputConfirmar) {
            inputConfirmar.value = "";
            inputConfirmar.dataset.esperado = nombre;
        }
        if (botonConfirmar) botonConfirmar.disabled = true;
        modalEliminaRepo.style.display = "flex";
    });
});

const cerrarModalEliminaRepo = document.getElementById('cerrar-modal-elimina-repo');
cerrarModalEliminaRepo.addEventListener('click', () => {
    modalEliminaRepo.style.display = 'none';
});

const botonCerrarModalEliminaRepo = document.getElementById('boton-cerrar-modal-elimina-repo');
botonCerrarModalEliminaRepo.addEventListener("click", () => {
    modalEliminaRepo.style.display = 'none';
});

const botonesClonaRepo = document.querySelectorAll(".boton-clonar");
const modalClonaRepo = document.getElementById('modal-clona-repo');
const formularioClona = document.getElementById('form-clona-repo');

botonesClonaRepo.forEach(boton => {
    boton.addEventListener("click", async () => {
        const nombre = boton.dataset.nombre;
        const visibilidad = boton.dataset.visibilidad;

        formularioClona.action = `/clona_repo/${nombre}/${visibilidad}`;
        modalClonaRepo.style.display = "flex";
    });
});

const cerrarModalClonaRepo = document.getElementById('cerrar-modal-clona-repo');
cerrarModalClonaRepo.addEventListener('click', () => {
    modalClonaRepo.style.display = 'none';
});

const botonCerrarModalClonaRepo = document.getElementById('boton-cerrar-modal-clona-repo');
botonCerrarModalClonaRepo.addEventListener("click", () => {
    modalClonaRepo.style.display = 'none';
});


// Confirmación por nombre para eliminar un repositorio
const inputConfirmarElimina = document.getElementById("confirmar-elimina-nombre");
const botonConfirmarElimina = document.getElementById("boton-confirmar-elimina-repo");
if (inputConfirmarElimina && botonConfirmarElimina) {
    inputConfirmarElimina.addEventListener("input", () => {
        botonConfirmarElimina.disabled = inputConfirmarElimina.value.trim() !== (inputConfirmarElimina.dataset.esperado || "");
    });
}

// Accesibilidad de modales: foco atrapado, Escape y devolución del foco
(() => {
    const FOCALIZABLES = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    let ultimoFoco = null;
    let habiaModal = false;

    function modalesAbiertos() {
        return Array.from(document.querySelectorAll(".contenedor-modal"))
            .filter(contenedor => {
                const estilo = getComputedStyle(contenedor);
                return estilo.display !== "none" && estilo.visibility !== "hidden" && !contenedor.hidden;
            });
    }

    function modalCima() {
        const abiertos = modalesAbiertos();
        return abiertos[abiertos.length - 1] || null;
    }

    function enfocables(contenedor) {
        return Array.from(contenedor.querySelectorAll(FOCALIZABLES))
            .filter(elemento => elemento.offsetParent !== null || elemento === document.activeElement);
    }

    function enfocarPrimero(contenedor) {
        const lista = enfocables(contenedor);
        if (lista.length) {
            lista[0].focus();
        } else {
            contenedor.setAttribute("tabindex", "-1");
            contenedor.focus();
        }
    }

    function revisarFoco() {
        const abiertos = modalesAbiertos();
        if (abiertos.length && !habiaModal) {
            ultimoFoco = document.activeElement;
            enfocarPrimero(abiertos[abiertos.length - 1]);
        } else if (!abiertos.length && habiaModal) {
            if (ultimoFoco && document.contains(ultimoFoco) && typeof ultimoFoco.focus === "function") {
                ultimoFoco.focus();
            }
            ultimoFoco = null;
        }
        habiaModal = abiertos.length > 0;
    }

    const observador = new MutationObserver(revisarFoco);
    observador.observe(document.body, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ["style", "hidden", "class"],
    });
    revisarFoco();

    document.addEventListener("keydown", evento => {
        const abiertos = modalesAbiertos();
        if (!abiertos.length) return;
        const modal = abiertos[abiertos.length - 1];

        if (evento.key === "Escape") {
            if (modal.classList.contains("confirmacion-modal")) return;
            if (modal.id === "modal-archivos-repo" || modal.id === "modal-ver-archivo") return;
            evento.preventDefault();
            modal.style.display = "none";
            return;
        }

        if (evento.key === "Tab") {
            const lista = enfocables(modal);
            if (!lista.length) {
                evento.preventDefault();
                return;
            }
            const primero = lista[0];
            const ultimo = lista[lista.length - 1];
            const activo = document.activeElement;
            if (!modal.contains(activo)) {
                evento.preventDefault();
                primero.focus();
                return;
            }
            if (evento.shiftKey && activo === primero) {
                evento.preventDefault();
                ultimo.focus();
            } else if (!evento.shiftKey && activo === ultimo) {
                evento.preventDefault();
                primero.focus();
            }
        }
    }, true);
})();
