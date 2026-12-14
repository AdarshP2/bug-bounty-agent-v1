"""AWS Lambda entry point for the website and read-only API."""

from mangum import Mangum

from .web_app import app


handler = Mangum(app, lifespan="off")
