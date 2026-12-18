import logging
from flask import Flask, flash, redirect, render_template, request, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from extensions import init_celery, mail
from storage import BibliotecaStorage, BibliotecaStorageError

logger = logging.getLogger(__name__)


def _encolar_notificacion_correo(accion: str, libro: dict) -> bool:
    """Encola el envío de correo en Celery sin bloquear la respuesta HTTP de Flask."""
    from tasks import enviar_correo_libro

    try:
        enviar_correo_libro.delay(accion=accion, libro=libro)
        return True
    except Exception as exc:
        logger.warning("No se pudo encolar la tarea de correo en Celery/KeyDB: %s", exc)
        return False


def create_app(storage: BibliotecaStorage | None = None) -> Flask:
    """Factory principal de Flask con Jinja2, KeyDB, Flask-Mail, Celery y soporte Nginx/Gunicorn."""
    app = Flask(__name__)
    app.config.from_object(Config)

    # Compatibilidad con cabeceras de proxy inverso (Nginx -> Gunicorn)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    mail.init_app(app)
    init_celery(app)

    db = storage if storage is not None else BibliotecaStorage()

    @app.route("/")
    def index():
        error_conexion = None
        libros = []

        try:
            libros = db.listar_libros()
        except BibliotecaStorageError as exc:
            error_conexion = str(exc)
            flash(error_conexion, "danger")

        resumen = db.calcular_resumen(libros)

        return render_template(
            "index.html",
            libros=libros,
            resumen=resumen,
            error_conexion=error_conexion,
        )

    @app.route("/buscar", methods=["GET"])
    def buscar_libros():
        termino = request.args.get("q", "").strip()
        campo = request.args.get("campo", "todos").strip().lower()
        estado = request.args.get("estado", "todos").strip()

        if campo not in ("todos", "titulo", "autor", "genero"):
            campo = "todos"
        if estado != "todos" and estado not in Config.ESTADOS_LECTURA:
            estado = "todos"

        busqueda_activa = bool(termino) or estado != "todos"
        error_conexion = None
        resultados = []

        try:
            resultados = db.buscar_libros(
                termino=termino,
                campo=campo,
                estado=estado,
            )
        except BibliotecaStorageError as exc:
            error_conexion = str(exc)
            flash(error_conexion, "danger")

        return render_template(
            "buscar.html",
            libros=resultados,
            termino=termino,
            campo=campo,
            estado=estado,
            estados=Config.ESTADOS_LECTURA,
            busqueda_activa=busqueda_activa,
            error_conexion=error_conexion,
        )

    @app.route("/agregar", methods=["GET", "POST"])
    def agregar_libro():
        datos_form = {
            "titulo": "",
            "autor": "",
            "genero": "",
            "estado": "Pendiente",
        }

        if request.method == "POST":
            datos_form = {
                "titulo": request.form.get("titulo", "").strip(),
                "autor": request.form.get("autor", "").strip(),
                "genero": request.form.get("genero", "").strip(),
                "estado": request.form.get("estado", "").strip(),
            }

            datos_validados, errores = db.validar_datos(
                datos_form["titulo"],
                datos_form["autor"],
                datos_form["genero"],
                datos_form["estado"],
            )

            if errores:
                for error in errores:
                    flash(error, "warning")
                return render_template(
                    "agregar.html",
                    libro=datos_form,
                    estados=Config.ESTADOS_LECTURA,
                )

            try:
                if db.existe_duplicado(
                    datos_validados["titulo"],
                    datos_validados["autor"],
                ):
                    flash(
                        f"Ya existe un libro registrado con el título '{datos_validados['titulo']}' "
                        f"del autor '{datos_validados['autor']}'.",
                        "warning",
                    )
                    return render_template(
                        "agregar.html",
                        libro=datos_form,
                        estados=Config.ESTADOS_LECTURA,
                    )

                libro_creado = db.agregar_libro(
                    titulo=datos_validados["titulo"],
                    autor=datos_validados["autor"],
                    genero=datos_validados["genero"],
                    estado=datos_validados["estado"],
                )

                encolado = _encolar_notificacion_correo("agregado", libro_creado)
                if encolado:
                    flash(
                        f"Libro '{datos_validados['titulo']}' agregado correctamente. "
                        "Se ha programado el envío del correo de confirmación.",
                        "success",
                    )
                else:
                    flash(
                        f"Libro '{datos_validados['titulo']}' agregado correctamente, "
                        "pero no se pudo encolar el correo en Celery.",
                        "warning",
                    )
                return redirect(url_for("index"))
            except BibliotecaStorageError as exc:
                flash(str(exc), "danger")

        return render_template(
            "agregar.html",
            libro=datos_form,
            estados=Config.ESTADOS_LECTURA,
        )

    @app.route("/editar/<libro_id>", methods=["GET", "POST"])
    def editar_libro(libro_id: str):
        try:
            libro_actual = db.obtener_libro(libro_id)
        except BibliotecaStorageError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("index"))

        if not libro_actual:
            flash("El libro solicitado no existe o ya fue eliminado.", "warning")
            return redirect(url_for("index"))

        if request.method == "POST":
            datos_form = {
                "id": libro_id,
                "titulo": request.form.get("titulo", "").strip(),
                "autor": request.form.get("autor", "").strip(),
                "genero": request.form.get("genero", "").strip(),
                "estado": request.form.get("estado", "").strip(),
            }

            datos_validados, errores = db.validar_datos(
                datos_form["titulo"],
                datos_form["autor"],
                datos_form["genero"],
                datos_form["estado"],
            )

            if errores:
                for error in errores:
                    flash(error, "warning")
                return render_template(
                    "editar.html",
                    libro=datos_form,
                    estados=Config.ESTADOS_LECTURA,
                )

            try:
                if db.existe_duplicado(
                    datos_validados["titulo"],
                    datos_validados["autor"],
                    excluir_id=libro_id,
                ):
                    flash(
                        f"Ya existe otro libro con el título '{datos_validados['titulo']}' "
                        f"del autor '{datos_validados['autor']}'.",
                        "warning",
                    )
                    return render_template(
                        "editar.html",
                        libro=datos_form,
                        estados=Config.ESTADOS_LECTURA,
                    )

                actualizado = db.actualizar_libro(
                    libro_id=libro_id,
                    titulo=datos_validados["titulo"],
                    autor=datos_validados["autor"],
                    genero=datos_validados["genero"],
                    estado=datos_validados["estado"],
                )
                if not actualizado:
                    flash("El libro ya no existe en la base de datos.", "warning")
                else:
                    flash(
                        f"Libro '{datos_validados['titulo']}' actualizado correctamente.",
                        "success",
                    )
                return redirect(url_for("index"))
            except BibliotecaStorageError as exc:
                flash(str(exc), "danger")
                return render_template(
                    "editar.html",
                    libro=datos_form,
                    estados=Config.ESTADOS_LECTURA,
                )

        return render_template(
            "editar.html",
            libro=libro_actual,
            estados=Config.ESTADOS_LECTURA,
        )

    @app.route("/eliminar/<libro_id>", methods=["GET", "POST"])
    def eliminar_libro(libro_id: str):
        try:
            libro = db.obtener_libro(libro_id)
        except BibliotecaStorageError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("index"))

        if not libro:
            flash("El libro no fue encontrado o ya había sido eliminado.", "warning")
            return redirect(url_for("index"))

        if request.method == "POST":
            try:
                eliminado = db.eliminar_libro(libro_id)
                if eliminado:
                    encolado = _encolar_notificacion_correo("eliminado", libro)
                    if encolado:
                        flash(
                            f"Libro '{libro.get('titulo', '')}' eliminado correctamente. "
                            "Se ha programado el envío del correo de confirmación.",
                            "success",
                        )
                    else:
                        flash(
                            f"Libro '{libro.get('titulo', '')}' eliminado correctamente, "
                            "pero no se pudo encolar el correo en Celery.",
                            "warning",
                        )
                else:
                    flash("No se pudo eliminar el libro seleccionado.", "warning")
            except BibliotecaStorageError as exc:
                flash(str(exc), "danger")
            return redirect(url_for("index"))

        return render_template("eliminar.html", libro=libro)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host=Config.FLASK_HOST,
        port=Config.FLASK_PORT,
        debug=Config.FLASK_DEBUG,
    )
