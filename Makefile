export UV_CACHE_DIR = .uv-cache

.PHONY: test report

test:
	uv run pytest -v

report:
	uv run python -m scripts.report
