PROJECT := projects/phishing-detector
BACKEND := $(PROJECT)/backend
VENV ?= $(BACKEND)/.venv
PYTHON := $(VENV)/bin/python

.PHONY: help install test train evaluate run-api run-frontend ci

help:
	@echo "Targets: install test train evaluate run-api run-frontend ci"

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

ci: test evaluate
