from app import create_app
from app.extensions import celery

flask_app = create_app()
flask_app.app_context().push()

import app.tasks.agent_tasks  # noqa: F401, E402 — register tasks with celery
