export UV_CACHE_DIR = .uv-cache

.PHONY: test report up

test:
	uv run pytest -v

report:
	uv run python -m scripts.report

up:
	uv run uvicorn shedwatch.main:app --host 127.0.0.1 --port 8002 --timeout-graceful-shutdown 1
