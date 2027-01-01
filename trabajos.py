"""Trabajos largos que se ejecutan como tareas en segundo plano."""
import git_ops
import tareas


def lanzar_crea_repo(nombre, visibilidad, gitignore):
    pasos = [
        "Crear archivos locales",
        "Crear commit inicial",
        "Crear repositorio en GitHub",
        "Subir cambios (push)",
    ]

    def ejecutar(progreso):
        mensaje = git_ops.crear_repo(nombre, visibilidad, gitignore, progreso=progreso.paso)
        return mensaje, "correctamente" in mensaje

    return tareas.lanzar("crea_repo", f"Crear repositorio {nombre}", pasos, ejecutar)


def lanzar_clonar_todos():
    pasos = ["Obtener lista de repositorios", "Clonar repositorios"]

    def ejecutar(progreso):
        mensaje, categoria = git_ops.clonar_todos(progreso=progreso.paso)
        return mensaje, categoria == "success"

    return tareas.lanzar("clonar_todos", "Clonar todos los repositorios", pasos, ejecutar)


def lanzar_push(carpeta_repo, nombre):
    pasos = [f"Enviar cambios (push) de {nombre}"]

    def ejecutar(progreso):
        ok = git_ops.hacer_push(carpeta_repo, progreso=progreso.paso)
        mensaje = (
            f"Repositorio actualizado en {carpeta_repo}"
            if ok
            else f"Error al actualizar el repositorio en {carpeta_repo}"
        )
        return mensaje, ok

    return tareas.lanzar("push_repo", f"Push de {nombre}", pasos, ejecutar)


def lanzar_pull(carpeta_repo, nombre):
    pasos = [f"Traer cambios (pull) de {nombre}"]

    def ejecutar(progreso):
        ok = git_ops.hacer_pull(carpeta_repo, progreso=progreso.paso)
        mensaje = (
            f"Pull realizado correctamente en '{nombre}'"
            if ok
            else f"Error al hacer pull en '{nombre}'"
        )
        return mensaje, ok

    return tareas.lanzar("pull_repo", f"Pull de {nombre}", pasos, ejecutar)
