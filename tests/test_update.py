import contextlib
import importlib.util
import io
import pathlib
import tempfile
import unittest
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location('tdt_update', pathlib.Path(__file__).resolve().parents[1] / 'updater' / 'update.py')
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)

class UpdaterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / 'updater'
        self.home.mkdir()
        self.backups = self.root / 'backups' / 'arcane-runtime'
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for k,v in {'ROOT':self.root,'HOME':self.home,'STATE':self.home/'version.json','PENDING':self.home/'pending.json','BACKUPS':self.backups}.items():
            self.stack.enter_context(patch.object(u,k,v))
        self.cfg = {'maxBackups':5}

    def platform(self, windows):
        for k,v in {'WINDOWS':windows,'FOLDER':'server' if windows else 'server-linux','EXE':'ArcaneMPServer.exe' if windows else 'ArcaneMPServer','OLD_EXE':'HogwartsMPServer.exe' if windows else 'HogwartsMPServer'}.items():
            self.stack.enter_context(patch.object(u,k,v))
        return [u.EXE,'crashpad_handler.exe' if windows else 'crashpad_handler','libnode.dll' if windows else 'libnode.so.147']

    def stage(self, names, wrapped, extra=None, version='1.18.2'):
        buf=io.BytesIO()
        prefix=('ArcaneMP-'+version+'/' if wrapped else '')
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for folder in ('server','server-linux','client'):
                if folder != u.FOLDER:
                    z.writestr(prefix+folder+'/not-for-this-platform', b'other')
            for n in names:
                z.writestr(prefix+u.FOLDER+'/'+n, ('new '+n).encode())
            for n, data in (extra or {}).items():
                z.writestr(prefix+u.FOLDER+'/'+n, data)
        stage=pathlib.Path(tempfile.mkdtemp(dir=self.home))
        with zipfile.ZipFile(buf) as z:
            selected=u.stage_release(z,'1.18.2',stage)
        return stage,selected

    def test_windows_wrapped_preserve_rollback(self):
        names=self.platform(True)
        for n in names: (self.root/n).write_bytes(b'old')
        (self.root/'server.json').write_bytes(b'custom')
        (self.root/'resources').mkdir(); (self.root/'resources'/'test').write_bytes(b'resource')
        stage, selected=self.stage(names,True,{'server.json':b'bad','resources/test':b'bad'})
        self.assertEqual(set(selected),set(names))
        u.install(stage,selected,'1.18.2',self.cfg)
        self.assertEqual((self.root/'server.json').read_bytes(),b'custom')
        self.assertEqual((self.root/'resources'/'test').read_bytes(),b'resource')
        self.assertEqual(u.read_json(u.STATE)['version'],'1.18.2')
        u.restore(next(self.backups.iterdir()))
        self.assertTrue(all((self.root/n).read_bytes()==b'old' for n in names))

    def test_linux_flat_fresh_install_and_restore(self):
        names=self.platform(False)
        stage, selected=self.stage(names,False)
        u.install(stage,selected,'1.18.2',self.cfg)
        self.assertTrue((self.root/u.EXE).stat().st_mode & 0o111)
        self.assertFalse((self.root/'not-for-this-platform').exists())
        u.restore(next(self.backups.iterdir()))
        self.assertTrue(all(not (self.root/n).exists() for n in names))

    def test_reject_wrong_version(self):
        names=self.platform(True)
        with self.assertRaises(RuntimeError): self.stage(names,True,version='1.18.3')

    def test_reject_missing_lib(self):
        names=self.platform(False)
        with self.assertRaises(RuntimeError): self.stage(names[:-1],False)

    def test_reject_unexpected_file(self):
        names=self.platform(True)
        with self.assertRaises(RuntimeError): self.stage(names,False,{'package.json':b'bad'})

    def test_failure_recovers(self):
        names=self.platform(False)
        for n in names: (self.root/n).write_bytes(b'old')
        stage,selected=self.stage(names,False)
        real=u.replace_file
        counter=[0]
        def fail_once(src,dst):
            counter[0]+=1
            if counter[0]==2: raise OSError('simulated failure')
            return real(src,dst)
        with patch.object(u,'replace_file',fail_once):
            with self.assertRaises(OSError): u.install(stage,selected,'1.18.2',self.cfg)
        self.assertTrue(all((self.root/n).read_bytes()==b'old' for n in names))
        self.assertFalse(u.PENDING.exists())

if __name__=='__main__': unittest.main()
