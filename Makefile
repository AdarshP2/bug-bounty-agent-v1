.PHONY: build-WorkScoutFunction build-FeedRefreshFunction

build-WorkScoutFunction:
	python -m pip install --disable-pip-version-check --target "$(ARTIFACTS_DIR)" ".[aws]"

build-FeedRefreshFunction:
	python -m pip install --disable-pip-version-check --target "$(ARTIFACTS_DIR)" ".[aws]"
