.PHONY: test run validate build deploy local-invoke clean

test:
	python3 -m unittest discover -s tests -v

run:
	python3 local_server.py 8000

validate:
	sam validate --lint

build:
	sam build

deploy: build
	sam deploy --guided

local-invoke:
	sam local invoke TasksFunction --event events/create-task.json

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
