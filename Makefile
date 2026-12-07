# VulnScope — one-word commands.  Usage:  make <target>
# Windows: needs `make` (see START.md). Port-killing uses scripts/free-port.ps1
# (a file, so it works whether make runs recipes via cmd or sh, and never errors).

PS = powershell -NoProfile -ExecutionPolicy Bypass -Command
FREEPORT = powershell -NoProfile -ExecutionPolicy Bypass -File scripts/free-port.ps1
OLLAMAUP = powershell -NoProfile -ExecutionPolicy Bypass -File scripts/ensure-ollama.ps1

.PHONY: help setup install fixtures build run dev stop restart engine clean ollama

help:
	@echo VulnScope commands:
	@echo   make setup     - install deps, generate fixtures, build (run once / after pulling)
	@echo   make run       - stop old server, start Ollama + model, start the production app (localhost:3000)
	@echo   make dev       - stop old server, start Ollama + model, start the dev server (hot reload)
	@echo   make restart   - same as run (stops the old one first)
	@echo   make stop      - stop whatever is on port 3000
	@echo   make ollama    - start Ollama and load the Copilot model (pentest-qwen)
	@echo   make engine    - start the Python static-analysis engine (port 8765)
	@echo   make clean     - stop servers (3000 + 8765), delete .next build and logs
	@echo   make build     - production build only
	@echo   make fixtures  - generate benchmark APK fixtures
	@echo   make install   - npm install only

setup: install fixtures build

install:
	npm install

fixtures:
	npm run fixtures

build:
	npm run build

stop:
	@$(FREEPORT) 3000
	@echo port 3000 cleared

ollama:
	@$(OLLAMAUP)

run: stop ollama
	npm start

dev: stop ollama
	npm run dev

restart: run

engine:
	@$(FREEPORT) 8765
	.venv\Scripts\python -m backend.static_engine.api

clean:
	@$(FREEPORT) 3000
	@$(FREEPORT) 8765
	@$(PS) "Remove-Item -Recurse -Force .next -EA SilentlyContinue; Remove-Item -Force *.log -EA SilentlyContinue; exit 0"
	@echo cleaned: servers stopped, .next and logs removed
