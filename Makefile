.PHONY: install run dev clean test

install:
	pip install -r requirements.txt

run:
	python run.py

dev:
	PAPERRADAR_DEBUG=1 python run.py

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	rm -rf data/*.db data/*.pdf

init-db:
	python -c "from paperradar.models import init_db; init_db(); print('DB initialized')"

scan:
	python -m paperradar.scripts.daily_scan

create-admin:
	@echo "Default admin: root / root1234"
	@echo "Change password via /admin page after login"
