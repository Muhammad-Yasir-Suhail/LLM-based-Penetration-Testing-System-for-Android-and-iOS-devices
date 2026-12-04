"""A tiny fake Android device behind the adb transport, for unit tests."""
from emulator_driver.adb import Result


def node(cls, text="", rid="", pkg="com.bank.app", clickable=False, password=False,
         bounds=(0, 0, 100, 100), desc=""):
    l, t, r, b = bounds
    return (f'<node class="{cls}" text="{text}" resource-id="{rid}" package="{pkg}" '
            f'content-desc="{desc}" clickable="{str(clickable).lower()}" enabled="true" '
            f'focusable="true" password="{str(password).lower()}" scrollable="false" '
            f'bounds="[{l},{t}][{r},{b}]"/>')


def screen_xml(nodes):
    return ('<?xml version="1.0" encoding="UTF-8"?><hierarchy rotation="0">'
            + "".join(nodes) + "</hierarchy>")


class FakeDevice:
    """screens: name -> list of node xml; links: (screen, (x,y)) -> next screen."""

    def __init__(self, screens, links, start):
        self.screens, self.links = screens, links
        self.stack = [start]
        self.log = []          # every adb command received
        self.typed = []
        self.boot_after = 0
        self.install_ok = True
        self.launch_to = None       # screen shown after `monkey` launch
        self.swallow_back = set()   # screens whose first Back only closes the keyboard
        self._pending = set()

    @property
    def current(self):
        return self.stack[-1]

    def __call__(self, args, timeout):
        a = list(args)
        if a[:2] == ["-s", "emulator-5554"]:
            a = a[2:]
        self.log.append(a)
        ok = lambda s="": Result(0, s.encode(), b"")
        if a[:3] == ["shell", "monkey", "-p"] and self.launch_to:
            self.stack = [self.launch_to]
            return ok("Events injected: 1\n")
        if a[:1] == ["get-state"]:
            return ok("device\n")
        if a[:1] == ["devices"]:
            return ok("List of devices attached\nemulator-5554\tdevice\n")
        if a[:3] == ["shell", "getprop", "sys.boot_completed"]:
            self.boot_after -= 1
            return ok("1\n" if self.boot_after < 0 else "")
        if a[:1] == ["install"]:
            return ok("Performing Streamed Install\nSuccess\n" if self.install_ok else "Failure [INSTALL_FAILED]\n")
        if a[:3] == ["exec-out", "uiautomator", "dump"]:
            return ok("UI hierarchy dumped to: /dev/tty\n" + screen_xml(self.screens[self.current]))
        if a[:3] == ["shell", "input", "tap"]:
            x, y = int(a[3]), int(a[4])
            nxt = self.links.get((self.current, self._hit(x, y)))
            if nxt:
                if nxt.startswith("~"):          # activity that finish()es itself
                    nxt = nxt[1:]
                    self.stack.pop()
                self.stack.append(nxt)
                if nxt in self.swallow_back:
                    self._pending.add(nxt)
            return ok()
        if a[:3] == ["shell", "input", "keyevent"] and a[3] == "KEYCODE_BACK":
            if self.current in self._pending:
                self._pending.discard(self.current)
                return ok()
            if len(self.stack) > 1:
                self.stack.pop()
            return ok()
        if a[:3] == ["shell", "input", "text"]:
            self.typed.append(a[3])
            return ok()
        if a[:3] == ["emu", "avd", "snapshot"]:
            return ok("OK\n")
        return ok()

    def _hit(self, x, y):
        import re
        best = None
        for n in self.screens[self.current]:
            m = re.search(r'resource-id="([^"]*)".*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
            rid, l, t, r, b = m.group(1), *map(int, m.groups()[1:])
            if l <= x <= r and t <= y <= b and 'clickable="true"' in n:
                best = rid
        return best