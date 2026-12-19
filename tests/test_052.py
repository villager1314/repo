import contextlib, hashlib, io, json, os, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch,Mock
from test_archives import apk
from test_cli_workflow import m

class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for ctx in (patch.object(m,'CONFIG',self.root),patch.object(m,'CACHE',self.root/'cache'),
                    patch.dict(os.environ,{'LC_ALL':'C'}),contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO())):
            ctx.__enter__()
            self.addCleanup(ctx.__exit__,None,None,None)
        self.data=apk()
        self.p=dict(name='com.example.app',display_name='Termux',package_id='com.example.app',
                    version_code=7,version_name='7',abis=['any'],min_sdk=21,
                    url='test.apk',size=len(self.data),sha256=hashlib.sha256(self.data).hexdigest(),
                    source_url='https://example.org',source_name='fdroid')
        self.backend=Mock(mode='adb',prefix=['adb','-s','fake'])
        self.backend.version.return_value=None
        self.backend.device_info.return_value=(35,['arm64-v8a'])

    def call(self,*cmd,program='apkm',code=0):
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(m.main(cmd,program=program),code,err.getvalue()+out.getvalue())
        return out.getvalue()+err.getvalue()

    def index(self,name,*records):
        settings=m.sources()
        settings[name]={'url':'https://example.org','type':'fdroid'}
        m.write_json(self.root/'sources.json',settings)
        m.store_index(name,dict(revision=5,schema_version=1,packages=records),True)

    def test_sqlite_migration_unicode_rank_and_no_unrelated_decoding(self):
        old=self.root/'indexes/f.json'
        m.write_json(old,{'revision':4})
        plugin=dict(self.p,name='com.example.api',package_id='com.example.api',display_name='Termux:API')
        zh=dict(self.p,localized={'zh-CN':{'name':'终端','summary':'中文简介'}})
        self.index('f',plugin,zh,dict(self.p,name='other',display_name='Other',package_id='com.other.app'))
        self.assertFalse(old.exists())
        with patch.object(m.zlib,'decompress',wraps=m.zlib.decompress) as read:
            out=self.call('search','Termux')
            self.assertEqual(read.call_count,2)
            self.assertLess(out.index('com.example.app'),out.index('com.example.api'))
        with patch.dict(os.environ,{'LC_ALL':'zh_CN.UTF-8'}):
            self.assertIn('中文简介',self.call('search','终端','--exact'))
        self.assertNotIn('com.example.app',self.call('search','中文简介','--names-only'))
        self.assertEqual(m.read_index('f',metadata_only=True)['revision'],5)

    def test_labels_stored_once_per_app(self):
        raw={'repo':{'timestamp':5},'apps':[{'packageName':self.p['name'],'suggestedVersionCode':7,
             'localized':{'zh-CN':{'description':'唯一介绍'}}}],
             'packages':{self.p['name']:[dict(versionCode=n,hashType='sha256',hash='a'*64,size=1,apkName='a.apk') for n in (5,6,7)]}}
        data=m.normalize_fdroid(raw)
        self.assertEqual(json.dumps(data,ensure_ascii=False).count('唯一介绍'),1)
        self.assertEqual(len(data['packages'][0]['variants']),3)

    def test_cross_source_collision(self):
        self.index('f',self.p)
        self.index('b',dict(self.p,name='Termux',package_id='other.id'))
        self.assertIn('other.id',self.call('policy','Termux'))
        with patch.object(m,'Backend',side_effect=AssertionError('device access')):
            self.assertIn('--source',self.call('install','Termux','-y',code=2))
        self.assertIn('com.example.app',self.call('show','Termux','--source','f'))

    def test_same_package_two_sources(self):
        self.index('f',self.p)
        self.index('b',self.p)
        self.assertEqual(self.call('search','Termux').count('[com.example.app]'),2)
        self.backend.installed.return_value=['com.example.app']
        with patch.object(m,'Backend',return_value=self.backend),patch.object(m,'download') as download:
            self.call('upgrade','-y',code=2)
            download.assert_not_called()

    def test_plan_before_confirmation_and_feature_fallback(self):
        self.index('f',dict(self.p,variants=[dict(self.p,features=['camera']),dict(self.p,version_code=6)]))
        self.backend.shell.return_value.stdout='feature:other'
        with patch.object(m,'Backend',return_value=self.backend),patch.object(m,'download') as download:
            self.assertIn('→ 6',self.call('install','Termux','--simulate'))
            self.call('install','Termux=7','-y',code=5)
            self.call('install','Termux',code=2)
            with patch.object(m.sys.stdin,'isatty',return_value=True),patch('builtins.input',return_value='n'):
                self.assertIn('1 new',self.call('install','Termux',code=1))
            download.assert_not_called()

    def test_identity_before_device_write(self):
        local=self.root/'app.apk'
        local.write_bytes(self.data)
        archive=self.root/'app.apks'
        with zipfile.ZipFile(archive,'w') as z:z.writestr('base.apk',self.data)
        with patch.object(m,'Backend',return_value=self.backend):
            for path in (local,archive):
                for pid,v in [('com.example.app','3'),('other.id','7')]:
                    self.call('install','--expected',pid,v,'install','f',str(path),program='apkg',code=4)
            self.backend.install.assert_not_called()
            self.backend.install_set.assert_not_called()
            self.call('install',str(local),program='apkg',code=5)
            self.assertEqual(self.call('history'),'')
            self.backend.version.return_value=7
            self.call('install',str(local),program='apkg')
            history=self.call('history')
            self.assertIn('com.example.app',history)
            self.assertNotIn(str(local),history)

    def test_busy_cache(self):
        args=m.parser('apkm').parse_args(['install','test'])
        with m.operation_lock(args,'apkm'):
            self.assertIn('busy',self.call('clean','-y',code=3))
        self.call('clean','-y')

    def resume(self,status,invalid=False):
        first=io.BytesIO(self.data[:20])
        rest=io.BytesIO(self.data[20:] if status==206 else self.data)
        rest.status=status
        rest.headers={'Content-Range':'bad' if invalid else f'bytes 20-{len(self.data)-1}/{len(self.data)}'}
        self.index('f',self.p)
        with patch.object(m.urllib.request,'build_opener') as opener,patch.object(m.time,'sleep'):
            remote=opener.return_value.open
            remote.side_effect=[first,rest]
            self.call('download','Termux',code=4 if invalid else 0)
            self.assertEqual(remote.call_args.args[0].get_header('Range'),'bytes=20-')
        files=list((self.root/'cache/apks').iterdir())
        if invalid:self.assertFalse(files)
        else:self.assertEqual(files[0].read_bytes(),self.data)

    def test_partial(self):self.resume(206)
    def test_full_restart(self):self.resume(200)
    def test_bad_range(self):self.resume(206,True)
