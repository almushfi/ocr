import os
import queue
import re
import subprocess
import threading
import time
import zipfile
from pathlib import Path


class SubprocessRunner:
    """Runs fixed argument lists without a shell and supports cooperative cancellation."""
    def run(self, args: list[str], cwd: Path, on_line, cancelled, heartbeat) -> int:
        process = subprocess.Popen(args, cwd=cwd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUNBUFFERED":"1"})
        lines=queue.Queue()
        def read():
            for line in process.stdout: lines.put(line.rstrip())
        threading.Thread(target=read,daemon=True).start()
        while process.poll() is None:
            try:
                while True:on_line(lines.get_nowait())
            except queue.Empty:pass
            heartbeat()
            if cancelled():
                process.terminate()
                try:process.wait(10)
                except subprocess.TimeoutExpired:process.kill()
                return 130
            time.sleep(.25)
        while not lines.empty():on_line(lines.get_nowait())
        return process.returncode


def safe_extract(archive_path: Path, destination: Path):
    destination.mkdir(parents=True,exist_ok=True); root=destination.resolve()
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            target=(destination/member.filename).resolve()
            if not target.is_relative_to(root):raise ValueError("dataset archive contains an unsafe path")
        archive.extractall(destination)


def parse_metrics(line: str):
    result={}
    epoch=re.search(r"epoch[:= ]+\[?(\d+)(?:/\d+)?",line,re.I)
    loss=re.search(r"(?:loss|avg_loss)[:= ]+([0-9.eE+-]+)",line,re.I)
    accuracy=re.search(r"(?:acc|accuracy)[:= ]+([0-9.eE+-]+)",line,re.I)
    if epoch:result["epoch"]=int(epoch.group(1))
    if loss:
        try:result["loss"]=float(loss.group(1))
        except ValueError:pass
    if accuracy:
        try:result["accuracy"]=float(accuracy.group(1))
        except ValueError:pass
    return result
