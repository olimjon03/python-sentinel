"""Export the synthetic dashboard as static files without starting Sentinel."""
import argparse
from pathlib import Path
import re

from .dashboard import DEMO_HISTORY_PATH, PAGE, SCRIPT_PATH


def export_demo(directory: Path) -> None:
    """Create a new demo directory; never replace an existing file or directory."""
    page = (
        PAGE.replace("<body>", "<body data-static-demo>")
        .replace("<head>", """<head><meta http-equiv="Content-Security-Policy"
content="default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'none'">""")
        .replace("Python Sentinel · History", "Python Sentinel · Static demo")
        .replace('href="/" aria-current="page">History', 'href="./" aria-current="page">Demo')
        .replace("A local tool for checks you choose to run.", "An offline sample of the monitoring dashboard.")
        .replace("<h1>Check history</h1>", "<h1>Outage and recovery demo</h1>")
        .replace("Review results saved on this computer. This page does not make network requests to monitored sites.",
                 "Synthetic sample only. No live checks are performed and no saved history is loaded.")
        .replace("Saved checks</span>", "Sample checks</span>")
        .replace("Loading local history", "Loading sample results")
        .replace("Local history only · read-only · no background monitoring", "Synthetic data only · no background monitoring")
        .replace('src="/dashboard.js"', 'src="./dashboard.js"')
    )
    page = re.sub(r'<div class="actions">.*?</div>', "", page, count=1)
    files = {
        "index.html": page.encode("utf-8"),
        "dashboard.js": SCRIPT_PATH.read_bytes(),
        "demo-history.mjs": DEMO_HISTORY_PATH.read_bytes(),
    }
    directory.mkdir()
    for name, content in files.items():
        (directory / name).write_bytes(content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory to create")
    args = parser.parse_args()
    try:
        export_demo(args.directory)
    except FileExistsError:
        parser.error("output directory already exists; choose a new directory")
    except OSError as error:
        parser.error(f"unable to export demo ({error.strerror})")


if __name__ == "__main__":
    main()
