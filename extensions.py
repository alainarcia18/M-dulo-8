from celery import Celery, Task
from flask import Flask
from flask_mail import Mail

mail = Mail()


def init_celery(app: Flask) -> Celery:
    """Crea y vincula la instancia de Celery con el contexto de la aplicación Flask."""

    class FlaskTask(Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)

    celery_inst = Celery(app.name, task_cls=FlaskTask)
    celery_inst.config_from_object(app.config["CELERY"])
    celery_inst.set_default()
    app.extensions["celery"] = celery_inst
    return celery_inst