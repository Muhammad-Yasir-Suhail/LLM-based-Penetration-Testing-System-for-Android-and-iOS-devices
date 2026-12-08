# VulnScope local commands. See DEMO_GUIDE.md for Windows setup.

.PHONY: help setup install fixtures build run dev stop restart engine clean ollama

help:
	@echo VulnScope commands:
	@echo   make setup     - install deps, generate fixtures, build (run once / after pulling)
	@echo   make run       - start the production dashboard on localhost
	@echo   make dev       - start the development dashboard on localhost
	@echo   make stop      - show local stop instructions
	@echo   make ollama    - start the local Ollama service
	@echo   make engine    - start the Python static-analysis engine (port 8765)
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
	@echo Stop each service with Ctrl+C in the terminal that started it.

ollama:
	powershell -NoProfile -File scripts/start.ps1 ollama

run:
	node -e "require('@next/env').loadEnvConfig(process.cwd()); require('node:child_process').execFileSync('powershell', ['-NoProfile', '-File', 'scripts/ensure-ollama.ps1'], { stdio: 'inherit' })"
	powershell -NoProfile -File scripts/start.ps1 dashboard

dev:
	npm run dev -- --hostname 127.0.0.1

restart: run

engine:
	powershell -NoProfile -File scripts/start.ps1 static

clean:
	@echo Stop the local services before removing build output manually.
