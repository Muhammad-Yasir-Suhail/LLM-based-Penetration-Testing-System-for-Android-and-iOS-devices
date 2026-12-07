"""Generate an isolated synthetic static report through the real extractor for CI."""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from backend.static_engine.config import Config
from backend.static_engine.pipeline import extract
from backend.static_engine.schema_exporter import save


def main():
    config = Config()
    with TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "apktool").mkdir()
        (work / "jadx").mkdir()
        (work / "apktool/AndroidManifest.xml").write_text(
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android" '
            'package="demo.ci" android:versionCode="1" android:versionName="1.0">'
            '<uses-sdk android:minSdkVersion="23" android:targetSdkVersion="32"/>'
            '<application android:usesCleartextTraffic="true" android:allowBackup="false"/>'
            '</manifest>', encoding="utf-8",
        )
        job = config.jobs / uuid4().hex
        job.mkdir(parents=True)
        tools = {name: dict(status="unavailable", version=None, exit_code=None)
                 for name in ("jadx", "apktool")}
        save(extract(work, "a" * 64, tools, config), job / "app_schema.json")
    print(job)


if __name__ == "__main__":
    main()
