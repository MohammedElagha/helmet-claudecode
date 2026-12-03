# Python profile

Detect the tool from config: `pyproject.toml` (Poetry/uv/hatch/PEP 621), `requirements.txt`, `Pipfile`. Use the project's virtual environment; never install packages without user approval.

## Review traps
- Mutable default arguments, bare `except:`, `subprocess` with `shell=True` on input, `pickle`/`yaml.load` on untrusted data.
- Django/Flask/FastAPI: check authorization per view/route, serializer/schema field allowlists, raw SQL usage, `DEBUG`/`SECRET_KEY` handling.
- Async code: blocking calls inside `async def`.
- Type hints at boundaries; resource cleanup via context managers.

## Testing
`pytest` (or `unittest` when that is what the project uses). Use fixtures and an isolated database. Respect existing markers for slow/integration tests.

## Performance
Sample `python`/`gunicorn`/`uvicorn` processes with `resources.py`; compare cold vs warm workers.
