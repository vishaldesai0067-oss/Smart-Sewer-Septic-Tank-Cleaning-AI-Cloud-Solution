# Deployment

Use a managed PostgreSQL database, inject unique secrets through the deployment environment, and terminate HTTPS at a managed reverse proxy. Persist uploads outside container filesystems or replace local storage with object storage. Run migrations before release, expose only health checks, restrict CORS, back up database and upload objects, and rehearse recovery. Gunicorn serves Flask in the backend image.
