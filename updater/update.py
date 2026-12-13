#!/usr/bin/env python3
"""ArcaneMP runtime updater, Python 3.9+; standard library only."""
import argparse
import collections
import contextlib
import datetime
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import signal
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent.parent
HOME = ROOT / 'updater'
STATE = HOME / 'version.json'
PENDING = HOME / 'pending.json'
BACKUPS = ROOT / 'backups' / 'arcane-runtime'
API = 'https://api.mafiahub.dev/mods/hogwarts-mp/releases/latest'
VERSION = re.compile(r'\d+\.\d+\.\d+\Z')
WINDOWS = os.name == 'nt'
FOLDER = 'server' if WINDOWS else 'server-linux'
EXE = 'ArcaneMPServer.exe' if WINDOWS else 'ArcaneMPServer'
OLD_EXE = 'HogwartsMPServer.exe' if WINDOWS else 'HogwartsMPServer'
PROTECTED = {'data', 'resources', 'logs', 'backups', 'updater', 'config', 'configs', 'plugins', 'mods', '.git', '.github', '.env', 'server.json', 'start.bat', 'start.sh'}


def log(msg):
    print('[TDT] ' + str(msg), flush=True)


def read_json(path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.tdt-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def version(v):
    if not isinstance(v, str) or not VERSION.fullmatch(v):
        raise ValueError('Versao invalida: ' + repr(v))
    return tuple(map(int, v.split('.')))


def request(url, timeout, headers=None):
    return urllib.request.urlopen(urllib.request.Request(url, headers={
        'User-Agent': 'TDT-ArcaneMP-Updater/2.0', 'Accept-Encoding': 'identity', **(headers or {})}), timeout=timeout)


def latest(timeout):
    with request(API, timeout) as r:
        data = json.load(r)
    v = data['version']
    version(v)
    if data.get('download', {}).get('available') is not True:
        raise RuntimeError('A ultima release ainda nao tem download disponivel.')
    return v


class RangeUnsupported(Exception):
    pass


class RemoteZip(io.RawIOBase):
    """Seekable HTTP range reader, with bounded LRU block cache."""
    block = 1024 * 1024

    def __init__(self, timeout, retries):
        self.timeout, self.retries = timeout, retries
        self.cache = collections.OrderedDict()
        self.pos = 0
        with request(API + '/download', timeout, {'Range': 'bytes=0-0'}) as r:
            if r.status != 206:
                raise RangeUnsupported('CDN nao oferece HTTP Range.')
            m = re.fullmatch(r'bytes 0-0/(\d+)', r.headers.get('Content-Range', ''))
            if not m:
                raise RangeUnsupported('Content-Range invalido.')
            self.size = int(m.group(1))
            self.url = r.geturl()
            self.etag = r.headers.get('ETag')
            if len(r.read(2)) != 1:
                raise RangeUnsupported('Resposta Range invalida.')
        self.transferred = 1

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, offset, whence=0):
        p = offset + (self.pos if whence == 1 else self.size if whence == 2 else 0)
        if p < 0 or whence not in (0, 1, 2):
            raise ValueError('Invalid seek')
        self.pos = p
        return p

    def fetch(self, idx):
        if idx in self.cache:
            self.cache.move_to_end(idx)
            return self.cache[idx]
        start = idx * self.block
        end = min(start + self.block, self.size) - 1
        headers = {'Range': f'bytes={start}-{end}'}
        if self.etag and not self.etag.startswith('W/'):
            headers['If-Match'] = self.etag
        for attempt in range(self.retries):
            try:
                with request(self.url, self.timeout, headers) as r:
                    if r.status != 206 or r.headers.get('Content-Range') != f'bytes {start}-{end}/{self.size}':
                        raise RangeUnsupported('Resposta Range inconsistente.')
                    if self.etag and r.headers.get('ETag') not in (None, self.etag):
                        raise RuntimeError('O pacote remoto mudou durante o download.')
                    b = r.read(end - start + 2)
                    if len(b) != end - start + 1:
                        raise IOError('Bloco incompleto.')
                break
            except (OSError, urllib.error.URLError) as e:
                if attempt + 1 == self.retries:
                    raise
                log(f'Retentativa de download: {e}')
                time.sleep(min(2 ** attempt, 8))
        self.transferred += len(b)
        self.cache[idx] = b
        if len(self.cache) > 16:
            self.cache.popitem(last=False)
        return b

    def read(self, n=-1):
        n = max(0, self.size - self.pos) if n < 0 else min(n, max(0, self.size - self.pos))
        out = bytearray()
        while n:
            idx, off = divmod(self.pos, self.block)
            b = self.fetch(idx)
            part = b[off:off+n]
            if not part:
                raise IOError('Bloco vazio inesperado.')
            out.extend(part)
            self.pos += len(part)
            n -= len(part)
        return bytes(out)


@contextlib.contextmanager
def open_release(cfg, scratch):
    remote = None
    archive = None
    try:
        try:
            remote = RemoteZip(cfg['timeoutSeconds'], cfg['downloadRetries'])
            archive = zipfile.ZipFile(remote)
        except RangeUnsupported:
            if remote is not None:
                remote.close()
            if not cfg['allowFullZipFallback']:
                raise
            log('HTTP Range indisponivel; baixando ZIP completo como fallback.')
            dst = scratch / 'release.zip'
            for i in range(cfg['downloadRetries']):
                try:
                    with request(API + '/download', cfg['timeoutSeconds']) as r, dst.open('wb') as f:
                        shutil.copyfileobj(r, f, length=1024*1024)
                    break
                except OSError:
                    if i + 1 == cfg['downloadRetries']:
                        raise
                    time.sleep(2 ** i)
            remote = None
            archive = zipfile.ZipFile(dst)
        yield archive, remote
    finally:
        if archive is not None:
            archive.close()
        if remote is not None:
            remote.close()


def safe_rel(s):
    parts = s.split('/')
    if not s or '\\' in s or any(not p or p in ('.', '..') or any(ord(c) < 32 or c in ':*?"<>|' for c in p) or p.endswith((' ', '.')) or re.match(r'(?i)^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)', p) for p in parts):
        raise RuntimeError('Caminho inseguro no pacote: ' + repr(s))
    return Path(*parts)


def protected(rel):
    return rel.parts[0].lower() in PROTECTED or rel.name.lower() == 'server.json' or rel.parts[0].lower().startswith('.env')


def runtime_name(rel):
    # Allow only known official runtime files, never arbitrary project files.
    if len(rel.parts) != 1:
        return False
    n = rel.name
    if WINDOWS:
        return n in (EXE, 'crashpad_handler.exe', 'libnode.dll')
    return n in (EXE, 'crashpad_handler') or bool(re.fullmatch(r'libnode\.so(?:\.\d+)*', n))


def complete_runtime(names):
    names = set(names)
    if WINDOWS:
        return {EXE, 'crashpad_handler.exe', 'libnode.dll'} <= names
    return {EXE, 'crashpad_handler'} <= names and any(re.fullmatch(r'libnode\.so(?:\.\d+)*', n) for n in names)


def target(base, rel):
    # Never follow existing symlinks/junctions, including intermediate directories.
    p = base
    for part in rel.parts:
        p = p / part
        if p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction()):
            raise RuntimeError(f'Link/junction nao permitido: {p}')
        if os.name == 'nt' and p.exists() and getattr(p.lstat(), 'st_file_attributes', 0) & 0x400:
            raise RuntimeError(f'Reparse point nao permitido: {p}')
    return p


def stage_release(z, wanted, staging):
    files = [x for x in z.infolist() if not x.is_dir()]
    roots = {x.filename.split('/')[0] for x in files}
    if FOLDER in roots:
        prefix = FOLDER + '/'
        log('ZIP com pastas de plataforma diretamente na raiz.')
    elif len(roots) == 1:
        root = roots.pop()
        if not root.endswith('-' + wanted):
            raise RuntimeError(f'Release mudou: {root}; esperada {wanted}.')
        prefix = root + '/' + FOLDER + '/'
    else:
        raise RuntimeError('Estrutura do ZIP desconhecida.')
    entries = []
    seen = set()
    for x in files:
        if not x.filename.startswith(prefix):
            continue
        rel = safe_rel(x.filename[len(prefix):])
        if protected(rel):
            continue
        if not runtime_name(rel):
            raise RuntimeError(f'Arquivo novo/desconhecido no runtime: {rel}. Revise o atualizador antes de instalar.')
        mode = (x.external_attr >> 16) & 0xffff
        if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
            raise RuntimeError('Arquivo nao regular: ' + x.filename)
        key = rel.as_posix().casefold()
        if key in seen:
            raise RuntimeError('Arquivo duplicado: ' + x.filename)
        seen.add(key)
        entries.append((x, rel, mode))
    if not complete_runtime([rel.name for _, rel, _ in entries]):
        raise RuntimeError(f'Pacote incompleto em {FOLDER}/.')
    total = sum(x.file_size for x, _, _ in entries)
    if shutil.disk_usage(staging).free < total:
        raise RuntimeError('Espaco insuficiente para extracao.')
    log(f'Extraindo apenas {FOLDER}/: {len(entries)} arquivos, {total / 1048576:.1f} MiB descompactados.')
    done = 0
    for x, rel, mode in entries:
        dst = target(staging, rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with z.open(x) as inp, dst.open('wb') as out:
            shutil.copyfileobj(inp, out, length=1024*1024)  # ZipFile verifies CRC at EOF
        if not WINDOWS:
            dst.chmod((mode & 0o777) or 0o644)
            if rel.name in (EXE, 'crashpad_handler'):
                dst.chmod(dst.stat().st_mode | 0o111)
        done += 1
        if done == len(entries) or done % 25 == 0:
            log(f'Validacao/extracao: {done}/{len(entries)} arquivos')
    return [rel.as_posix() for _, rel, _ in entries]


def replace_file(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dst.parent, prefix='.tdt-install-')
    os.close(fd)
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def restore(backup):
    meta = read_json(backup / 'backup.json')
    if not meta:
        raise RuntimeError('Backup sem manifesto.')
    for entry in meta['files']:
        rel = safe_rel(entry['path'])
        if protected(rel) or not runtime_name(rel):
            raise RuntimeError('Backup contem caminho nao permitido.')
        dst = target(ROOT, rel)
        if entry['existed']:
            replace_file(target(backup / 'files', rel), dst)
        elif dst.exists():
            dst.unlink()
    if meta['previousState'] is None:
        STATE.unlink(missing_ok=True)
    else:
        write_json(STATE, meta['previousState'])
    log('Runtime anterior restaurado. Dados e resources nao foram alterados.')


def recover_pending():
    if not PENDING.exists():
        return
    name = read_json(PENDING)['backup']
    if not re.fullmatch(r'pre-[0-9A-Za-z.-]+', name):
        raise RuntimeError('Nome de backup invalido.')
    log('Transacao interrompida encontrada; restaurando backup.')
    restore(target(BACKUPS, Path(name)))
    PENDING.unlink()


def install(staging, names, wanted, cfg):
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup = BACKUPS / ('pre-' + stamp)
    backup.mkdir(parents=True)
    meta = {'previousState': read_json(STATE), 'newVersion': wanted, 'files': []}
    for name in names:
        rel = safe_rel(name)
        dst = target(ROOT, rel)
        existed = dst.exists()
        if existed:
            if not dst.is_file():
                raise RuntimeError(f'Destino nao e arquivo: {dst}')
            save = target(backup / 'files', rel)
            save.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, save)
        meta['files'].append({'path': name, 'existed': existed})
    write_json(backup / 'backup.json', meta)
    write_json(PENDING, {'backup': backup.name})
    log(f'Backup: {backup.relative_to(ROOT)}')
    try:
        for name in names:
            rel = safe_rel(name)
            replace_file(target(staging, rel), target(ROOT, rel))
        write_json(STATE, {'version': wanted, 'updatedAt': stamp, 'platform': FOLDER, 'files': names})
        PENDING.unlink()
    except BaseException:
        recover_pending()
        raise
    log(f'Runtime atualizado para {wanted}.')
    try:
        valid = sorted((p for p in BACKUPS.iterdir() if p.is_dir() and not p.is_symlink() and (p / 'backup.json').is_file()), reverse=True)
        for old in valid[cfg['maxBackups']:]:
            shutil.rmtree(old)
    except OSError as e:
        log(f'Aviso: nao foi possivel limpar backups antigos: {e}')


@contextlib.contextmanager
def lock():
    with (HOME / 'update.lock').open('a+b') as f:
        f.seek(0, os.SEEK_END)
        if f.tell() == 0:
            f.write(b'0'); f.flush()
        f.seek(0)
        if WINDOWS:
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            f.seek(0)
            if WINDOWS:
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def launch(args):
    exe = next((ROOT / x for x in (EXE, OLD_EXE) if (ROOT / x).is_file()), None)
    if exe is None:
        raise RuntimeError('Executavel do servidor nao encontrado.')
    if not WINDOWS:
        exe.chmod(exe.stat().st_mode | 0o111)
    for name in ('resources', 'data', 'logs'):
        target(ROOT, Path(name)).mkdir(exist_ok=True)
    # Do not replace an existing configuration, including a server token.
    config = target(ROOT, Path('server.json'))
    if not config.exists():
        with config.open('x', encoding='utf-8') as f:
            json.dump({'port': 27015}, f, indent=2)
    env = os.environ.copy()
    if not WINDOWS:
        env['LD_LIBRARY_PATH'] = str(ROOT) + (':' + env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
    log('Iniciando servidor dedicado: ' + exe.name)
    with subprocess.Popen([str(exe), *args], cwd=ROOT, env=env) as child:
        if not WINDOWS:
            def forward(signum, frame):
                if child.poll() is None:
                    child.send_signal(signum)
            signal.signal(signal.SIGTERM, forward)
            signal.signal(signal.SIGINT, forward)
        try:
            return child.wait()
        except KeyboardInterrupt:
            # Windows console normally delivers Ctrl+C to both processes.
            return child.wait()


def update(cfg, check=False):
    state = read_json(STATE, {}) or {}
    current = state.get('version') if state.get('platform', FOLDER) == FOLDER else None
    current = current or cfg.get('initialVersion')
    if current is not None:
        version(current)
    log('Versao local: ' + (current or 'desconhecida'))
    if not cfg['autoUpdate'] and not check:
        log('Atualizacao automatica desativada.')
        return
    try:
        wanted = latest(cfg['timeoutSeconds'])
    except (OSError, ValueError, KeyError, RuntimeError) as e:
        if not check and cfg['startOfflineOnApiError'] and any((ROOT / x).is_file() for x in (EXE, OLD_EXE)):
            log(f'API indisponivel: {e}. Usando runtime local sem alterar arquivos.')
            return
        raise
    log('Versao remota: ' + wanted)
    if check:
        return
    if current and version(wanted) < version(current):
        raise RuntimeError('Downgrade automatico bloqueado.')
    approved = cfg.get('approvedVersion')
    if approved is not None and wanted != approved:
        # Keep a previously approved local runtime available, never install unapproved releases.
        if current == approved and (ROOT / EXE).is_file():
            log(f'Versao {wanted} nao aprovada. Mantendo {current}.')
            return
        raise RuntimeError(f'Nova versao {wanted} nao aprovada (config: {approved}).')
    known = state.get('files') or [p.name for p in ROOT.iterdir() if p.is_file()]
    if current == wanted and complete_runtime(known) and all((ROOT / n).is_file() for n in known if runtime_name(Path(n))):
        log('Servidor ja atualizado.')
        return
    with tempfile.TemporaryDirectory(prefix='stage-', dir=HOME) as tmp:
        scratch = Path(tmp)
        staging = scratch / 'runtime'
        staging.mkdir()
        with open_release(cfg, scratch) as (z, remote):
            names = stage_release(z, wanted, staging)
            if remote:
                log(f'Trafego HTTP Range: {remote.transferred / 1048576:.1f} MiB')
        if latest(cfg['timeoutSeconds']) != wanted:
            raise RuntimeError('Release mudou durante a operacao. Execute novamente.')
        install(staging, names, wanted, cfg)


def main():
    args = sys.argv[1:]
    server_args = []
    if '--' in args:
        pos = args.index('--')
        server_args, args = args[pos+1:], args[:pos]
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group()
    group.add_argument('--check', action='store_true', help='consultar versao sem instalar')
    group.add_argument('--rollback', action='store_true', help='restaurar o ultimo backup sem iniciar')
    group.add_argument('--launch', action='store_true', help='atualizar e iniciar servidor')
    a = p.parse_args(args)
    cfg = read_json(HOME / 'config.json')
    if not isinstance(cfg, dict):
        raise RuntimeError('config.json ausente.')
    for k in ('maxBackups', 'timeoutSeconds', 'downloadRetries'):
        if type(cfg[k]) is not int or cfg[k] < 1:
            raise ValueError(k + ' deve ser inteiro positivo.')
    with lock():
        if a.check and PENDING.exists():
            raise RuntimeError('Transacao pendente; execute o atualizador normalmente para recuperar.')
        recover_pending()
        if a.rollback:
            valid = sorted((x for x in BACKUPS.glob('pre-*') if x.is_dir() and not x.is_symlink() and (x / 'backup.json').is_file()), reverse=True)
            if not valid:
                raise RuntimeError('Nenhum backup encontrado.')
            write_json(PENDING, {'backup': valid[0].name})
            recover_pending()
            log('Desative autoUpdate ou fixe a versao antes da proxima inicializacao para evitar reaplicar o update.')
            return 0
        update(cfg, a.check)
        if a.launch:
            return launch(server_args)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (Exception, KeyboardInterrupt) as e:
        log(f'ERRO: {e}')
        sys.exit(1)
