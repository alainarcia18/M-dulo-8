"""Punto de entrada WSGI para despliegue en producción con Gunicorn y Nginx."""

from app import app

if __name__ == "__main__":
    app.run()
