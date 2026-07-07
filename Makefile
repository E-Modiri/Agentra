.PHONY: install playground server test generate-traces grade

install:
	pip install -r requirements.txt

playground:
	python

server:
	python server.py

test:
	python -m pytest tests/test_security_pipeline.py

generate-traces:
	python tests/eval/generate_traces.py

grade:
	python tests/eval/grade.py
