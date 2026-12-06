"""Ensures the main-engine directory is importable so `import member2...` works in tests."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
