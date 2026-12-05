"""Member 3 module: emulator control plane, UI driver and scope filter.

Contract (from the FYP-1 work division): this package works only with
OS-level device interaction and emulator commands. It has NO dependency on
AST schemas (Member 1) or LLM inference (Member 2).
"""
from .adb import Adb, AdbError, SubprocessTransport
from .emulator import Emulator
from .ui import UiDriver, UiNode, parse_hierarchy
from .scope import ScopeFilter
from .vision import OcrLocator, OllamaVisionLocator, make_locator

__all__ = ["Adb", "AdbError", "SubprocessTransport", "Emulator", "UiDriver",
           "UiNode", "parse_hierarchy", "ScopeFilter", "OcrLocator",
           "OllamaVisionLocator", "make_locator"]