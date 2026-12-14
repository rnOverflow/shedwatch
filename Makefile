export UV_CACHE_DIR = .uv-cache

.PHONY: test

test:
	uv run pytest -v
