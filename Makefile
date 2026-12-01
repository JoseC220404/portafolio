PROJECT := projects/phishing-detector
BACKEND := $(PROJECT)/backend
AUDITOR := projects/password-auditor
VENV ?= $(BACKEND)/.venv
PYTHON := $(VENV)/bin/python

.PHONY: help install test train evaluate run-api run-frontend test-auditor run-auditor ci

help:
	@echo "Phishing Detector: install test train evaluate run-api run-frontend"
	@echo "Password Auditor:  test-auditor run-auditor (requiere Node >= 20)"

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

ci: test evaluate test-auditor
