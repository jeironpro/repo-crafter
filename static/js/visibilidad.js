const visibilidades = document.querySelectorAll('input[name="cambia-visibilidad"]');

visibilidades.forEach(checkbox => {
    let estadoAnterior = checkbox.checked;

    checkbox.addEventListener('change', async () => {
        const tarjeta = checkbox.closest(".tarjeta-repo");
        const enlace = tarjeta ? tarjeta.querySelector(".enlace-repo") : null;
        const nombre = enlace ? enlace.textContent.trim() : "este repositorio";

        const vaPrivado = checkbox.checked;
        const aceptar = await window.confirmarAccion({
            titulo: vaPrivado ? "¿Hacer privado el repositorio?" : "¿Hacer público el repositorio?",
            mensaje: vaPrivado
                ? `El repositorio "${nombre}" pasará a ser privado. Su página de GitHub Pages quedará no disponible.`
                : `El repositorio "${nombre}" pasará a ser público. Cualquiera podrá ver su código.`,
            textoConfirmar: vaPrivado ? "Hacer privado" : "Hacer público",
            tipo: "peligro",
        });

        if (aceptar) {
            checkbox.parentNode.parentNode.submit();
        } else {
            checkbox.checked = estadoAnterior;
        }
    });
});
