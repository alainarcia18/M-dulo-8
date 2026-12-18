# Biblioteca Personal Web (Flask + Jinja2 + Celery + Flask-Mail + KeyDB)

Aplicación web construida con **Flask**, **Jinja2**, **KeyDB** (`redis-py`), **Celery** y **Flask-Mail**. Permite gestionar una biblioteca personal y enviar correos electrónicos de confirmación de forma **asíncrona** (fuera del hilo principal de Flask) cada vez que se agrega o elimina un libro.

## Estructura del proyecto

```text
biblioteca_web_celery/
├── app.py                              # Rutas Flask, Flask-Mail, ProxyFix y disparo de tareas
├── celery_app.py                       # Instancia Celery integrada con el contexto de Flask
├── tasks.py                            # Tareas asíncronas de envío de correos con reintentos SMTP
├── extensions.py                       # Inicialización compartida de Flask-Mail
├── config.py                           # Configuración centralizada (.env: Flask, KeyDB, SMTP, Celery)
├── storage.py                          # Capa CRUD, validación y búsqueda en KeyDB
├── wsgi.py                             # Punto de entrada WSGI para Gunicorn
├── deploy/
│   └── nginx.conf                      # Configuración de proxy inverso Nginx -> Gunicorn
├── requirements.txt                    # Dependencias (Flask, Flask-Mail, Celery, redis, dotenv, gunicorn)
├── .env.example                        # Plantilla de variables de entorno
├── .gitignore                          # Exclusiones para GitHub (.env, .venv, __pycache__)
├── templates/
│   ├── base.html                       # Plantilla base con Bootstrap 5 y alertas flash
│   ├── macros.html                     # Macros Jinja2 reutilizables
│   ├── index.html                      # Listado de libros y resumen
│   ├── buscar.html                     # Página dinámica de búsqueda
│   ├── agregar.html                    # Formulario de alta
│   ├── editar.html                     # Formulario de edición
│   ├── eliminar.html                   # Página de confirmación de eliminación
│   └── emails/
│       └── notificacion_libro.html     # Plantilla HTML dinámica para correos
└── static/
    ├── css/styles.css
    ├── js/main.js
    └── img/logo.svg
```

## Ejecución en desarrollo (Windows PowerShell + VS Code)

Necesitarás **dos terminales** en VS Code dentro de la carpeta del proyecto: una para Flask y otra para el worker de Celery.

### 1. Entorno virtual y dependencias (una sola vez)

```powershell
py -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edita `.env` con tus credenciales de KeyDB/Redis Cloud y SMTP (por ejemplo **Mailtrap** para pruebas rápidas o **Gmail** con Contraseña de aplicación).

### 2. Terminal 1 — Servidor Flask

```powershell
.\.venv\Scripts\python.exe app.py
```

### 3. Terminal 2 — Worker de Celery (Windows)

```powershell
.\.venv\Scripts\python.exe -m celery -A celery_app.celery worker --loglevel=info --pool=solo
```

*(En Windows se usa `--pool=solo` porque el pool `prefork` por defecto es exclusivo de Unix/Linux.)*

## Despliegue en producción (Gunicorn + Nginx en Linux)

1. Iniciar la app Flask con Gunicorn:
   ```bash
   gunicorn --workers 3 --bind 127.0.0.1:8000 wsgi:app
   ```
2. Iniciar el worker de Celery en segundo plano:
   ```bash
   celery -A celery_app.celery worker --loglevel=info
   ```
3. Configurar Nginx usando el archivo de referencia `deploy/nginx.conf` (la app incluye `ProxyFix` para respetar las cabeceras `X-Forwarded-*`).
