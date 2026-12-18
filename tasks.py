import logging
import smtplib
from datetime import datetime
from typing import Dict

from celery import shared_task
from flask import current_app, render_template
from flask_mail import Message

from extensions import mail

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    name="tasks.enviar_correo_libro",
    autoretry_for=(smtplib.SMTPException, OSError, TimeoutError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def enviar_correo_libro(self, accion: str, libro: Dict[str, str], destinatario: str | None = None) -> Dict[str, str]:
    """Envía de forma asíncrona un correo de confirmación al agregar o eliminar un libro."""
    destino = (destinatario or current_app.config.get("NOTIFICATION_EMAIL") or "").strip()
    mail_server = (current_app.config.get("MAIL_SERVER") or "").strip()

    if not destino:
        mensaje_error = "No hay correo destinatario configurado (NOTIFICATION_EMAIL o MAIL_USERNAME)."
        logger.warning(mensaje_error)
        return {"status": "skipped", "detail": mensaje_error}

    if not mail_server:
        mensaje_error = "MAIL_SERVER no está configurado en el archivo .env."
        logger.warning(mensaje_error)
        return {"status": "skipped", "detail": mensaje_error}

    accion_norm = (accion or "").strip().lower()
    titulo = libro.get("titulo", "Sin título")
    autor = libro.get("autor", "Desconocido")
    genero = libro.get("genero", "Sin género")
    estado = libro.get("estado", "Pendiente")
    fecha_hora = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

    if accion_norm == "agregado":
        asunto = f"Biblioteca Personal: Libro agregado - {titulo}"
        resumen_accion = "Se ha registrado un nuevo libro en tu biblioteca personal."
    elif accion_norm == "eliminado":
        asunto = f"Biblioteca Personal: Libro eliminado - {titulo}"
        resumen_accion = "Se ha eliminado un libro de tu biblioteca personal."
    else:
        asunto = f"Biblioteca Personal: Actualización - {titulo}"
        resumen_accion = "Se ha realizado una operación en tu biblioteca personal."

    cuerpo_texto = (
        f"{resumen_accion}\n\n"
        f"Detalles del libro:\n"
        f"- Título: {titulo}\n"
        f"- Autor: {autor}\n"
        f"- Género: {genero}\n"
        f"- Estado de lectura: {estado}\n"
        f"- Fecha y hora: {fecha_hora}\n"
    )

    cuerpo_html = render_template(
        "emails/notificacion_libro.html",
        accion=accion_norm,
        resumen_accion=resumen_accion,
        libro={
            "titulo": titulo,
            "autor": autor,
            "genero": genero,
            "estado": estado,
        },
        fecha_hora=fecha_hora,
    )

    mensaje = Message(
        subject=asunto,
        recipients=[destino],
        body=cuerpo_texto,
        html=cuerpo_html,
    )

    try:
        mail.send(mensaje)
        logger.info("Correo '%s' enviado correctamente a %s.", asunto, destino)
        return {"status": "sent", "recipient": destino, "subject": asunto}
    except (smtplib.SMTPException, OSError, TimeoutError) as exc:
        logger.error(
            "Error SMTP al enviar correo '%s' a %s (intento %s): %s",
            asunto,
            destino,
            self.request.retries + 1,
            exc,
        )
        raise
