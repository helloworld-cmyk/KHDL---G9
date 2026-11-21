"""Team 7 backend: read-only FastAPI service over the harmonized traffic data and team artifacts."""
import sys

# The backend only reads the repository. Importing assets.* would otherwise create
# assets/__pycache__ outside backend/, so bytecode caching is disabled for the process.
sys.dont_write_bytecode = True
