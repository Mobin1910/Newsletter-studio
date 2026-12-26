"""PyInstaller entry point (also serves --print-worker and --self-test)."""
import multiprocessing
import sys

from app.main import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
