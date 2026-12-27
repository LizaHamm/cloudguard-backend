BEGIN;

INSERT INTO public.service (name, description)
VALUES
    (
        'CloudGuard Backend',
        'Service technique FastAPI surveille par le pipeline ML'
    ),
    (
        'CloudGuard Frontend',
        'Service technique frontend Nginx surveille par le pipeline ML'
    ),
    (
        'CloudGuard PostgreSQL',
        'Service technique PostgreSQL surveille par le pipeline ML'
    )
ON CONFLICT (name) DO NOTHING;

COMMIT;