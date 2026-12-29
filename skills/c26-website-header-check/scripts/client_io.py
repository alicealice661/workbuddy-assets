"""Independently authored shared IO utilities. No third-party client code."""
import contextlib, html, os, re, tempfile, time
from pathlib import Path

class DigestError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

def fail(code, message):
    raise DigestError(code, message)

def bounded_read(path, maximum):
    if path.is_symlink() or not path.is_file():
        fail('state_error', '本地状态文件不是普通文件。')
    with path.open('rb') as handle:
        raw = handle.read(maximum+1)
    if len(raw) > maximum:
        fail('state_error', '本地状态文件过大。')
    return raw

def atomic_replace(path, raw):
    if path.is_symlink():
        fail('state_error', '不写入符号链接状态文件。')
    fd, temp = tempfile.mkstemp(prefix='.digest-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

@contextlib.contextmanager
def exclusive_lock(path, wait_seconds=35):
    if path.is_symlink():
        fail('state_error', '不锁定符号链接。')
    flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags, 0o600)
    handle = os.fdopen(fd, 'r+b', buffering=0)
    acquired = False
    try:
        if os.fstat(handle.fileno()).st_size == 0:
            handle.write(b'0')
        deadline = time.monotonic()+wait_seconds
        while not acquired:
            try:
                if os.name == 'nt':
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except OSError:
                if time.monotonic() >= deadline:
                    fail('busy', '本用户另一检索仍在运行，请稍后重试。')
                time.sleep(0.1)
        yield
    finally:
        if acquired:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()

def markdown_text(text):
    escaped = html.escape(str(text), quote=False)
    return re.sub(r'([\\`*_{}\[\]()#+.!|~>-])', r'\\\1', escaped)

def write_new_output(path, text):
    path = Path(path)
    if path.exists() or path.is_symlink():
        fail('output_exists', '目标文件已存在；请选择新文件名，原文件未修改。')
    if not path.parent.is_dir():
        fail('output_path', '输出父目录不存在，请先创建目录。')
    # Write all bytes to sibling first, then hard-link without replacing any destination.
    fd, temp = tempfile.mkstemp(prefix='.digest-output-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temp, path)
        except FileExistsError:
            fail('output_exists', '写入期间目标已被其他程序创建；未覆盖。')
        except OSError:
            fail('output_path', '输出文件系统不支持安全创建，或没有写入权限；未写入目标文件。')
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
