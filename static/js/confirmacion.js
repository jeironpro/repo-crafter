// Modal de confirmación reutilizable. Devuelve una promesa con true/false.
window.confirmarAccion = function ({ titulo, mensaje, textoConfirmar = "Confirmar", tipo = "normal" }) {
    return new Promise(resolve => {
        const contenedor = document.createElement("div");
        contenedor.className = "contenedor-modal confirmacion-modal";
        contenedor.style.display = "flex";

        const modal = document.createElement("div");
        modal.className = "modal confirmacion-modal__caja";
        modal.setAttribute("role", "dialog");
        modal.setAttribute("aria-modal", "true");

        const tituloEl = document.createElement("h1");
        tituloEl.className = "confirmacion-modal__titulo";
        tituloEl.textContent = titulo;

        const mensajeEl = document.createElement("p");
        mensajeEl.className = "confirmacion-modal__mensaje";
        mensajeEl.textContent = mensaje;

        const acciones = document.createElement("div");
        acciones.className = "confirmacion-modal__acciones";

        const btnCancelar = document.createElement("button");
        btnCancelar.type = "button";
        btnCancelar.className = "btn btn--soft";
        btnCancelar.textContent = "Cancelar";

        const btnAceptar = document.createElement("button");
        btnAceptar.type = "button";
        btnAceptar.className = `btn ${tipo === "peligro" ? "btn--coral" : ""}`;
        btnAceptar.textContent = textoConfirmar;

        acciones.append(btnCancelar, btnAceptar);
        modal.append(tituloEl, mensajeEl, acciones);
        contenedor.appendChild(modal);
        document.body.appendChild(contenedor);

        const cerrar = resultado => {
            document.removeEventListener("keydown", alPulsarTecla);
            contenedor.remove();
            resolve(resultado);
        };

        const alPulsarTecla = evento => {
            if (evento.key === "Escape") {
                evento.preventDefault();
                cerrar(false);
            }
        };

        btnCancelar.addEventListener("click", () => cerrar(false));
        btnAceptar.addEventListener("click", () => cerrar(true));
        contenedor.addEventListener("click", evento => {
            if (evento.target === contenedor) cerrar(false);
        });
        document.addEventListener("keydown", alPulsarTecla);

        btnAceptar.focus();
    });
};
