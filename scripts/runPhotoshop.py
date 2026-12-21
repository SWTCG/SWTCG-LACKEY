"""Runs the card image Photoshop scripts in the background.

The script is sent to the Photoshop that is already running, over Windows COM
automation, so Photoshop doesn't come to the front. If Photoshop isn't running,
Windows starts it first. Works from Windows Python and from WSL.

    python3 runPhotoshop.py export <folder>             # exportCardImages.jsx
    python3 runPhotoshop.py fix <folder> [--fixes FILE]  # fixCardImages.jsx, default imageFixes.txt
    python3 runPhotoshop.py text <folder>                # dumpCardText.jsx

Images go to scripts/CardExports/Lackey, scripts/CardExports/HighQuality and
scripts/CardExports/PDF.
Exit status is 1 if the report contains an ERROR.
"""
import argparse
import base64
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
JSX = {
    "export": "exportCardImages.jsx",
    "fix": "fixCardImages.jsx",
    "text": "dumpCardText.jsx",
}


def is_wsl():
    try:
        with open("/proc/version") as f:
            return "microsoft" in f.read().lower()
    except OSError:
        return False


def windows_path(path):
    path = os.path.abspath(path)
    if is_wsl():
        return subprocess.run(["wslpath", "-w", path], capture_output=True, text=True, check=True).stdout.strip()
    return path


def ps_quote(text):
    return "'" + text.replace("'", "''") + "'"


def run_jsx(jsx_path, args):
    """Runs a .jsx file in Photoshop and returns what the script's last line evaluates to."""
    command = (
        "$ErrorActionPreference = 'Stop';"
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8;"
        "$ps = New-Object -ComObject Photoshop.Application;"
        # 1 = never show the ExtendScript debugger
        f"$ps.DoJavaScriptFile({ps_quote(jsx_path)}, [object[]]@({', '.join(ps_quote(a) for a in args)}), 1)"
    )
    encoded = base64.b64encode(command.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True,
    )
    out = result.stdout.decode("utf-8", errors="replace").strip()
    err = result.stderr.decode("utf-8", errors="replace").strip()
    if result.returncode != 0:
        raise RuntimeError(err or out or f"powershell exited with {result.returncode}")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=sorted(JSX))
    parser.add_argument("folder", help="folder of PSDs")
    parser.add_argument("--fixes", default=os.path.join(SCRIPT_DIR, "imageFixes.txt"),
                        help="fixes file for 'fix' (default: imageFixes.txt next to this script)")
    opts = parser.parse_args()

    if not os.path.isdir(opts.folder):
        parser.error(f"not a folder: {opts.folder}")
    args = [windows_path(opts.folder)]
    if opts.mode == "fix":
        if not os.path.isfile(opts.fixes):
            parser.error(f"fixes file not found: {opts.fixes}")
        args.append(windows_path(opts.fixes))

    try:
        report = run_jsx(windows_path(os.path.join(SCRIPT_DIR, JSX[opts.mode])), args)
    except RuntimeError as e:
        print(f"Photoshop error: {e}")
        sys.exit(2)
    # The Windows console can't print curly quotes etc.; show them as \uXXXX instead.
    print(report.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1 if "ERROR" in report else 0)


if __name__ == "__main__":
    main()
