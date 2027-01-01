const creaPaginas = document.querySelectorAll('input[name="crea-pagina"]');

creaPaginas.forEach(checkbox => {
    let estadoAnterior = checkbox.checked;

    checkbox.addEventListener('change', async () => {
        const tarjeta = checkbox.closest(".tarjeta-repo");
        const enlace = tarjeta ? tarjeta.querySelector(".enlace-repo") : null;
        const nombre = enlace ? enlace.textContent.trim() : "este repositorio";

        const vaEliminar = !checkbox.checked;
        const aceptar = await window.confirmarAccion({
            titulo: vaEliminar ? "¿Eliminar la página de GitHub Pages?" : "¿Crear la página de GitHub Pages?",
            mensaje: vaEliminar
                ? `Se eliminará la página publicada de "${nombre}".`
                : `Se creará la página de GitHub Pages para "${nombre}".`,
            textoConfirmar: vaEliminar ? "Eliminar página" : "Crear página",
            tipo: vaEliminar ? "peligro" : "normal",
        });

        if (aceptar) {
            checkbox.parentNode.parentNode.submit();
        } else {
            checkbox.checked = estadoAnterior;
        }
    });
});
