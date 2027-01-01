const mensajes = document.querySelectorAll(".mensaje")
const DURACION_MENSAJE_MS = 8000

mensajes.forEach(mensaje => {
    const quitar = () => {
        mensaje.style.opacity = '0';
        mensaje.style.transition = 'opacity 0.3s';
        setTimeout(() => mensaje.remove(), 300);
    };

    const cerrar = document.createElement("button");
    cerrar.type = "button";
    cerrar.className = "mensaje__cerrar";
    cerrar.setAttribute("aria-label", "Cerrar mensaje");
    cerrar.textContent = "×";
    cerrar.addEventListener("click", quitar);
    mensaje.appendChild(cerrar);

    setTimeout(quitar, DURACION_MENSAJE_MS);
});
