"""CUPS queues and SANE scanning with bounded, atomic output."""
import getpass
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

try:
    from .control_jobs import Jobs, Problem, command, unhex
except ImportError:
    from control_jobs import Jobs, Problem, command, unhex

NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,126}")
JOB = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,126}-[1-9][0-9]*")


def inventory(run=command):
    try:
        states = run("lpstat", "-p")
    except Problem as exc:
        if str(exc).strip() != "lpstat: No destinations added.":
            raise
        states = ""
    try:
        default = run("lpstat", "-d").strip().split(": ", 1)[-1]
    except Problem:
        default = ""
    printers = []
    for line in states.splitlines():
        match = re.match(r"printer (\S+) (.+)", line)
        if match:
            printers.append({"name": match[1], "detail": match[2], "default": match[1] == default})
    jobs = []
    for line in run("lpstat", "-W", "not-completed", "-o").splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and JOB.fullmatch(parts[0]):
            jobs.append(dict(id=parts[0], owner=parts[1], detail=parts[3], mine=parts[1] == getpass.getuser()))
    return {"ok": True, "printers": printers, "jobs": jobs}


def discovered():
    # Exit 1 means no matching service, not a broken discovery service.
    try:
        result = subprocess.run(["ippfind", "-T", "4", "--print"], capture_output=True,
                                text=True, stdin=subprocess.DEVNULL, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        raise Problem("Printer discovery is unavailable. You can enter an IPP address instead.") from None
    if result.returncode not in (0, 1) or result.stderr.strip():
        raise Problem("Printer discovery failed. Check the network or enter an IPP address.")
    devices = []
    for line in dict.fromkeys(result.stdout.splitlines()):
        try:
            address(line)
            devices.append(line)
        except Problem:
            continue
    return {"ok": True, "devices": devices[:80], "message": "" if devices else "No IPP printers found. Turn the printer on and connect it to this network."}


def address(uri):
    parsed = urlsplit(uri)
    if parsed.scheme not in ("ipp", "ipps") or not parsed.hostname or parsed.username or parsed.password or any(c.isspace() for c in uri):
        raise Problem("Enter an ipp:// or ipps:// printer address without a username or password.")


def add(name, uri, run=command):
    if not NAME.fullmatch(name):
        raise Problem("Use letters, numbers, dashes or underscores for the printer name.")
    address(uri)
    if any(row["name"].casefold() == name.casefold() for row in inventory(run)["printers"]):
        raise Problem("That printer name already exists. Choose a different name.")
    run("lpadmin", "-p", name, "-E", "-v", uri, "-m", "everywhere", "-o", "printer-is-shared=false", timeout=25)
    result = inventory(run)
    if not any(row["name"] == name for row in result["printers"]):
        raise Problem("Printer setup could not be confirmed. Refresh before trying again.")
    return dict(result, message="Printer added.")


def printer_action(action, name, run=command):
    if not NAME.fullmatch(name) or not any(row["name"] == name for row in inventory(run)["printers"]):
        raise Problem("Select an installed printer.")
    if action == "default":
        run("lpoptions", "-d", name)
        result = inventory(run)
        if not any(row["name"] == name and row["default"] for row in result["printers"]):
            raise Problem("The default printer change could not be confirmed.")
        return dict(result, message="Default printer saved.")
    with tempfile.TemporaryDirectory(prefix="monet-test-page-") as folder:
        page = Path(folder) / "test.ps"
        page.write_text("%!PS-Adobe-3.0\n%%Pages: 1\n/Helvetica findfont 24 scalefont setfont\n72 720 moveto (Monet - Printer test) show\n/Helvetica findfont 12 scalefont setfont\n72 680 moveto (Your printer received this page from Monet Settings.) show\n0.2 0.55 0.48 setrgbcolor 72 590 420 40 rectfill\n0 setgray 72 540 moveto (ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789) show\nshowpage\n%%EOF\n")
        response = run("lp", "-d", name, "-t", "Monet test page", str(page), timeout=20)
    match = re.search(r"request id is (\S+)", response)
    if not match:
        raise Problem("The print request could not be confirmed. Check the queue before trying again.")
    return dict(inventory(run), message="Test page queued: " + match[1] + ". Check the printer for the result.")


def cancel_job(identifier, run=command):
    if not JOB.fullmatch(identifier) or not any(row["id"] == identifier and row["mine"] for row in inventory(run)["jobs"]):
        raise Problem("This job is no longer in your queue. Refresh to check it.")
    run("cancel", identifier)
    result = inventory(run)
    if any(row["id"] == identifier for row in result["jobs"]):
        raise Problem("Cancellation is still pending. Refresh the queue.")
    return dict(result, message="Print job cancelled.")


def scanners(run=command):
    text = run("scanimage", "--formatted-device-list=%d\t%v %m\t%t%n", timeout=20)
    devices = []
    for line in text.splitlines():
        row = line.split("\t")
        if len(row) == 3 and not row[0].startswith("v4l:"):
            devices.append(dict(id=row[0], name=row[1].strip(), kind=row[2]))
    return {"ok": True, "devices": devices[:80], "message": "" if devices else "No scanners found. Connect and turn on your scanner, then refresh."}


def prepare_scan(device, destination, dpi, formats=(".png",)):
    if dpi not in ("150", "300"):
        raise Problem("Choose 150 or 300 dpi.")
    if not any(row["id"] == device for row in scanners()["devices"]):
        raise Problem("The scanner is no longer available. Refresh the device list.")
    path = Path(destination)
    if not path.is_absolute() or path.suffix.lower() not in formats:
        raise Problem("Choose a " + " or ".join(value[1:].upper() for value in formats) + " file to save the scan.")
    parent = path.parent.resolve(strict=True)
    path = parent / path.name
    if os.path.lexists(path):
        raise Problem("That file already exists. Choose another name; scans never replace existing files.")
    if shutil.disk_usage(parent).free < 128 * 1024 * 1024:
        raise Problem("Free at least 128 MB before scanning.")
    info = parent.stat()
    return dict(device=device, destination=str(path), dpi=dpi, parentIdentity=[info.st_dev, info.st_ino])


def scan(request, jobs):
    path = Path(request["destination"])
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    info = os.fstat(directory)
    if [info.st_dev, info.st_ino] != request["parentIdentity"]:
        os.close(directory)
        raise Problem("The destination changed. Choose the file again.")
    temporary = ".monet-scan-" + str(os.getpid()) + ".png"
    proc = None
    try:
        fd = os.open(temporary, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        with os.fdopen(fd, "w+b") as output, tempfile.TemporaryFile() as errors:
            jobs.check_cancel()
            jobs.update(state="running", message="Scanning one page…", staging=str(path.parent / temporary))
            proc = subprocess.Popen(["scanimage", "--device-name=" + request["device"], "--format=png",
                                     "--resolution=" + request["dpi"]], stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=errors, start_new_session=True)
            deadline = time.monotonic() + 120

            def check_limits():
                if time.monotonic() > deadline or os.fstat(fd).st_size > 256 * 1024 * 1024 or os.fstat(errors.fileno()).st_size > 1024 * 1024:
                    raise Problem("The scan exceeded its time or size limit. Try 150 dpi or a smaller page.")

            while proc.poll() is None:
                jobs.check_cancel()
                check_limits()
                time.sleep(0.1)
            # A fast backend can finish before the first poll, or write its last
            # chunk just before exiting. It still has to respect both limits.
            check_limits()
            if proc.returncode:
                errors.seek(0)
                raise Problem(errors.read(600).decode("utf-8", errors="replace") or "The scanner could not complete the page.")
            try:
                from .scan_document import png_size
            except ImportError:
                from scan_document import png_size
            with os.fdopen(os.dup(fd), "rb") as image_file:
                png_size(image_file)
            jobs.check_cancel()
            os.fsync(fd)
            os.link(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
            os.fsync(directory)
        return {"message": "Scan saved: " + str(path), "path": str(path)}
    finally:
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass
        finally:
            os.close(directory)


def dispatch(args):
    try:
        if not args:
            return inventory()
        if args == ["discover"]:
            return discovered()
        if len(args) == 3 and args[0] == "add":
            return add(unhex(args[1]), unhex(args[2]))
        if len(args) == 2 and args[0] in ("default", "test"):
            return printer_action(args[0], unhex(args[1]))
        if len(args) == 2 and args[0] == "cancel":
            return cancel_job(unhex(args[1]))
        if args == ["scanners"]:
            return scanners()
        if args == ["scan-status"]:
            return Jobs("scan").status()
        if args == ["scan-cancel"]:
            return Jobs("scan").cancel()
        if len(args) == 4 and args[0] == "scan":
            return Jobs("scan").start(prepare_scan(unhex(args[1]), unhex(args[2]), args[3]))
        if args and args[0] in ("scan-options", "scan-document"):
            try:
                from . import scan_document
            except ImportError:
                import scan_document
            if len(args) in (2, 3) and args[0] == "scan-options":
                return scan_document.capabilities(unhex(args[1]), unhex(args[2]) if len(args) == 3 else "")
            if len(args) == 7 and args[0] == "scan-document":
                return Jobs("scan").start(scan_document.prepare(unhex(args[1]), unhex(args[2]), args[3],
                    "" if args[4] == "default" else unhex(args[4]), args[5], args[6]))
        raise Problem("Unknown printer or scanner action.")
    except (Problem, OSError, ValueError) as exc:
        return {"ok": False, "message": str(exc)[:600]}
