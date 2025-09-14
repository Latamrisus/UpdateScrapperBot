#!/bin/bash
set -e

cd scrapper_service/
poetry run alembic upgrade head

poetry run python main.py