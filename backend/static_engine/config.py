"""Trusted operator configuration. APK contents never select a launcher."""
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / ".vulnscope/tools"


def limit(name, default, maximum):
    value = int(os.environ.get("VULNSCOPE_" + name, default))
    if not 1 <= value <= maximum:
        raise ValueError(f"Invalid limit: {name}")
    return value


@dataclass(frozen=True)
class Config:
    jobs: Path = field(default_factory=lambda: Path(os.getenv("VULNSCOPE_JOBS", ROOT / ".vulnscope/jobs")).resolve())
    apk_bytes: int = field(default_factory=lambda: limit("APK_MB", 64, 256) << 20)
    expanded: int = field(default_factory=lambda: limit("EXPANDED_MB", 384, 1024) << 20)
    output: int = field(default_factory=lambda: limit("OUTPUT_MB", 512, 2048) << 20)
    timeout: int = field(default_factory=lambda: limit("TIMEOUT", 180, 1200))
    heap: int = field(default_factory=lambda: limit("HEAP_MB", 768, 2048))
    source_bytes: int = field(default_factory=lambda: limit("SOURCE_KB", 1024, 2048) << 10)
    sources: int = field(default_factory=lambda: limit("SOURCES", 3000, 12000))
    entries: int = 30000


def native_path(path):
    """Use Windows extended paths for deep generated artifact trees."""
    resolved=Path(path).resolve()
    if os.name!="nt" or str(resolved).startswith(chr(92)*2+"?"+chr(92)):
        return resolved
    prefix=chr(92)*2+"?"+chr(92)
    value=str(resolved)
    return Path(prefix+"UNC"+chr(92)+value[2:]) if value.startswith(chr(92)*2) else Path(prefix+value)
