"""Fault-injection engine for the Frida error-driven repair task.

Supports the Main Engine's **Intra-Reflection Repair Loop** (architecture Step 7): when
``frida-server`` throws an error, the fine-tuned model is given the failing script + the
error and must return a corrected script.

No public ``(broken Frida + error) -> (fixed Frida)`` dataset exists, so repair pairs are
**constructed by documented fault injection over real scripts** - the standard
mutation-based methodology used in automated program repair research. Each fault:
  * starts from a REAL, correct script (verified templates / licensed corpora),
  * applies one realistic, documented Frida fault, and
  * records the representative ``frida-server`` error class that fault produces.

The corrected target is the original real script. Error wording can vary by Frida
version; the FAULT CLASS is what the model learns to recognise. Pair every use with the
real-commit "gold" set (``frida_gold``) for validation.

stdlib only; operates on script strings - no device, no Frida install.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Optional

FRIDA_REPAIR_SYSTEM_PROMPT = (
    "You are the Main Engine's Frida repair assistant. A Frida hook failed when injected "
    "by frida-server. Given the failing script and the exact error it raised, output a "
    "corrected Frida JavaScript hook that resolves the error while preserving the hook's "
    "original intent. Output only the corrected script."
)

# Each fault: (id, description, error-class string, mutator). The mutator returns the
# broken code, or None when the fault does not apply to this script.
Fault = tuple[str, str, str, Callable[[str], Optional[str]]]


def _f_bracket(code: str) -> Optional[str]:
    i = code.rfind("}")
    return code[:i] + code[i + 1:] if i != -1 else None


def _f_deprecated_api(code: str) -> Optional[str]:
    # Re-introduce the Frida<17 removed Module.findExportByName(module, name).
    if "Module.getExportByName(" in code:
        return code.replace("Module.getExportByName(", "Module.findExportByName(null, ", 1)
    m = re.search(r"Process\.getModuleByName\(([^)]*)\)\.getExportByName\(([^)]*)\)", code)
    if m:
        return code[:m.start()] + f"Module.findExportByName({m.group(1)}, {m.group(2)})" + code[m.end():]
    return None


def _f_overload(code: str) -> Optional[str]:
    # Drop an explicit .overload('...') so the call is ambiguous.
    if ".overload(" in code:
        return re.sub(r"\.overload\((?:[^()]|\([^()]*\))*\)", "", code, count=1)
    return None


def _f_classname(code: str) -> Optional[str]:
    # Corrupt a Java.use("...") class name so the class is not found.
    m = re.search(r"""Java\.use\((['"])([\w$.]+)\1\)""", code)
    if m:
        broken = m.group(2) + "X"
        _f_classname.last = broken  # type: ignore[attr-defined]
        return code[:m.start()] + f'Java.use("{broken}")' + code[m.end():]
    return None


def _f_drop_perform(code: str) -> Optional[str]:
    # Remove the Java.perform(function(){ ... }); wrapper, leaving Java.use at top level.
    m = re.search(r"Java\.perform\(\s*function\s*\(\s*\)\s*\{", code)
    if not m:
        return None
    body_start = m.end()
    tail = code.rfind("});")
    if tail <= body_start:
        return None
    return (code[:m.start()] + code[body_start:tail]).strip()


FAULTS: list[Fault] = [
    ("missing_java_perform",
     "Java.use called outside Java.perform(), so the VM is not attached on this thread.",
     "Error: Java API not available (the hook must run inside Java.perform())",
     _f_drop_perform),
    ("ambiguous_overload",
     "An overloaded method is hooked without .overload(<signature>).",
     "Error: hook(): has more than one overload, use .overload(<signature>) to choose from",
     _f_overload),
    ("class_not_found",
     "Java.use targets a class name that does not exist in the loaded app.",
     'Error: java.lang.ClassNotFoundException: Didn\'t find class on the classpath',
     _f_classname),
    ("removed_api_find_export",
     "Uses Module.findExportByName, removed as a static API in Frida 17.",
     "TypeError: Module.findExportByName is not a function",
     _f_deprecated_api),
    ("syntax_unbalanced_brace",
     "A closing brace is missing, so the script fails to parse.",
     "SyntaxError: unexpected end of input",
     _f_bracket),
]


def repair_examples_for_script(script_id: str, code: str, source: str,
                               faults: list[Fault] = FAULTS) -> list[dict[str, Any]]:
    """Produce one repair example per fault that applies to this real script."""
    out: list[dict[str, Any]] = []
    for fault_id, desc, error, mutator in faults:
        broken = mutator(code)
        if not broken or broken.strip() == code.strip():
            continue
        err = error
        if fault_id == "class_not_found":
            err = f'Error: java.lang.ClassNotFoundException: Didn\'t find class "{getattr(_f_classname, "last", "?")}"'
        user = (
            "A Frida hook failed when frida-server injected it. Here is the error and the "
            f"script. Return the corrected script.\n\nError:\n```\n{err}\n```\n\n"
            f"Script:\n```javascript\n{broken}\n```"
        )
        assistant = f"Corrected hook ({desc}):\n\n```javascript\n{code.strip()}\n```"
        out.append({
            "task": "frida_repair",
            "fault_class": fault_id,
            "source": source,
            "source_script": script_id,
            "method": "fault_injection",
            "input": {"error": err, "broken_script": broken.strip(), "fault_class": fault_id},
            "output": {"fixed_script": code.strip(), "fault_class": fault_id},
            "messages": [
                {"role": "system", "content": FRIDA_REPAIR_SYSTEM_PROMPT},
                {"role": "user", "content": user},
                {"role": "assistant", "content": assistant},
            ],
        })
    return out


def build_repair_examples(scripts: list[dict[str, str]]) -> list[dict[str, Any]]:
    """scripts: [{id, code, source}] -> repair examples across all applicable faults."""
    out: list[dict[str, Any]] = []
    for s in scripts:
        out.extend(repair_examples_for_script(s["id"], s["code"], s.get("source", "unknown")))
    return out
