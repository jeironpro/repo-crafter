// Comprobación del token de GitHub desde la barra lateral
(() => {
    const boton = document.getElementById("boton-comprobar-token");
    const estado = document.getElementById("estado-token");
    if (!boton || !estado) return;

    boton.addEventListener("click", async () => {
        boton.disabled = true;
        estado.className = "estado-token";
        estado.textContent = "Comprobando…";
        try {
            const respuesta = await fetch("/estado_token", { headers: { "Accept": "application/json" } });
            const datos = await respuesta.json().catch(() => ({}));
            if (datos.valido) {
                estado.className = "estado-token estado-token--ok";
                estado.textContent = datos.recomendacion || "Token válido";
            } else {
                estado.className = "estado-token estado-token--error";
                estado.textContent = datos.mensaje || "No se pudo comprobar el token";
            }
        } catch {
            estado.className = "estado-token estado-token--error";
            estado.textContent = "Error de red al comprobar el token";
        } finally {
            boton.disabled = false;
        }
    });
})();
