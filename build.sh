#!/bin/sh
# Makes the kit's own Python environment, .venv, for the plan check: pymupdf reads the drawing's lines, Pillow draws the picture.
# Run by `ask-kit kit install` (the [[build]] step); run it by hand after `ask-kit kit link`.
set -e
cd "$(dirname "$0")"
if command -v uv >/dev/null 2>&1; then
  uv venv --quiet --python ">=3.11" .venv
  uv pip install --quiet --python .venv/bin/python -r requirements.txt
else
  python3 -m venv .venv
  .venv/bin/pip install --quiet -r requirements.txt
fi
.venv/bin/python -c "import pymupdf, PIL, tomllib; print('plan check ready:', pymupdf.__doc__.split()[1], 'Pillow', PIL.__version__)"
