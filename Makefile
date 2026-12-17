PROJECT := projects/phishing-detector
BACKEND := $(PROJECT)/backend
AUDITOR := projects/password-auditor
LOG_PROJECT := projects/log-anomaly-dashboard
LOG_BACKEND := $(LOG_PROJECT)/backend
LOG_FRONTEND := $(LOG_PROJECT)/frontend
VENV ?= $(CURDIR)/$(BACKEND)/.venv
PYTHON := $(VENV)/bin/python
LOG_VENV ?= $(CURDIR)/$(LOG_BACKEND)/.venv
LOG_PYTHON := $(LOG_VENV)/bin/python
PLANNER := projects/ai-dynamic-planner
PLANNER_BACKEND := $(PLANNER)/backend
PLANNER_FRONTEND := $(PLANNER)/frontend
PLANNER_VENV ?= $(CURDIR)/$(PLANNER_BACKEND)/.venv
PLANNER_PYTHON := $(PLANNER_VENV)/bin/python
SEMWEB := projects/semantic-web-ia-sec
SEMWEB_VENV ?= $(CURDIR)/$(SEMWEB)/.venv
SEMWEB_PYTHON := $(SEMWEB_VENV)/bin/python

.PHONY: help install test train evaluate run-api run-frontend test-auditor run-auditor \
	log-install log-data log-train log-test log-lint log-api log-frontend log-build \
	planner-install planner-test planner-build planner-up planner-down \
	semweb-install semweb-test semweb-api ci

help:
	@echo "Phishing Detector: install test train evaluate run-api run-frontend"
	@echo "Password Auditor:  test-auditor run-auditor (requiere Node >= 20)"
	@echo "Log Anomaly:       log-install log-data log-train log-test log-lint log-api log-frontend log-build (Node 22.12+)"
	@echo "AI Dynamic Planner: planner-install planner-test planner-build planner-up planner-down"
	@echo "Semantic Web IA+Sec: semweb-install semweb-test semweb-api"

install:
	python3 -m venv $(VENV)
	$(PYTHON) -m pip install -r $(BACKEND)/requirements-dev.txt

test:
	cd $(BACKEND) && $(PYTHON) -m pytest tests -q

train:
	cd $(BACKEND) && $(PYTHON) data/download.py && $(PYTHON) ml/train.py

evaluate:
	cd $(BACKEND) && $(PYTHON) ml/evaluate.py

run-api:
	cd $(BACKEND) && $(PYTHON) -m uvicorn app.main:app --reload

run-frontend:
	cd $(PROJECT)/frontend && python3 -m http.server 5500

test-auditor:
	cd $(AUDITOR) && npm test

run-auditor:
	cd $(AUDITOR) && npm run serve

log-install:
	python3 -m venv $(LOG_VENV)
	$(LOG_PYTHON) -m pip install -r $(LOG_BACKEND)/requirements-dev.txt

log-data:
	cd $(LOG_BACKEND) && $(LOG_PYTHON) -m loggen

log-train:
	cd $(LOG_BACKEND) && $(LOG_PYTHON) -m ml.train

log-test:
	cd $(LOG_BACKEND) && $(LOG_PYTHON) -m pytest tests -q

log-lint:
	cd $(LOG_BACKEND) && $(LOG_PYTHON) -m ruff check loggen ml app tests

log-api:
	cd $(LOG_BACKEND) && $(LOG_PYTHON) -m uvicorn app.main:app --reload

log-frontend:
	cd $(LOG_FRONTEND) && npm install && npm run dev

log-build:
	cd $(LOG_FRONTEND) && npm install && npm run build

planner-install:
	python3 -m venv $(PLANNER_VENV)
	$(PLANNER_PYTHON) -m pip install -r $(PLANNER_BACKEND)/requirements-dev.txt

planner-test:
	cd $(PLANNER_BACKEND) && $(PLANNER_PYTHON) -m pytest -q

planner-build:
	cd $(PLANNER_FRONTEND) && npm ci && npm run build

planner-up:
	cd $(PLANNER) && docker compose up --build -d

planner-down:
	cd $(PLANNER) && docker compose down

semweb-install:
	python3 -m venv $(SEMWEB_VENV)
	$(SEMWEB_PYTHON) -m pip install -r $(SEMWEB)/requirements-dev.txt

semweb-test:
	cd $(SEMWEB) && $(SEMWEB_PYTHON) -m unittest discover -s tests -p 'test_*.py'

semweb-api:
	cd $(SEMWEB) && $(SEMWEB_PYTHON) -m uvicorn api.server:app --host 127.0.0.1 --port 8000

ci: test evaluate test-auditor log-test log-lint log-build planner-test planner-build semweb-test
