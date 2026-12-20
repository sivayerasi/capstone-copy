# Used by "sam build" (infra/template.yaml, BuildMethod: makefile). SAM sets ARTIFACTS_DIR.
# Dependencies are downloaded for the Lambda platform (Linux, arm64, Python 3.13), not for this computer.
PIP_TARGET_FLAGS = --platform manylinux2014_aarch64 --implementation cp --python-version 3.13 --only-binary=:all: --upgrade

define package
	python3 -m pip install -r requirements.txt --target "$(ARTIFACTS_DIR)" $(PIP_TARGET_FLAGS) --quiet
	cp -R src/project_nutrition "$(ARTIFACTS_DIR)/project_nutrition"
	find "$(ARTIFACTS_DIR)" -name "__pycache__" -type d -prune -exec rm -rf {} +
endef

build-ApiFunction:
	$(package)

build-WorkerFunction:
	$(package)
