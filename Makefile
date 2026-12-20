.PHONY: build-WorkScoutFunction

build-WorkScoutFunction:
	python -m pip install --disable-pip-version-check --target "$(ARTIFACTS_DIR)" ".[aws]"
