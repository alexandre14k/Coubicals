import codecs
import os
import signal
import sys
import threading
import queue
from pathlib import Path
from PyQt6.QtCore import QObject,QTimer,pyqtSignal
class TerminalBackend(QObject):
    received=pyqtSignal(str)
    finished=pyqtSignal()
    failed=pyqtSignal(str)
    def __init__(self,folder,parent=None):
        super().__init__(parent)
        self.folder=Path(folder)
        self.fd=None
        self.pid=None
        self.process=None
        self.active=False
        self.windows_output=queue.Queue(maxsize=256)
        self.windows_reader_done=False
        self.decoder=codecs.getincrementaldecoder("utf-8")(
            errors="replace"
        )
        self.timer=QTimer(self)
        self.timer.setInterval(10 if sys.platform=="win32" else 25)
        from PyQt6.QtCore import Qt
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.poll)
    def start(self,rows,columns):
        try:
            if sys.platform == "win32":
                self.start_windows(rows,columns)
            else:
                self.start_posix(rows,columns)
        except (OSError,ImportError,RuntimeError) as error:
            self.failed.emit(str(error))
            self.close()
    def start_posix(self,rows,columns):
        import pty
        shell=os.environ.get("SHELL") or "/bin/sh"
        pid,fd=pty.fork()
        if pid == 0:
            try:
                os.chdir(self.folder)
                env=os.environ.copy()
                env["TERM"]= "xterm-256color"
                env["COLORTERM"]= "truecolor"
                if Path(shell).name in ("bash", "sh", "zsh"):
                    env["PS1"]= r"[\W]> "
                os.execvpe(shell,[shell, "-i"],env)
            except BaseException as error:
                os.write(2,(str(error) + "\n").encode())
                os._exit(127)
        self.pid=pid
        self.fd=fd
        os.set_blocking(fd,False)
        self.active=True
        self.resize(rows,columns)
        self.timer.start()
    def start_windows(self,rows,columns):
        from winpty import PtyProcess
        shell=os.environ.get("COMSPEC", "cmd.exe")
        self.process=PtyProcess.spawn(
            shell,
            cwd=str(self.folder),
            dimensions=(rows,columns),
        )
        self.active=True
        self.windows_reader_done=False
        threading.Thread(target=self.read_windows,daemon=True).start()
        self.timer.start()
    def read_windows(self):
        process=self.process
        try:
            while self.active:
                data=process.read(1024)
                if not data:
                    break
                if isinstance(data,bytes):
                    data=self.decoder.decode(data)
                while self.active:
                    try:
                        self.windows_output.put(data,timeout=0.1)
                        break
                    except queue.Full:
                        continue
        except (OSError,EOFError,RuntimeError,ValueError):
            pass
        finally:
            self.windows_reader_done=True
    def poll_windows(self):
        chunks=[]
        size=0
        while size < 8192:
            try:
                chunk=self.windows_output.get_nowait()
            except queue.Empty:
                break
            chunks.append(chunk)
            size += len(chunk)
        if chunks:
            self.received.emit("".join(chunks))
        if self.windows_reader_done and self.windows_output.empty():
            self.active=False
            self.timer.stop()
            self.finished.emit()
    def poll(self):
        if sys.platform == "win32":
            self.poll_windows()
            return
        if self.fd is None:
            return
        try:
            for _ in range(32):
                data=os.read(self.fd,65536)
                if not data:
                    self.ended()
                    return
                text=self.decoder.decode(data)
                if text:
                    self.received.emit(text)
        except BlockingIOError:
            return
        except OSError:
            self.ended()
    def write(self,text):
        if not self.active:
            return
        try:
            if self.process is not None:
                self.process.write(text)
            elif self.fd is not None:
                os.write(self.fd,text.encode("utf-8"))
        except (BlockingIOError,OSError,EOFError,RuntimeError):
            pass
    def resize(self,rows,columns):
        try:
            if self.process is not None:
                self.process.setwinsize(rows,columns)
            elif self.fd is not None:
                import fcntl
                import struct
                import termios
                fcntl.ioctl(
                    self.fd,
                    termios.TIOCSWINSZ,
                    struct.pack("HHHH",rows,columns,0,0),
                )
        except (OSError,RuntimeError):
            pass
    def ended(self):
        self.close()
        self.finished.emit()
    def close(self):
        self.active=False
        self.timer.stop()
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd=None
        if self.pid is not None:
            try:
                os.kill(self.pid,signal.SIGHUP)
            except (OSError,ProcessLookupError):
                pass
            try:
                os.waitpid(self.pid,os.WNOHANG)
            except (OSError,ChildProcessError):
                pass
            self.pid=None
        if self.process is not None:
            try:
                self.process.close()
            except (OSError,RuntimeError):
                pass
            self.process=None
