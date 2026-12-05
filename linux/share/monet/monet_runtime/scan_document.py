"""Device-reported scan sources and bounded feeder documents.

Page counts are explicit, including each side of a duplex sheet. A short feed,
jam or cancellation never silently publishes a partial document.
"""
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
import warnings

try:
    from .control_jobs import Problem, command
except ImportError:
    from control_jobs import Problem, command

MAX_PAGES = 50
MAX_PAGE_BYTES = 256 * 1024 * 1024
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024 * 1024
MAX_PIXELS = 30_000_000


def source_options(text):
    match = re.search(r"^\s*--source ([^\r\n]+?) \[([^\r\n]*)\]\s*$", text, re.MULTILINE)
    if not match or match[2] == "inactive":
        return [], ""
    values = match[1].split("|")
    if len(values) > 64 or any(not value or len(value) > 160 or any(ord(c) < 32 for c in value) for value in values):
        raise Problem("This scanner's source options could not be read.")
    sources = [dict(value=value, feeder=bool(re.search(r"\badf\b|feeder", value, re.I))) for value in values]
    return sources, match[2] if match[2] in values else values[0]


def capabilities(device, source="", run=command):
    text = run("scanimage", "--device-name=" + device, "--all-options", timeout=20)
    sources, default = source_options(text)
    if source:
        if source not in [row["value"] for row in sources]:
            raise Problem("The scanner's sources changed. Read its options again.")
        text = run("scanimage", "--device-name=" + device, "--source=" + source, "--all-options", timeout=20)
    else:
        source = default
        if source:
            text = run("scanimage", "--device-name=" + device, "--source=" + source, "--all-options", timeout=20)
    duplex = bool(re.search(r"^\s*--duplex\[=\(yes\|no\)\] \[(?:yes|no)\]\s*$", text, re.MULTILINE))
    return dict(ok=True, sources=sources, source=source, duplex=duplex,
                feeder=next((row["feeder"] for row in sources if row["value"] == source), False))


def prepare(device, destination, dpi, source, duplex, pages):
    try:
        from .printer_controls import prepare_scan
    except ImportError:
        from printer_controls import prepare_scan
    request = prepare_scan(device, destination, dpi, formats=(".png", ".pdf"))
    if not re.fullmatch(r"[1-9][0-9]?", pages) or not 1 <= int(pages) <= MAX_PAGES:
        raise Problem("Choose between 1 and 50 pages, counting both sides for duplex scans.")
    if duplex not in ("on", "off"):
        raise Problem("Choose single-sided or duplex scanning.")
    options = capabilities(device, source)
    if int(pages) > 1 and not options["feeder"]:
        raise Problem("Multiple pages require a document feeder. Choose one of the scanner's feeder sources.")
    if duplex == "on" and not options["duplex"]:
        raise Problem("This source does not report a separate duplex control. Choose a duplex source if available.")
    if Path(destination).suffix.lower() == ".png" and int(pages) != 1:
        raise Problem("Choose PDF to save more than one page.")
    return dict(request, operation="document", source=options["source"], duplex=duplex == "on", pages=int(pages))


def png_size(path):
    from PIL import Image
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path, formats=["PNG"]) as image:
                size = image.size
                if size[0] * size[1] > MAX_PIXELS:
                    raise Problem("A page is too large to process. Choose 150 dpi or a smaller scan area.")
                image.verify()
            # PNG chunk checksums alone do not validate compressed pixel data.
            # Reopen after verify (also works with an already-open descriptor).
            with Image.open(path, formats=["PNG"]) as image:
                image.load()
        return size
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise Problem("The scanner did not return a valid PNG image. No scan was saved.") from None


def pdf(pages, fd, dpi, jobs):
    # Qt is already shipped with Settings. Encode one image at a time instead of
    # keeping a feeder's entire set of decoded pages in memory.
    from PySide6.QtCore import QFile, QIODevice, QMarginsF, QRectF, QSizeF
    from PySide6.QtGui import QImage, QPageSize, QPainter, QPdfWriter
    stream = QFile()
    if not stream.open(fd, QIODevice.WriteOnly):
        raise Problem("Could not write the PDF.")
    writer = QPdfWriter(stream)
    writer.setResolution(int(dpi))
    writer.setCreator("Monet Scanner")
    writer.setTitle("Scanned document")
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    painter = QPainter()
    try:
        for index, path in enumerate(pages):
            jobs.check_cancel()
            width, height = png_size(path)
            size = QPageSize(QSizeF(width * 25.4 / int(dpi), height * 25.4 / int(dpi)), QPageSize.Millimeter)
            if not writer.setPageSize(size):
                raise Problem("The scanner returned an unsupported page size.")
            if index == 0:
                if not painter.begin(writer):
                    raise Problem("Could not start the PDF.")
            elif not writer.newPage():
                raise Problem("Could not add a page to the PDF.")
            image = QImage(str(path))
            if image.isNull():
                raise Problem("A scanned page could not be decoded.")
            painter.drawImage(QRectF(0, 0, writer.width(), writer.height()), image)
            del image
            if stream.error() != QFile.NoError or os.fstat(fd).st_size > MAX_DOCUMENT_BYTES:
                raise Problem("The PDF exceeded its size limit or the destination is full.")
    finally:
        if painter.isActive():
            painter.end()
        del writer
        flushed = stream.flush()
        error = stream.error()
        stream.close()
    if not flushed or error != QFile.NoError or os.fstat(fd).st_size > MAX_DOCUMENT_BYTES:
        raise Problem("The PDF could not be saved completely. Check free space and try again.")


def stop(proc):
    if proc is None or proc.poll() is not None:
        return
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


def scan(request, jobs):
    path = Path(request["destination"])
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    info = os.fstat(directory)
    if [info.st_dev, info.st_ino] != request["parentIdentity"]:
        os.close(directory)
        raise Problem("The destination changed. Choose the file again.")
    temporary = ".monet-scan-" + request["id"] + path.suffix.lower()
    proc = None
    try:
        with tempfile.TemporaryDirectory(prefix=".monet-scan-pages-", dir=jobs.root) as folder:
            folder = Path(folder)
            jobs.update(state="running", message="Preparing scanner…", pages=0, total=request["pages"],
                        staging=str(path.parent / temporary), stagingDirectory=str(folder))
            # Recheck source capability in the worker after the review/start gap.
            options = capabilities(request["device"], request["source"])
            if (request["pages"] > 1 and not options["feeder"]) or (request["duplex"] and not options["duplex"]):
                raise Problem("The scanner options changed. Read its options again.")
            args = ["scanimage", "--device-name=" + request["device"], "--format=png",
                    "--batch=page-%03d.png", "--batch-count=" + str(request["pages"])]
            if request["source"]:
                args.append("--source=" + request["source"])
            if options["duplex"]:
                args.append("--duplex=" + ("yes" if request["duplex"] else "no"))
            args.append("--resolution=" + request["dpi"])
            with tempfile.TemporaryFile() as errors:
                jobs.check_cancel()
                proc = subprocess.Popen(args, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=errors, start_new_session=True)
                deadline = time.monotonic() + min(1800, 120 * request["pages"])
                previous = -1
                def check_limits():
                    sizes = [item.stat().st_size for item in folder.glob("page-*.png")]
                    if (time.monotonic() > deadline or len(sizes) > request["pages"] or
                            any(size > MAX_PAGE_BYTES for size in sizes) or sum(sizes) > MAX_DOCUMENT_BYTES or
                            os.fstat(errors.fileno()).st_size > 1024 * 1024):
                        raise Problem("The scan exceeded its time or size limit. Choose fewer pages or 150 dpi.")
                    return len(sizes)
                try:
                    while proc.poll() is None:
                        jobs.check_cancel()
                        count = check_limits()
                        if count != previous:
                            previous = count
                            jobs.update(state="running", message=f"Scanning page {max(1, count)} of {request['pages']}…",
                                        pages=max(0, count - 1), total=request["pages"], staging=str(path.parent / temporary),
                                        stagingDirectory=str(folder))
                        time.sleep(0.1)
                    check_limits()
                    if proc.returncode:
                        errors.seek(0)
                        reason = errors.read(400).decode("utf-8", errors="replace").strip()
                        raise Problem("The feeder stopped or a page failed. No document was saved. Check the paper and page count. " + reason)
                finally:
                    stop(proc)
            pages = [folder / f"page-{index:03d}.png" for index in range(1, request["pages"] + 1)]
            for page in pages:
                if not page.is_file():
                    raise Problem("Fewer pages arrived than requested. No document was saved. Check the page count.")
                png_size(page)
            jobs.check_cancel()
            jobs.update(state="running", message="Saving document…", pages=len(pages), total=len(pages),
                        staging=str(path.parent / temporary), stagingDirectory=str(folder))
            fd = os.open(temporary, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
            with os.fdopen(fd, "w+b") as output:
                if path.suffix.lower() == ".pdf":
                    pdf(pages, fd, request["dpi"], jobs)
                else:
                    with pages[0].open("rb") as source:
                        while chunk := source.read(1024 * 1024):
                            jobs.check_cancel(); output.write(chunk)
                    output.flush()
                jobs.check_cancel()
                os.fsync(fd)
                os.link(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
                os.fsync(directory)
        return dict(message=f"Saved {len(pages)} pages: {path}", path=str(path), pages=len(pages))
    finally:
        stop(proc)
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass
        finally:
            os.close(directory)
