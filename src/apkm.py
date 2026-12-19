#!/usr/bin/env python3
"""APKM/APKG 0.5.2: signed APK repository client and Android install backend."""
import unicodedata
import sqlite3
import zlib
import fcntl
import http.client
import urllib.error
from contextlib import closing, contextmanager
import argparse
import struct
import stat
import xml.etree.ElementTree as ET
import hashlib
import fnmatch
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile

VERSION = '0.5.2'
BASE_URL = 'https://villager1314.github.io/repo'
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config'))) / 'apkm'
CACHE = Path(os.environ.get('XDG_CACHE_HOME', str(Path.home()/'.cache'))) / 'apkm'
MAX_INDEX = 8 * 1024 * 1024

class Failure(Exception):
    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code

STAGES = {'OBB 未安装': 'OBB',
 '下载': 'Download',
 '候选': 'Candidate',
 '卸载': 'Remove',
 '历史': 'History',
 '安装': 'Install',
 '应用': 'App',
 '拆分选择': 'Splits',
 '摘要': 'Summary',
 '文件': 'File',
 '条目': 'Entry',
 '校验': 'Verify',
 '检查': 'Doctor',
 '清理': 'Clean',
 '清理失败': 'Cleanup',
 '源': 'Source',
 '版本': 'Version',
 '索引下载': 'Index',
 '结果': 'Result',
 '缓存': 'Cache',
 '警告': 'Warning',
 '计划': 'Plan',
 '跳过': 'Skip',
 '软件': 'Package',
 '连接': 'Device',
 '重试': 'Retry',
 '锁定': 'Holds',
 '错误': 'Error'}

class Output:
    def __init__(self, args):
        self.args = args
    def event(self, stage, message, **data):
        if self.args.json:
            print(json.dumps(dict(stage=stage, message=message, **data), ensure_ascii=False), flush=True)
        else:
            stage=tr(stage,STAGES.get(stage,stage))
            print(f'[{stage}] {message}', flush=True)


def run(argv, check=True, **kw):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, **kw)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failure(tr(f'命令执行失败：{argv[0]}：{e}',f'Command failed: {argv[0]}: {e}'), 3) from e
    if check and p.returncode:
        raise Failure((p.stderr or p.stdout).strip() or tr(f'{argv[0]} 退出码 {p.returncode}',f'{argv[0]} exited {p.returncode}'), 3)
    return p


def read_json(path, default=None):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except (ValueError, OSError) as e:
        raise Failure(tr(f'无法读取配置：{path}: {e}',f'Cannot read configuration: {path}: {e}'), 2)


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
            f.write('\n')
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def validate_url(url):
    if urllib.parse.urlparse(url).scheme != 'https':
        raise Failure(tr('软件源和 APK 下载地址必须使用 HTTPS','Repository and APK URLs require HTTPS'), 2)
    return url

class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit, out=None):
    validate_url(url)
    req = urllib.request.Request(url, headers={'User-Agent': f'apkm/{VERSION}'})
    with urllib.request.build_opener(HTTPSRedirect()).open(req, timeout=30) as r:
        chunks = []; done = 0; last = time.monotonic()
        while True:
            chunk = r.read(min(128*1024, limit + 1 - done))
            if not chunk: break
            chunks.append(chunk); done += len(chunk)
            if done > limit: break
            now = time.monotonic()
            if out and not out.args.no_progress and now-last >= 1:
                out.event('索引下载', f'{done / (1024*1024):.1f} MiB', bytes=done)
                last = now
        data = b''.join(chunks)
    if len(data) > limit:
        raise Failure(tr('源索引或签名超过大小限制','Index or signature too large'), 4)
    return data


def sources():
    return read_json(CONFIG/'sources.json', {})


def validate_index(index):
    if not isinstance(index, dict) or index.get('schema_version') != 1 or not isinstance(index.get('packages'), list):
        raise Failure(tr('不支持的软件源索引格式','Unsupported index format'), 4)
    seen = set()
    for p in index['packages']:
        if not isinstance(p, dict):
            raise Failure(tr('软件条目必须是对象','Package entry must be an object'), 4)
        for field in ('name','package_id','sha256','display_name','summary','description'):
            if not isinstance(p.get(field,''),str):raise Failure(tr('索引字段类型错误：','Invalid field: ')+field,4)
        if not isinstance(p.get('localized',{}),dict) or any(not isinstance(v,dict) or any(not isinstance(v.get(f,''),str) for f in ('name','summary','description')) for v in p.get('localized',{}).values()):
            raise Failure(tr('语言字段格式错误','Invalid localized metadata'),4)
        if not isinstance(p.get('features',[]),list) or any(not isinstance(f,str) for f in p.get('features',[])):
            raise Failure(tr('设备特性格式错误','Invalid features'),4)
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._+-]*', p.get('name', '')) or p['name'] in seen:
            raise Failure(tr('软件名重复或不合法','Duplicate or invalid package name'), 4)
        seen.add(p['name'])
        if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+', p.get('package_id','')):
            raise Failure(tr('安卓包名不合法','Invalid Android package ID'), 4)
        if type(p.get('version_code')) is not int or p['version_code'] < 1:
            raise Failure(tr('version_code 必须是正整数','version_code must be a positive integer'), 4)
        if type(p.get('min_sdk')) is not int or p['min_sdk'] < 1:
            raise Failure(tr('min_sdk 必须是正整数','min_sdk must be a positive integer'), 4)
        if not isinstance(p.get('version_name'), str):
            raise Failure(tr('version_name 必须是字符串','version_name must be a string'), 4)
        if not isinstance(p.get('abis'), list) or not p['abis'] or any(a not in ['any','arm64-v8a','armeabi-v7a','x86','x86_64'] for a in p['abis']):
            raise Failure(tr('abis 必须包含有效安卓架构','Invalid ABI list'), 4)
        if not re.fullmatch('[0-9a-f]{64}', p.get('sha256','')):
            raise Failure(tr('SHA256 不合法','Invalid SHA256'), 4)
        if type(p.get('size')) is not int or p['size'] <= 0:
            raise Failure(tr('APK 大小必须为正整数','APK size must be a positive integer'), 4)
        if not isinstance(p.get('format','apk'),str) or p.get('format','apk') not in {'apk','apkm','apks','xapk'}: raise Failure(tr('不支持的软件包格式','Unsupported package format'),4)
        if not isinstance(p.get('url'),str) or not p['url']:
            raise Failure(tr('缺少 APK 地址','Missing APK URL'), 4)
    return index


FDROID_FINGERPRINT = '37D2C98789D8311948394E3E41E7044E1DBA2E89'

def normalize_fdroid(data):
    """Convert the signed v1 index, retaining stable APK variants for selection."""
    if not isinstance(data.get('apps'), list) or not isinstance(data.get('packages'), dict):
        raise Failure(tr('无效 F-Droid v1 索引','Invalid F-Droid v1 index'), 4)
    result = []
    for app in data['apps']:
        package = app['packageName']
        loc=app.get('localized') or {}
        localized={k:{f:v[f] for f in ('name','summary','description') if isinstance(v.get(f),str)} for k,v in loc.items() if isinstance(v,dict)}
        display_name=app.get('name') or localized.get('en-US',{}).get('name') or package
        summary=app.get('summary') or localized.get('en-US',{}).get('summary') or ''
        suggested = app.get('suggestedVersionCode')
        variants = []
        for v in data['packages'].get(package, []):
            # Honor the maintainer's stable ceiling; never silently choose a beta.
            if suggested is None or int(v['versionCode']) > int(suggested):
                continue
            if v.get('hashType') != 'sha256' or not v.get('apkName', '').endswith('.apk'):
                continue
            item = dict(name=package, package_id=package,
                        version_code=int(v['versionCode']), version_name=v.get('versionName', ''),
                        min_sdk=int(v.get('minSdkVersion', v.get('sdkVersion', 1))), max_sdk=int(v.get('maxSdkVersion', 0)),
                        abis=[a for a in (v.get('nativecode') or ['any']) if a in ['any','arm64-v8a','armeabi-v7a','x86','x86_64']], sha256=v['hash'],
                        size=v['size'], url=v['apkName'], features=v.get('features', []))
            if item['abis'] and all(a in ['any','arm64-v8a','armeabi-v7a','x86','x86_64'] for a in item['abis']):
                validate_index(dict(schema_version=1, packages=[item]))
                variants.append(item)
        if variants:
            variants.sort(key=lambda v: v['version_code'], reverse=True)
            result.append(dict(variants[0],variants=variants,localized=localized,display_name=display_name,
                               summary=summary,description=app.get('description') or display_name+' — '+summary))
    return dict(schema_version=1, revision=data['repo']['timestamp'], packages=result)


def select_variant(package, sdk=None, abis=None, features=None):
    for v in package.get('variants', [package]):
        if sdk is not None and (sdk < v['min_sdk'] or (v.get('max_sdk') and sdk > v['max_sdk'])):
            continue
        if abis is not None and 'any' not in v['abis'] and not set(abis) & set(v['abis']):
            continue
        if features is not None and not set(v.get('features',[])) <= features:
            continue
        result=dict(v,source_url=package['source_url'])
        if 'source_name' in package:result['source_name']=package['source_name']
        return result
    raise Failure(tr(f'{package["name"]} 没有兼容设备的稳定 APK',f'{package["name"]}: no compatible stable APK'), 5)


def refresh(name, src, out):
    url = validate_url(src['url']).rstrip('/') + '/'
    fdroid = src.get('type') == 'fdroid'
    filename = 'index-v1.json' if fdroid else 'index.json'
    out.event('源', name+tr('：下载并验证索引',': downloading and verifying index'))
    index = fetch(urllib.parse.urljoin(url, filename), 128 * 1024 * 1024 if fdroid else MAX_INDEX, out=out)
    sig = fetch(urllib.parse.urljoin(url, filename + ('.asc' if fdroid else '.sig')), 65536)
    key = Path(src['keyring'])
    if not key.is_file():
        raise Failure(tr(f'缺少可信公钥：{key}',f'Missing trusted public key: {key}'), 4)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p/'index').write_bytes(index)
        (p/'sig').write_bytes(sig)
        result = run(['gpgv','--homedir',d,'--keyring',str(key.resolve()),str(p/'sig'),str(p/'index')],check=False)
        if result.returncode:
            raise Failure(tr('APK 源签名验证失败，未更新缓存','Signature verification failed; cache unchanged'), 4)
    try:
        current = normalize_fdroid(json.loads(index)) if fdroid else validate_index(json.loads(index))
        if not fdroid and any('variants' in p for p in current['packages']):
            raise Failure(tr('自建源不支持嵌套版本','Custom indexes cannot declare nested variants'),4)
        validate_index(current)
    except (KeyError,ValueError,TypeError,AttributeError) as exc:
        raise Failure(tr('索引字段格式错误','Invalid index fields'),4) from exc
    previous = read_index(name,metadata_only=True)
    if type(current.get('revision')) is not int or current['revision'] < 1:
        raise Failure(tr('索引 revision 必须为正整数','Invalid index revision'),4)
    if previous and current['revision'] < previous['revision']:
        raise Failure(tr('拒绝回退到旧版源索引','Refusing index rollback'),4)
    current['updated_at'] = int(time.time())
    current['source_url'] = src['url'].rstrip('/')
    store_index(name,current,fdroid)
    out.event('源', f'{name}: '+tr('签名验证通过','signature verified')+f' ({len(current["packages"])})')


def index_paths(name):
    root = CONFIG/'indexes'
    return root/f'{name}.sqlite3', root/f'{name}.json'


def read_index(name, search=None, metadata_only=False):
    db, legacy = index_paths(name)
    if not db.exists():
        return read_json(legacy)
    try:
        with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
            result = json.loads(conn.execute('SELECT value FROM metadata').fetchone()[0])
            if not metadata_only:
                sql = 'SELECT payload FROM apps'
                params = []
                if isinstance(search,list) and 0<len(search)<=32:
                    # A broad SQL prefilter; candidates() still checks complete names
                    # across all sources before an operation can proceed.
                    params=list(dict.fromkeys(name_key(n.partition('=')[0]) for n in search))
                    sql+=' WHERE '+' OR '.join('instr(names, ?) > 0' for _ in params)
                elif search and not isinstance(search,list):
                    column = 'names' if search.names_only or search.exact else 'body'
                    terms = list(dict.fromkeys(name_key(t) for t in search.keyword))
                    # Bound SQL complexity. The Python matcher checks every term.
                    params = terms[:32]
                    sql += ' WHERE '+' AND '.join(f'instr({column}, ?) > 0' for _ in params)
                result['packages'] = [json.loads(zlib.decompress(row[0])) for row in conn.execute(sql,params)]
            return result
    except (sqlite3.Error, zlib.error, TypeError, ValueError) as exc:
        raise Failure(tr('索引损坏，请重新更新：','Invalid cache; refresh source: ')+name,4) from exc


def store_index(name, index, fdroid):
    db, legacy = index_paths(name)
    if not fdroid:
        write_json(legacy,index)
        db.unlink(missing_ok=True)
        return
    db.parent.mkdir(parents=True,exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=db.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(temp)) as conn, conn:
            conn.execute('CREATE TABLE metadata (value TEXT)')
            conn.execute('INSERT INTO metadata VALUES (?)',
                         (json.dumps({k:v for k,v in index.items() if k!='packages'}),))
            conn.execute('CREATE TABLE apps (names TEXT, body TEXT, payload BLOB)')
            for app in index['packages']:
                payload = json.dumps(app,ensure_ascii=False,separators=(',',':')).encode()
                conn.execute('INSERT INTO apps VALUES (?,?,?)',
                             (search_text(app,True),search_text(app,False),zlib.compress(payload,3)))
        os.replace(temp,db)
        legacy.unlink(missing_ok=True)
    finally:
        Path(temp).unlink(missing_ok=True)


def catalog(out,only=None,search=None):
    result = {}
    configured = sources()
    if not configured:
        raise Failure(tr('尚未添加 APK 源。','No repositories configured. ')+'apkm source add --help',2)
    if only is not None and only not in configured:
        raise Failure(tr('软件源不存在：','Unknown repository: ')+only,2)
    for name,src in configured.items():
        if only is not None and name!=only:
            continue
        cached = read_index(name,search)
        if not cached or cached.get('source_url',src['url'].rstrip('/'))!=src['url'].rstrip('/'):
            raise Failure(tr('缺失或过期的本地索引，请运行 ','Missing or outdated local index; run ')+'apkm update '+name,2)
        validate_index(cached)
        updated=cached.get('updated_at',0)
        stamp=time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(updated))
        out.event('缓存',f'{name}: '+tr('本地索引','local index')+' '+stamp,updated_at=updated)
        for p in cached['packages']:
            key=p['name']
            if key in result:
                key=name+':'+key
            result[key]=dict(p,source_url=src['url'],source_name=name)
    return result


def device_features(backend):
    lines=backend.shell(['pm','list','features']).stdout.splitlines()
    return {line[8:].split('=')[0] for line in lines if line.startswith('feature:')}


def tr(zh,en):
    lang=os.environ.get('LC_ALL') or os.environ.get('LC_MESSAGES') or os.environ.get('LANG','en')
    return zh if lang.lower().startswith('zh') else en



class Backend:
    def __init__(self, args, out):
        self.args, self.out = args, out
        self.mode, self.prefix = None, None
        adb_error = tr('未找到 adb','adb not found')
        if args.mode in ('auto','adb') and shutil.which('adb'):
            p = run(['adb','devices'],check=False,timeout=20)
            devices=[]
            for line in p.stdout.splitlines():
                fields=line.split()
                if len(fields)==2 and fields[1]=='device':
                    devices.append(fields[0])
            if args.serial:
                if args.serial in devices:
                    self.prefix=['adb','-s',args.serial]
                else:
                    adb_error=tr('所选设备未连接或未授权','Selected device is disconnected or unauthorized')
            elif len(devices)==1:
                self.prefix=['adb','-s',devices[0]]
            elif len(devices)>1:
                raise Failure(tr('存在多个设备，请用 --serial 指定','Multiple devices; specify --serial'),3)
            else:
                adb_error=tr('没有已授权 ADB 设备；请检查 adb devices','No authorized devices; check adb devices')
            if self.prefix:
                self.mode='adb'
        if self.mode is None and args.mode in ('auto','root'):
            if args.serial:
                raise Failure(tr('指定 --serial 时不会回退到本机 root','No fallback to local root with --serial'),3)
            su='/system/xbin/su' if Path('/system/xbin/su').is_file() else '/system/bin/su'
            if not Path(su).is_file():
                su=shutil.which('su') or ''
            if Path('/system/bin/pm').is_file() and Path('/system/bin/getprop').is_file() and su:
                p=run([su,'-c','/system/bin/id -u'],check=False,timeout=15)
                if p.returncode==0 and p.stdout.strip()=='0':
                    self.prefix=[su,'-c']
                    self.mode='root'
        if self.mode is None:
            raise Failure(tr(f'没有可用安装后端。ADB：{adb_error}；root 要求安卓宿主 su、pm、getprop 可用。Linux root 不等于安卓 root。',f'No available backend. ADB: {adb_error}. Root needs Android host su, pm and getprop; Linux root is insufficient.'),3)
        self.out.event('连接',target_key(self))

    def shell(self, args):
        if self.mode=='adb':
            # adb's remote shell parses a command string; quote every token.
            return run(self.prefix+['shell',shlex.join(args)],timeout=30)
        command=shlex.join(['/system/bin/'+args[0]]+args[1:])
        return run(self.prefix+[command],timeout=30)

    def device_info(self):
        sdk=self.shell(['getprop','ro.build.version.sdk']).stdout.strip()
        abis=self.shell(['getprop','ro.product.cpu.abilist']).stdout.strip()
        if not abis:
            abis=self.shell(['getprop','ro.product.cpu.abi']).stdout.strip()
        if not sdk.isdigit() or not abis:
            raise Failure(tr('无法读取安卓 API 级别或 ABI','Cannot read device API or ABI'),3)
        return int(sdk),abis.split(',')

    def installed(self):
        return [s.removeprefix('package:') for s in self.shell(['pm','list','packages']).stdout.splitlines() if s.startswith('package:')]

    def version(self, package):
        if self.mode=='adb':
            text=self.shell(['dumpsys','package',package]).stdout
        else:
            text=run(self.prefix+[shlex.join(['/system/bin/dumpsys','package',package])],timeout=30).stdout
        m=re.search(r'\bversionCode=(\d+)',text)
        return int(m[1]) if m else None

    def install(self,path):
        self.out.event('安装',tr('进行中；安卓安装器未提供连续百分比','Installing; Android does not report continuous progress'))
        if self.mode=='adb':
            cmd=self.prefix+['install','-r',str(path.resolve())]
            p=run(cmd,check=False,timeout=300)
        else:
            # Stream bytes into pm: Linux container paths need not be visible to Android.
            command=f'/system/bin/pm install -r -S {path.stat().st_size}'
            with path.open('rb') as f:
                p=subprocess.run(self.prefix+[command],stdin=f,capture_output=True,timeout=300)
            p.stdout=p.stdout.decode(errors='replace')
            p.stderr=p.stderr.decode(errors='replace')
        if p.returncode or not any(line.strip()=='Success' for line in p.stdout.splitlines()):
            raise Failure((p.stderr+'\n'+p.stdout).strip() or tr('安卓未返回安装成功','Android did not report success'),5)
        self.out.event('安装',tr('安卓返回 Success','Android returned Success'))

    def install_set(self,paths):
        if len(paths)==1: return self.install(paths[0])
        self.out.event('安装',tr('整组 APK 安装中；签名一致性由 Android 验证','Installing splits; Android verifies signatures'))
        if self.mode=='adb':
            result=run(self.prefix+['install-multiple','-r']+[str(p.resolve()) for p in paths],check=False,timeout=600)
            if result.returncode or not any(line.strip()=='Success' for line in result.stdout.splitlines()):
                raise Failure((result.stderr+'\n'+result.stdout).strip() or tr('拆分 APK 安装失败','Split APK install failed'),5)
        else:
            total=sum(p.stat().st_size for p in paths)
            result=run(self.prefix+[f'/system/bin/pm install-create -r -S {total}'],check=False,timeout=30)
            match=re.search(r'Success[^\n]*\[(\d+)\]',result.stdout)
            if result.returncode or not match: raise Failure(tr('无法创建安卓安装会话：','Cannot create Android installation session: ')+result.stdout+result.stderr,5)
            session=match[1]; committed=False
            try:
                for i,path in enumerate(paths):
                    command=f'/system/bin/pm install-write -S {path.stat().st_size} {session} part{i}.apk -'
                    with path.open('rb') as source:
                        result=subprocess.run(self.prefix+[command],stdin=source,capture_output=True,timeout=300)
                    if result.returncode or not result.stdout.strip().startswith(b'Success'):
                        raise Failure(tr('写入安装会话失败：','Session write failed: ')+(result.stdout+result.stderr).decode(errors='replace'),5)
                result=run(self.prefix+[f'/system/bin/pm install-commit {session}'],check=False,timeout=300)
                if result.returncode or not any(line.strip()=='Success' for line in result.stdout.splitlines()):
                    raise Failure(tr('提交安装会话失败：','Session commit failed: ')+result.stdout+result.stderr,5)
                committed=True
            finally:
                if not committed:
                    try: run(self.prefix+[f'/system/bin/pm install-abandon {session}'],check=False,timeout=30)
                    except (Failure,OSError,subprocess.TimeoutExpired): pass
        self.out.event('安装',tr('安卓返回 Success','Android returned Success'))

    def remove(self, package):
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+',package):
            raise Failure(tr('安卓包名不合法','Invalid Android package ID'),2)
        if package not in self.installed():
            self.out.event('跳过',tr(f'{package}：未安装',f'{package}: not installed'),package_id=package)
            return
        self.out.event('卸载',tr(f'{package}：正在卸载',f'{package}: uninstalling'),package_id=package)
        if self.mode=='adb':
            p=run(self.prefix+['uninstall',package],check=False,timeout=120)
        else:
            p=run(self.prefix+[shlex.join(['/system/bin/pm','uninstall',package])],check=False,timeout=120)
        if p.returncode or p.stdout.strip()!='Success':
            raise Failure((p.stderr+'\n'+p.stdout).strip(),5)
        if package in self.installed():raise Failure(tr(f'{package}：卸载后仍存在',f'{package}: still installed after uninstall'),5)
        record(self,'remove',package)
        self.out.event('卸载',f'{package}：Success',package_id=package)


def check_apk(path):
    try:
        with zipfile.ZipFile(path) as z:
            if 'AndroidManifest.xml' not in z.namelist():
                raise Failure(tr('文件不是单 APK：缺少 AndroidManifest.xml','Missing AndroidManifest.xml'),4)
    except (OSError,zipfile.BadZipFile) as e:
        raise Failure(tr(f'无法读取 APK：{e}',f'Cannot read APK: {e}'),4)



# Archive support is dependency-free. Android validates APK signing certificates at commit.
ARCHIVE_FORMATS = {'apkm', 'apks', 'xapk'}
MAX_ARCHIVE_BYTES = 8 * 1024**3
MAX_MANIFEST_BYTES = 8 * 1024**2
ABI_SPLITS = {'arm64_v8a':'arm64-v8a', 'armeabi_v7a':'armeabi-v7a', 'x86':'x86', 'x86_64':'x86_64'}
DENSITY_SPLITS = {'ldpi':120, 'mdpi':160, 'tvdpi':213, 'hdpi':240, 'xhdpi':320, 'xxhdpi':480, 'xxxhdpi':640}
ANDROID_NS = 'http://schemas.android.com/apk/res/android'


def archive_entries(z,allow_bundletool=False):
    infos=z.infolist()
    if len(infos)>2048: raise Failure(tr('归档条目过多','Too many archive entries'),4)
    seen=set(); total=0
    for entry in infos:
        name=entry.filename
        if name in seen or '\\' in name or name.startswith('/') or any(p in ('..','') for p in name.rstrip('/').split('/')) or ':' in name:
            raise Failure(tr('归档存在重复或不安全路径','Duplicate or invalid archive path'),4)
        seen.add(name)
        if stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1:
            raise Failure(tr('不支持符号链接或加密归档','Symlinks and encrypted archives are unsupported'),4)
        total+=entry.file_size
        if entry.file_size>2*1024**3 or total>MAX_ARCHIVE_BYTES:
            raise Failure(tr('归档解压大小超过限制','Archive extraction size limit exceeded'),4)
    apks=[i for i in infos if not i.is_dir() and i.filename.lower().endswith('.apk')]
    if not apks or len(apks)>512: raise Failure(tr('归档缺少 APK 或包含过多 APK','No APK or too many APKs'),4)
    if any(Path(name).name=='toc.pb' for name in seen):
        # Universal bundletool sets need no device targeting. Multi-variant protobuf
        # sets must be selected by bundletool, not guessed from filenames.
        if not allow_bundletool and (len(apks)!=1 or Path(apks[0].filename).name!='universal.apk'):
            raise Failure(tr('此 APKS 含 bundletool 多变体 toc.pb；请先用 bundletool extract-apks 按设备提取，或提供 universal APKS','Multi-variant APKS needs --bundletool JAR or a universal APK'),4)
    return apks, any(i.filename.lower().endswith('.obb') for i in infos)


def manifest_elements(data):
    """Read relevant element attributes from Android binary XML (or text fixtures)."""
    if len(data)>MAX_MANIFEST_BYTES: raise Failure(tr('AndroidManifest.xml 过大','AndroidManifest.xml too large'),4)
    if data.lstrip().startswith(b'<'):
        if b'<!DOCTYPE' in data or b'<!ENTITY' in data: raise Failure(tr('不支持 XML 实体','Unsupported XML entities'),4)
        root=ET.fromstring(data)
        return [(e.tag.rsplit('}',1)[-1],dict(e.attrib)) for e in root.iter()]
    def u16(o): return struct.unpack_from('<H',data,o)[0]
    def u32(o): return struct.unpack_from('<I',data,o)[0]
    if len(data)<8 or u16(0)!=3 or u16(2)!=8 or u32(4)!=len(data): raise Failure(tr('无效二进制 AndroidManifest.xml','Invalid binary AndroidManifest.xml'),4)
    strings=[]; result=[]; offset=8
    while offset<len(data):
        if offset+8>len(data): raise Failure(tr('XML chunk 截断','Truncated XML chunk'),4)
        kind,header,size=struct.unpack_from('<HHI',data,offset)
        end=offset+size
        if header<8 or size<header or end>len(data): raise Failure(tr('XML chunk 越界','XML chunk out of bounds'),4)
        if kind==1:
            if header<28: raise Failure(tr('XML 字符串池头损坏','Invalid XML string pool header'),4)
            count=u32(offset+8); flags=u32(offset+16); start=offset+u32(offset+20)
            if count>100000 or offset+header+count*4>end or start<offset+header+count*4 or start>end: raise Failure(tr('XML 字符串池越界','XML string pool out of bounds'),4)
            strings=[]
            def length(pos,utf8):
                if pos+(1 if utf8 else 2)>end: raise Failure(tr('XML 字符串截断','Truncated XML string'),4)
                first=data[pos] if utf8 else u16(pos); pos+=1 if utf8 else 2
                mask=0x80 if utf8 else 0x8000
                if first & mask:
                    if pos+(1 if utf8 else 2)>end: raise Failure(tr('XML 字符串长度截断','Truncated XML string length'),4)
                    nxt=data[pos] if utf8 else u16(pos); pos+=1 if utf8 else 2
                    first=((first & (mask-1)) << (8 if utf8 else 16)) | nxt
                return first,pos
            for i in range(count):
                pos=start+u32(offset+header+i*4)
                if pos<start or pos>=end: raise Failure(tr('XML 字符串偏移越界','XML string offset out of bounds'),4)
                if flags & 0x100:
                    _,pos=length(pos,True); n,pos=length(pos,True); width=1; enc='utf-8'
                else:
                    n,pos=length(pos,False); width=2; enc='utf-16le'; n*=2
                if pos+n+width>end or any(data[pos+n:pos+n+width]): raise Failure(tr('XML 字符串截断','Truncated XML string'),4)
                strings.append(data[pos:pos+n].decode(enc))
        elif kind==0x102:
            if header<16 or offset+header+20>end: raise Failure(tr('XML 元素损坏','Invalid XML element'),4)
            ext=offset+header
            def string(index):
                if index==0xffffffff: return ''
                if index>=len(strings): raise Failure(tr('XML 字符串索引越界','XML string index out of bounds'),4)
                return strings[index]
            tag=string(u32(ext+4)); attr_start=u16(ext+8); attr_size=u16(ext+10); count=u16(ext+12)
            pos=ext+attr_start
            if attr_start<20 or attr_size<20 or pos+count*attr_size>end: raise Failure(tr('XML 属性越界','XML attribute out of bounds'),4)
            attrs={}
            for i in range(count):
                a=pos+i*attr_size; ns=string(u32(a)); name=string(u32(a+4)); raw=u32(a+8); typed_size=u16(a+12); typ=data[a+15]; value=u32(a+16)
                if typed_size!=8: raise Failure(tr('XML 属性类型损坏','Invalid XML attribute type'),4)
                if raw!=0xffffffff: value=string(raw)
                elif typ==3: value=string(value)
                elif typ in (0x10,0x11,0x12): value=str(value)
                else: value=''
                key=('{'+ns+'}' if ns else '')+name
                if key in attrs: raise Failure(tr('XML 属性重复','Duplicate XML attribute'),4)
                attrs[key]=value
            result.append((tag,attrs))
        offset=end
    return result


def apk_metadata(path):
    try:
        with zipfile.ZipFile(path) as z:
            if z.namelist().count('AndroidManifest.xml')!=1: raise Failure(tr('APK Manifest 缺失或重复','Missing or duplicate APK manifest'),4)
            if z.getinfo('AndroidManifest.xml').file_size>MAX_MANIFEST_BYTES: raise Failure(tr('APK Manifest 过大','APK manifest too large'),4)
            elements=manifest_elements(z.read('AndroidManifest.xml'))
            manifests=[a for tag,a in elements if tag=='manifest']
            if len(manifests)!=1: raise Failure(tr('APK manifest 根节点无效','Invalid APK manifest root'),4)
            root=manifests[0]
            def android(attrs,key,default=''): return attrs.get('{'+ANDROID_NS+'}'+key,default)
            package=root.get('package',''); version=android(root,'versionCode'); major=android(root,'versionCodeMajor','0')
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+',package) or not version.isdigit() or not major.isdigit(): raise Failure(tr('APK 包名或版本无效','Invalid APK ID or version'),4)
            split=root.get('split',''); target=android(root,'configForSplit',root.get('configForSplit',''))
            native={n.split('/')[1] for n in z.namelist() if n.startswith('lib/') and len(n.split('/'))>=3 and n.endswith('.so')}
            sdk=1
            for tag,attrs in elements:
                if tag=='uses-sdk':
                    value=android(attrs,'minSdkVersion','1')
                    if not value.isdigit(): raise Failure(tr('不支持预览 SDK APK','Preview SDK not supported'),4)
                    sdk=int(value)
            dependencies=[android(a,'name') for t,a in elements if t=='uses-split']
            if not re.fullmatch(r'[A-Za-z0-9_.-]*',split) or not re.fullmatch(r'[A-Za-z0-9_.-]*',target): raise Failure(tr('APK split 名称无效','Invalid split name'),4)
            return {'path':path,'package':package,'version':int(version)+(int(major)<<32),'version_name':android(root,'versionName'),'split':split,'target':target,'native':native,'min_sdk':sdk,'dependencies':dependencies}
    except (zipfile.BadZipFile,KeyError,struct.error,UnicodeError,ET.ParseError) as e:
        raise Failure(tr(f'无法解析 APK 元数据：{e}',f'Cannot parse APK: {e}'),4)


def select_splits(items,backend):
    bases=[p for p in items if not p['split']]
    if len(bases)!=1: raise Failure(tr('归档必须只有一个基础 APK；不支持多个独立变体','Expected exactly one base APK'),4)
    base=bases[0]; seen=set()
    for p in items:
        if (p['package'],p['version'])!=(base['package'],base['version']): raise Failure(tr('拆分 APK 包名或版本不一致','Inconsistent split ID or version'),4)
        if p['split'] in seen: raise Failure(tr('拆分 APK 名称重复','Duplicate split name'),4)
        seen.add(p['split'])
    sdk,abis=backend.device_info()
    abi_groups={}; density_groups={}; selected=[]
    for p in items:
        split=p['split']; token=split.rsplit('config.',1)[-1] if 'config.' in split else ''
        group=p['target'] or (split.split('.config.',1)[0] if '.config.' in split else '')
        if p['target'] and not token: raise Failure(tr('无法识别配置拆分包的设备目标：','Unknown split target: ')+split,4)
        if group=='base': group=''
        if token in ABI_SPLITS:
            abi_groups.setdefault(group,[]).append((ABI_SPLITS[token],p))
        elif token in DENSITY_SPLITS:
            density_groups.setdefault(group,[]).append((DENSITY_SPLITS[token],p))
        elif token and not re.fullmatch(r'[a-z]{2,3}(?:[._-]r[A-Z]{2}|-[A-Z][a-z]{3}(?:-[A-Z]{2})?)?',token):
            raise Failure(tr(f'无法安全选择未知配置拆分包：{split}',f'Unknown split configuration: {split}'),4)
        else:
            # All language splits may coexist. Feature masters are retained and
            # uses-split dependencies are checked below.
            selected.append(p)
    if abi_groups:
        candidates=[abi for abi in abis if all(any(a==abi for a,_ in group) for group in abi_groups.values()) and all(not p['native'] or abi in p['native'] for p in selected)]
        if not candidates: raise Failure(tr('没有覆盖所有模块的兼容 ABI','No compatible ABI for all modules'),5)
        for group in abi_groups.values(): selected.append(next(p for a,p in group if a==candidates[0]))
    if density_groups:
        text=backend.shell(['wm','density']).stdout
        values=re.findall(r'(?:Physical|Override) density:\s*(\d+)',text)
        if not values: raise Failure(tr('无法读取设备屏幕密度以选择 APK','Cannot read screen density'),3)
        density=int(values[-1])
        for group in density_groups.values(): selected.append(min(group,key=lambda pair:(abs(pair[0]-density),-pair[0]))[1])
    names={p['split'] for p in selected} | {'base'}
    for p in selected:
        if p['min_sdk']>sdk: raise Failure(tr('APK 要求更高 Android API','Higher Android API required'),5)
        if p['native'] and not p['native'].intersection(abis): raise Failure(tr('APK 原生库与设备 ABI 不兼容','Incompatible native ABI'),5)
        if p['target'] and p['target'] not in names: raise Failure(tr('拆分包缺少目标模块','Missing split target'),4)
        if any(n not in names for n in p['dependencies']): raise Failure(tr('拆分包缺少依赖模块','Missing split dependency'),4)
    return [base]+sorted((p for p in selected if p is not base),key=lambda p:p['split'])


def extract_with_bundletool(path,backend,temp,jar):
    jar=Path(jar).expanduser().resolve()
    java=shutil.which('java')
    if not java or not jar.is_file():raise Failure(tr('--bundletool 需要已安装 Java 和可读的官方 JAR 文件','--bundletool requires Java and a readable official JAR'),2)
    sdk,abis=backend.device_info()
    text=backend.shell(['wm','density']).stdout
    densities=re.findall(r'(?:Physical|Override) density:\s*(\d+)',text)
    if not densities or int(densities[-1])<=0:raise Failure(tr('bundletool 需要目标设备屏幕密度','bundletool needs screen density'),3)
    locales=backend.shell(['getprop','persist.sys.locales']).stdout.strip()
    if not locales:locales=backend.shell(['getprop','persist.sys.locale']).stdout.strip()
    if not locales:locales=backend.shell(['getprop','ro.product.locale']).stdout.strip()
    if not locales:raise Failure(tr('bundletool 需要目标设备语言','bundletool needs device locale'),3)
    spec=Path(temp)/'device.json'
    spec.write_text(json.dumps(dict(sdkVersion=sdk,supportedAbis=abis,screenDensity=int(densities[-1]),supportedLocales=[v.replace('_','-') for v in locales.split(',') if v])))
    target=Path(temp)/'selected'
    result=run([java,'-jar',str(jar),'extract-apks','--apks='+str(path.resolve()),'--device-spec='+str(spec),'--output-dir='+str(target)],check=False,timeout=180)
    if result.returncode:raise Failure(tr('bundletool 提取失败：','bundletool extraction failed: ')+result.stderr+result.stdout,4)
    files=sorted(target.rglob('*.apk'))
    if not files or len(files)>512:raise Failure(tr('bundletool 输出 APK 数量无效','Invalid APK count from bundletool'),4)
    size=0
    for file in files:
        if file.is_symlink() or target.resolve() not in file.resolve().parents:raise Failure(tr('bundletool 输出路径无效','Invalid bundletool output path'),4)
        n=file.stat().st_size;size+=n
        if n>2*1024**3 or size>MAX_ARCHIVE_BYTES:raise Failure(tr('bundletool 输出超过大小限制','bundletool output too large'),4)
    return files


def install_archive(path,backend,out,bundletool=None,expected=None):
    try:
        with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory(prefix='apkm-splits-') as temp:
            entries,obb=archive_entries(z,allow_bundletool=bool(bundletool))
            if obb: out.event('OBB 未安装',tr('归档含 OBB；本版本仅安装 APK，游戏可能仍需扩展数据','OBB skipped; this app may need additional resources'),obb_installed=False)
            complex_set=any(Path(i.filename).name=='toc.pb' for i in z.infolist()) and not (len(entries)==1 and Path(entries[0].filename).name=='universal.apk')
            if complex_set:
                items=[apk_metadata(file) for file in extract_with_bundletool(path,backend,temp,bundletool)]
            else:
                items=[]
                for i,entry in enumerate(entries):
                    target=Path(temp)/f'{i}.apk'
                    with z.open(entry) as source, target.open('wb') as dest:
                        copied=0
                        for chunk in iter(lambda:source.read(128*1024),b''):
                            copied+=len(chunk)
                            if copied>entry.file_size: raise Failure(tr('归档解压大小不符','Archive size mismatch'),4)
                            dest.write(chunk)
                    if copied!=entry.file_size: raise Failure(tr('归档解压文件截断','Truncated archive entry'),4)
                    items.append(apk_metadata(target))
            selected=select_splits(items,backend)
            out.event('拆分选择',f'{len(selected)}/{len(items)} APK',splits=[p['split'] or 'base' for p in selected])
            check_identity(selected[0],expected)
            backend.install_set([p['path'] for p in selected])
            if backend.version(selected[0]['package'])!=selected[0]['version']: raise Failure(tr('归档安装后版本确认失败','Installed archive version mismatch'),5)
            out.event('结果',tr('APK 安装成功','APK installed')+(tr('；OBB 未安装','; OBB skipped') if obb else ''),package_id=selected[0]['package'],obb_installed=False if obb else None)
            return selected[0]
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError) as e:
        raise Failure(tr(f'无法读取 APK 归档：{e}',f'Cannot read APK archive: {e}'),4)


def check_installable(path,format='apk'):
    if format=='apk': return check_apk(path)
    if format not in ARCHIVE_FORMATS: raise Failure(tr('不支持的 APK 归档格式','Unsupported APK archive format'),4)
    try:
        with zipfile.ZipFile(path) as z: archive_entries(z,allow_bundletool=True)
    except zipfile.BadZipFile as e: raise Failure(tr(f'无效 APK 归档：{e}',f'Invalid APK archive: {e}'),4)


def download(p,args,out):
    url=validate_url(urllib.parse.urljoin(p['source_url'].rstrip('/')+'/',p['url']))
    dest=Path(args.output_dir).expanduser() if args.output_dir else CACHE/'apks'
    dest.mkdir(parents=True,exist_ok=True)
    format=p.get('format','apk')
    final=dest/f'{p["name"]}-{p["version_code"]}-{p["sha256"][:12]}.{format}'
    if not final.is_symlink() and final.is_file() and final.stat().st_size == p['size']:
        digest = hashlib.sha256()
        with final.open('rb') as f:
            for chunk in iter(lambda: f.read(128*1024), b''): digest.update(chunk)
        if digest.hexdigest() == p['sha256']:
            check_installable(final,format)
            out.event('缓存', p["name"]+tr('：复用已校验 APK',': verified cache hit'), path=str(final))
            return final
    part=dest/('.apkm-'+p['sha256']+'.part')
    size=p['size']
    opener=urllib.request.build_opener(HTTPSRedirect())
    for attempt in range(3):
        if part.is_symlink() or (part.exists() and not part.is_file()):
            raise Failure(tr('下载临时路径无效','Invalid partial file'),4)
        offset=part.stat().st_size if part.exists() else 0
        if offset>=size:
            part.unlink()
            offset=0
        headers={'User-Agent':f'apkm/{VERSION}','Accept-Encoding':'identity'}
        if offset:headers['Range']=f'bytes={offset}-'
        try:
            req=urllib.request.Request(url,headers=headers)
            with opener.open(req,timeout=30) as response:
                status=getattr(response,'status',200)
                if status==206:
                    expected=f'bytes {offset}-{size-1}/{size}'
                    if response.headers.get('Content-Range')!=expected:
                        part.unlink(missing_ok=True)
                        raise Failure(tr('续传范围无效','Invalid Content-Range'),4)
                elif status==200:
                    offset=0
                else:
                    raise Failure(f'HTTP {status}',4)
                flags=os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW|(os.O_APPEND if offset else os.O_TRUNC)
                with os.fdopen(os.open(part,flags,0o600),'ab') as destfile:
                    done=offset
                    start=time.monotonic()
                    last=0
                    while True:
                        chunk=response.read(128*1024)
                        if not chunk:break
                        done+=len(chunk)
                        if done>size:raise Failure(tr('下载超出声明大小','Download larger than signed size'),4)
                        destfile.write(chunk)
                        now=time.monotonic()
                        if not args.no_progress and now-last>=0.5:
                            out.event('下载',f"{p['name']}: {done/size:.0%} {done}/{size} B",bytes=done,total=size,
                                      bytes_per_second=int((done-offset)/max(now-start,.001)))
                            last=now
                if done!=size:raise ConnectionError('Incomplete download')
            digest=hashlib.sha256()
            with part.open('rb') as f:
                for chunk in iter(lambda:f.read(128*1024),b''):digest.update(chunk)
            if digest.hexdigest()!=p['sha256']:
                part.unlink()
                if offset and attempt<2:continue
                raise Failure(tr('APK 校验失败','APK verification failed')+' (SHA256)',4)
            check_installable(part,format)
            os.replace(part,final)
            out.event('校验',f"{p['name']}: SHA256 OK",path=str(final))
            return final
        except Failure:
            part.unlink(missing_ok=True)
            raise
        except (urllib.error.URLError,ConnectionError,TimeoutError,http.client.HTTPException) as exc:
            if isinstance(exc,urllib.error.HTTPError):
                if exc.code==416 and offset:part.unlink(missing_ok=True)
                elif exc.code not in (408,429,500,502,503,504):raise
            if attempt==2:raise Failure(tr('下载中断，已保留进度：','Download interrupted; progress saved: ')+str(exc),3) from exc
            out.event('重试',f"{p['name']}: {attempt+2}/3")
            time.sleep(2**attempt)



def cleanup_apk(path, out):
    """Called only for repository downloads after successful version confirmation."""
    try:
        path.unlink(missing_ok=True)
        out.event('清理', tr('已删除安装成功的 APK','Removed installed APK from cache'), path=str(path))
    except OSError as e:
        # The Android install succeeded; report cleanup separately without lying about it.
        out.event('清理失败', tr(f'应用已安装，APK 未能删除：{e}',f'App installed; cannot delete APK: {e}'), path=str(path))



NIU_LAI_ART = '          /)             (\\\n         / |             | \\\n        /  |_____________|  \\\n        \\_/               \\_/\n     __/   __         __    \\__\n    /  \\  /  \\       /  \\   /  \\\n    \\__/  \\ o/       \\o /   \\__/\n       |      _______      |\n       |    /         \\    |\n       |   |  o     o  |   |\n        \\  |           |  /\n         \\  \\_________/  /\n          \\_____________/\n             /       \\\n            /         \\'
MAMA_ART = '       /\\\n      /  \\               /|\n      |   \\             / |\n       \\   \\____________/  |\n    ___/       ____       \\__\n   /   \\      /    \\   __   \\\n   \\__  |        (o)   (o)  |\n      \\ |             ______/\n       \\|           /       \\\n        |          /   o     |\n        |         |          |\n        |          \\________/\n         \\          \\______/\n          \\_______________/\n           /          \\\n          /            \\'


def name_key(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


def package_names(package):
    values=[package['name'],package['package_id']]
    if isinstance(package.get('display_name'),str):values.append(package['display_name'])
    localized=package.get('localized',{})
    if isinstance(localized,dict):
        values.extend(v['name'] for v in localized.values() if isinstance(v,dict) and isinstance(v.get('name'),str))
    return list(dict.fromkeys(values))


def search_text(package,names_only):
    values=package_names(package)
    if not names_only:
        values.extend([package.get('summary'),package.get('description')])
        loc=package.get('localized',{})
        if isinstance(loc,dict):
            values.extend(v.get(f) for v in loc.values() if isinstance(v,dict) for f in ('summary','description'))
    return name_key(' '.join(dict.fromkeys(v for v in values if isinstance(v,str) and v)))


def label_for(p):
    locale=os.environ.get('LC_ALL') or os.environ.get('LC_MESSAGES') or os.environ.get('LANG','en')
    locale=locale.split('.')[0].replace('_','-').lower()
    if locale in ('c','posix'):locale='en-us'
    lang=locale.split('-')[0]
    loc={k.lower().replace('_','-'):v for k,v in p.get('localized',{}).items() if isinstance(v,dict)}
    keys=[locale,lang]+[k for k in loc if k.startswith(lang+'-')]+['en-us']
    def field(f,default):
        return next((loc[k][f] for k in keys if k in loc and loc[k].get(f)),default)
    label=field('name',p.get('display_name') or p['name'])
    summary=field('summary',p.get('summary') or p.get('description',''))
    return label,summary.removeprefix(label+' — ')


def search_rank(p,terms,names_only=False,exact=False):
    names=[name_key(v) for v in package_names(p)]
    query=name_key(' '.join(terms))
    if query in names:return 0
    if exact:return None
    if any(v.startswith(query) for v in names):return 1
    if all(any(name_key(t) in v for v in names) for t in terms):return 2
    if not names_only:
        text=search_text(p,False)
        if all(name_key(t) in text for t in terms):return 3
    return None


def search_package(package,terms,names_only=False,exact=False):
    return search_rank(package,terms,names_only,exact) is not None


def candidates(packages,name):
    key=name_key(name)
    if not key:raise Failure(tr('应用名不能为空','Empty application name'),2)
    return [p for p in packages.values() if any(name_key(n)==key for n in package_names(p))]


def ambiguous(matches):
    choices='\n'.join(sorted(f"{p['name']} [{p['package_id']}] --source {p.get('source_name','?')}" for p in matches))
    raise Failure(tr('应用不唯一，请指定包名和来源：','Ambiguous application; specify ID and repository:')+'\n'+choices,2)


def resolve_package(packages,request):
    name,separator,version=request.partition('=')
    matches=candidates(packages,name)
    if not matches:raise Failure(tr('源中没有 ','Not found: ')+name+' (apkm search)',2)
    if len(matches)>1:ambiguous(matches)
    package=matches[0]

    if separator:
        if not version.isdigit():raise Failure(tr('版本必须是数字 versionCode','Expected a numeric versionCode'),2)
        matches=[v for v in package.get('variants',[package]) if v['version_code']==int(version)]
        if not matches:raise Failure(tr('源中没有指定 versionCode：','Unavailable versionCode: ')+request,2)
        package=dict(package,**matches[0]);package['variants']=matches
    return package


def target_key(backend):
    return 'adb:'+backend.prefix[2] if backend.mode=='adb' else 'root:local'


def holds_state():
    data=read_json(CONFIG/'holds.json',{})
    if not isinstance(data,dict) or any(not isinstance(k,str) or not isinstance(v,list) or any(not isinstance(p,str) for p in v) for k,v in data.items()):raise Failure(tr('holds.json 配置格式无效','Invalid holds.json'),2)
    return data

def target_holds(backend):
    return holds_state().get(target_key(backend),[])


def local_file_info(path):
    path=Path(path).expanduser()
    if path.suffix.lower().lstrip('.') not in ARCHIVE_FORMATS:
        info=apk_metadata(path)
        return dict(info,path=str(path),native=sorted(info['native']),format='apk')
    with zipfile.ZipFile(path) as z,tempfile.TemporaryDirectory(prefix='apkm-info-') as temp:
        entries,obb=archive_entries(z,allow_bundletool=True);items=[]
        for i,entry in enumerate(entries):
            target=Path(temp)/f'{i}.apk'
            with z.open(entry) as source,target.open('wb') as dest:shutil.copyfileobj(source,dest,128*1024)
            item=apk_metadata(target);items.append(dict(item,path=entry.filename,native=sorted(item['native'])))
        return dict(path=str(path),format=path.suffix[1:].lower(),apks=items,obb_present=obb)


def cache_files():
    folder=CACHE/'apks'
    if not folder.is_dir() or folder.is_symlink():return []
    pattern=r'[a-zA-Z0-9][a-zA-Z0-9._+-]*-[0-9]+-[0-9a-f]{12}\.(?:apk|apkm|apks|xapk)'
    pattern+='|'+r'\.apkm-[0-9a-f]{64}\.part'
    return [p for p in folder.iterdir() if not p.is_symlink() and p.is_file() and re.fullmatch(pattern,p.name)]


def cache_action(args,out):
    files=cache_files();size=sum(p.stat().st_size for p in files)
    indexes=CONFIG/'indexes'
    index_size=sum(p.stat().st_size for p in indexes.glob('*') if p.suffix in ('.json','.sqlite3') and p.is_file() and not p.is_symlink())
    out.event('缓存',tr(f'下载 {len(files)} 个，共 {size} 字节；索引 {index_size} 字节',f'{len(files)} downloads, {size} bytes; indexes {index_size} bytes'),downloads=len(files),bytes=size,index_bytes=index_size)
    if args.command!='clean':return
    if not files:return
    if args.simulate:
        out.event('计划',tr(f'将删除 {len(files)} 个下载（{size} 字节），保留索引',f'Delete {len(files)} managed downloads ({size} bytes); indexes retained'));return
    if not args.yes:
        if args.json or not sys.stdin.isatty():raise Failure(tr('清理需要 -y 或交互确认','Cleaning requires -y or interactive confirmation'),2)
        if input(tr(f'确认删除 {len(files)} 个缓存文件（{size} 字节）？输入 yes：',f'Delete {len(files)} cached downloads ({size} bytes)? Type yes: '))!='yes':raise Failure(tr('已取消','Cancelled'),1)
    for path in files:path.unlink()
    out.event('清理',tr(f'已删除 {len(files)} 个下载，保留索引',f'Deleted {len(files)} cached downloads; indexes retained'),bytes=size)


class CommandParser(argparse.ArgumentParser):
    def __init__(self,*args,**kwargs):
        kwargs.setdefault('allow_abbrev',False)
        super().__init__(*args,**kwargs)
        if kwargs.get('add_help',True): self.add_argument('-?',action='help',help=argparse.SUPPRESS)


def normalize_cli(argv,program):
    aliases={'-i':'install','--install':'install','-r':'remove','--remove':'remove','-l':'list','--list':'list','-s':'info','--status':'info','-I':'file-info','--info':'file-info','-c':'contents','--contents':'contents'} if program=='apkg' else {}
    booleans={'-y','--yes','--json','--no-progress','-v','--version','--simulate','--dry-run'}
    if program=='apkm':booleans.add('-s')
    valued={'--mode','--serial','--bundletool'}
    if program=='apkm': valued.add('--source')
    front=[]; rest=[]; trailing=[]; command=False; i=0
    while i<len(argv):
        token=argv[i]
        if token=='--': rest+=trailing;trailing=[];rest+=argv[i:];break
        if token in ('-d','--download-only') and program=='apkm':trailing.append(token)
        elif token in booleans: front.append(token)
        elif token.split('=',1)[0] in valued:
            front.append(token)
            if '=' not in token and i+1<len(argv):i+=1;front.append(argv[i])
        else:
            if not command and token in aliases:token=aliases[token]
            rest.append(token)
            if not token.startswith('-'):command=True
        i+=1
    return front+rest+trailing


def parser(program):
    apkg=program=='apkg'
    p=CommandParser(prog=program,epilog='DPKG-style: -i/--install, -r/--remove, -l/--list, -s/--status, -I/--info (local file), -c/--contents. Help: -h / -?.' if apkg else 'This APKM has Niu Lai Powers.',description=tr('安卓本地 APK 安装后端','Local Android APK installation backend') if apkg else tr('签名 APK 软件源客户端（Linux x86-64 / ARM64）','Signed APK repository client (Linux x86-64 / ARM64)'))
    p.add_argument('-v','--version',action='version',version=f'{program} {VERSION}')
    p.add_argument('--mode',choices=['auto','adb','root'],default='adb',help=tr('默认 adb；root 显式指定；auto 可自动回退','Default: adb; select root explicitly; auto permits fallback'))
    p.add_argument('--bundletool',metavar='JAR',help=tr('多变体 APKS 可选官方 JAR，需 Java','Optional official bundletool JAR for multi-variant APKS; requires Java'))
    p.add_argument('--serial',help=tr('ADB 设备序列号；多个设备时必须指定','ADB serial; required with multiple devices'))
    p.add_argument('--json',action='store_true',help=tr('逐行 JSON 事件，供其他程序读取','Emit newline-delimited JSON events'))
    p.add_argument('--no-progress',action='store_true',help=tr('只显示阶段日志','Show stage messages only'))
    p.add_argument('-y','--yes',action='store_true',help=tr('跳过源安装、卸载和清理确认','Skip repository installation, removal and cleanup prompts'))
    p.add_argument(*(['-s'] if not apkg else [])+['--simulate','--dry-run'],action='store_true',help=tr('只预演，不下载或修改设备','Preview without downloads or device changes'))
    if not apkg:p.add_argument('--source',dest='target_source',help=tr('指定已配置的软件源','Choose one configured repository explicitly'))
    s=p.add_subparsers(dest='command',required=True)
    if not apkg:
        hist=s.add_parser('history',help=tr('最近的安装和卸载记录','Recent installs and removals'))
        hist.add_argument('--limit',type=int,default=30)
        moo=s.add_parser('moo',help=tr('牛来字符画彩蛋','Niu Lai terminal easter egg'))
        moo.add_argument('variant',nargs='?',choices=['moo'])
    ins=s.add_parser('install',help=tr('安装本地 APK','Install local APKs') if apkg else tr('从软件源下载安装','Download and install repository APKs'))
    if apkg:ins.add_argument('--expected',nargs=4,help=argparse.SUPPRESS)
    ins.add_argument('names',nargs='+',help=tr('本地 APK/APKM/APKS/XAPK 路径','Local APK/APKM/APKS/XAPK paths') if apkg else tr('软件名','Application names'))
    if not apkg:
        ins.add_argument('--keep-apk',action='store_true',help=tr('安装成功后保留下载的 APK；默认核对安装版本后删除','Keep APKs after successful installation; otherwise delete after version confirmation'))
        ins.add_argument('-d','--download-only',action='store_true',help=tr('只下载并校验','Download and verify only'))
        ins.add_argument('--output-dir',help=tr('下载目录','Download directory'))
        for command in ['reinstall','download']:
            extra=s.add_parser(command,help=tr('重新安装' if command=='reinstall' else '只下载并校验','Reinstall from repositories' if command=='reinstall' else 'Download and verify only'))
            extra.add_argument('names',nargs='+')
            extra.add_argument('--keep-apk',action='store_true')
            extra.add_argument('-d','--download-only',action='store_true',default=command=='download')
            extra.add_argument('--output-dir')
        search=s.add_parser('search',help=tr('搜索软件源','Search cached repositories'))
        search.add_argument('keyword',nargs='+')
        search.add_argument('--names-only',action='store_true',help=tr('只查名称和包名','Match names and package IDs only'))
        search.add_argument('--exact',action='store_true',help=tr('匹配完整名称或包名','Match a full name or package ID'))
        update=s.add_parser('update',help=tr('下载、验证签名并刷新本地索引','Download, verify and refresh local indexes')); update.add_argument('names',nargs='*',help=tr('指定源名；省略则刷新所有源','Source names; omit to update all sources'))
        upgrade=s.add_parser('upgrade',help=tr('更新源中可识别的应用','Upgrade installed applications found in repositories')); upgrade.add_argument('names',nargs='*'); upgrade.add_argument('--keep-apk',action='store_true',help=tr('更新成功后保留 APK','Keep APKs after successful upgrades')); upgrade.set_defaults(download_only=False,output_dir=None)
        source=s.add_parser('source',help=tr('管理软件源','Manage repositories')); sub=source.add_subparsers(dest='source_command',required=True)
        sub.add_parser('list')
        add=sub.add_parser('add'); add.add_argument('name'); add.add_argument('url'); add.add_argument('--type',choices=['apkm','fdroid'],default='apkm',help=tr('源索引格式','Repository index format')); add.add_argument('--keyring',help=tr('事先可信的 GPG 二进制公钥环路径','Previously trusted binary GPG keyring path'))
        change=sub.add_parser('set-url',help=tr('更换镜像并验证索引，保留可信公钥及回退检查','Verify and switch mirrors, preserving trust and rollback checks')); change.add_argument('name'); change.add_argument('url')
        remove=sub.add_parser('remove');remove.add_argument('name')
    info=s.add_parser('info',aliases=['status'] if apkg else ['show'],help=tr('查询安卓应用','Inspect an installed Android application') if apkg else tr('查询源中的软件','Inspect a repository application'));info.add_argument('name')
    listing=s.add_parser('list',help=tr('列出软件包','List packages'))
    listing.add_argument('pattern',nargs='?',default='*')
    if not apkg:
        listing.add_argument('--installed',action='store_true')
        listing.add_argument('--upgradable',action='store_true')
        versions=s.add_parser('versions',help=tr('列出缓存版本','List cached versionCode variants'));versions.add_argument('name')
        policy=s.add_parser('policy',help=tr('离线查看各源候选版本','Show cached candidate/source without a device'));policy.add_argument('name')
        for verb in ['hold','unhold','showhold']:
            hold=s.add_parser(verb,help=tr('管理当前连接的升级锁定','Manage target-connection-scoped APKM upgrade holds'))
            if verb!='showhold':hold.add_argument('names',nargs='+',help=tr('安卓包名','Android package IDs'))
        s.add_parser('cache-info',help=tr('查看缓存占用','Show download/index cache usage'))
        s.add_parser('clean',help=tr('清理下载，保留索引','Remove managed downloads, retaining indexes'))
    else:
        kind=listing.add_mutually_exclusive_group()
        kind.add_argument('--system',action='store_true')
        kind.add_argument('--user-apps',action='store_true')
    local=s.add_parser('file-info',help=tr('离线查看本地包信息','Inspect local APK/archive metadata without a device'))
    local.add_argument('path')
    contents=s.add_parser('contents',help=tr('列出 ZIP 内容','List ZIP entries without installing'))
    contents.add_argument('path')
    rem=s.add_parser('remove',help=tr('卸载安卓应用','Uninstall Android applications and their data')); rem.add_argument('names',nargs='+',help=tr('安卓包名','Android package IDs'))
    s.add_parser('doctor',help=tr('检查设备、权限及环境','Check device, permissions and environment'))
    return p


def repository_plan(packages,args,out):
    automatic=args.command=='upgrade' and not args.names
    prepared=[] if automatic else [resolve_package(packages,n) for n in args.names]
    backend=None if args.download_only else Backend(args,out)
    held=set(target_holds(backend)) if args.command=='upgrade' else set()
    if automatic:
        installed=set(backend.installed())
        prepared=[p for p in packages.values() if p['package_id'] in installed and p['package_id'] not in held]
        seen={}
        for p in prepared:
            for key in (p['package_id'],p['name']):
                if key in seen and seen[key] is not p:ambiguous([seen[key],p])
                seen[key]=p
    device=backend.device_info() if backend and prepared else None
    features=None
    plan=[]
    seen={}
    for entry in prepared:
        pid=entry['package_id']
        if pid in held:
            out.event('跳过',pid+tr(' 已锁定',' is held'))
            continue
        if backend and features is None and any(v.get('features') for v in entry.get('variants',[entry])):
            features=device_features(backend)
        p=select_variant(entry,*device,features) if backend else select_variant(entry)
        if pid in seen:
            if seen[pid]!=p['sha256']:raise Failure(tr('同一应用请求冲突：','Conflicting requests for ')+pid,2)
            continue
        seen[pid]=p['sha256']
        current=backend.version(pid) if backend else None
        if args.command=='upgrade' and current is None:
            out.event('跳过',pid+tr(' 未安装',' not installed'))
            continue
        if current is not None and (current>p['version_code'] or (current==p['version_code'] and not args.reinstall)):
            out.event('跳过',pid+tr(' 已安装相同或更新版本',' already at this version or newer'))
            continue
        action=('download' if not backend else 'install' if current is None else
                'reinstall' if current==p['version_code'] else 'upgrade')
        label=label_for(entry)[0]
        verb=tr({'install':'安装','download':'下载','reinstall':'重装','upgrade':'升级'}[action],action)
        out.event('计划',f"{verb}: {label} [{pid}] ({p.get('source_name','?')}) {current or '-'} → {p['version_code']} · {p['size']} B",
                  package=p,action=action,installed=current)
        plan.append((action,p))
    if not plan:return
    counts={key:sum(action==key for action,_ in plan) for key in ('install','upgrade','reinstall','download')}
    total=sum(p['size'] for _,p in plan)
    target=target_key(backend) if backend else '-'
    detail=tr('新安装 {install}，升级 {upgrade}，重装 {reinstall}，仅下载 {download}',
              '{install} new, {upgrade} upgrades, {reinstall} reinstalls, {download} download only').format(**counts)
    out.event('摘要',f'{target}: {detail} · {total} B '+tr('（含缓存）','(including cached files)'),counts=counts,total=total,target=target)
    if args.simulate:return
    if backend:
        if not args.yes:
            if args.json or not sys.stdin.isatty():
                raise Failure(tr('非交互安装需要 -y','Non-interactive installation requires -y'),2)
            if input(tr('继续安装吗？[Y/n] ','Continue? [Y/n] ')).strip().casefold() not in ('','y','yes','是'):
                raise Failure(tr('已取消','Cancelled'),1)
        args.mode=backend.mode
        if backend.mode=='adb':args.serial=backend.prefix[2]
    for action,p in plan:
        path=download(p,args,out)
        if not backend:continue
        args.expected=(p['package_id'],p['version_code'],action,p.get('source_name',''))
        invoke_apkg(path,args,out)
        actual=backend.version(p['package_id'])
        if actual!=p['version_code']:raise Failure(tr('安装后版本不符','Installed version mismatch'),5)
        out.event('结果',f"{p['package_id']}: OK, versionCode={actual}")
        if not args.keep_apk:cleanup_apk(path,out)


def check_identity(item,expected):
    if expected and (item['package'],item['version'])!=(expected[0],int(expected[1])):
        raise Failure(tr('安装前包名或版本与源声明不符','Package ID or version does not match repository metadata'),4)


@contextmanager
def operation_lock(args,program):
    if args.simulate or args.command not in ('install','upgrade','remove','clean','hold','unhold','source','update') or (
            args.command=='source' and args.source_command=='list'):
        yield
        return
    # The frontend holds the repository/cache lock while its backend holds the device lock.
    CONFIG.mkdir(parents=True,exist_ok=True)
    with (CONFIG/(program+'.lock')).open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Failure(program+tr(' 正忙，请稍后重试',' is busy; try again later'),3) from exc
        yield


def record(backend,action,pid,version=None,source=None,status='ok'):
    row=dict(time=int(time.time()),action=action,package_id=pid,version_code=version,
             source=source,mode=backend.mode,status=status)
    try:
        CONFIG.mkdir(parents=True,exist_ok=True)
        with os.fdopen(os.open(CONFIG/'history.jsonl',os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600),'a') as f:
            f.write(json.dumps(row)+'\n')
    except OSError as exc:
        backend.out.event('警告',tr('无法记录历史：','Could not write history: ')+str(exc))


def history(args,out):
    from collections import deque
    path=CONFIG/'history.jsonl'
    if not 1<=args.limit<=10000:raise Failure('--limit: 1..10000',2)
    if not path.exists():return
    with path.open() as f:
        for line in reversed(deque(f,maxlen=args.limit)):
            try:r=json.loads(line)
            except ValueError:continue
            stamp=time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(r['time']))
            out.event('历史',f"{stamp} {r['action']} {r['package_id']} {r['version_code'] or '-'} {r['source'] or '-'} {r['mode']} {r['status']}",**r)



def invoke_apkg(path,args,out,operation="install"):
    executable=shutil.which('apkg')
    cmd=[executable] if executable else [sys.executable,str(Path(__file__).resolve()),'--as-apkg']
    cmd+=['--mode',args.mode,'--json']
    if args.serial:cmd+=['--serial',args.serial]
    if getattr(args,'bundletool',None):cmd+=['--bundletool',args.bundletool]
    if getattr(args,'expected',None):cmd+=['install','--expected',*map(str,args.expected),'--',str(path.resolve())]
    elif operation=='remove': cmd+=['--yes','remove']+list(path)
    else: cmd+=['install','--',str(path.resolve())]
    # Read events live; do not buffer all installation output until completion.
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as proc:
        try:
            for line in proc.stdout:
                try:
                    e=json.loads(line)
                    stage=e.pop('stage');message=e.pop('message');out.event(stage,message,**e)
                except (ValueError,KeyError,TypeError,AttributeError):
                    out.event('卸载' if operation=='remove' else '安装',line.strip())
            code=proc.wait()
        except BaseException:
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill()
            raise
    if code:raise Failure(f'apkg {operation} failed',code)


def main(argv=None,program=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if argv[:1]==['--as-apkg']:
        program='apkg';argv=argv[1:]
    program=program or ('apkg' if Path(sys.argv[0]).name=='apkg' else 'apkm')
    command_parser=parser(program)
    if not argv:
        command_parser.print_help()
        return 0
    argv=normalize_cli(argv,program)
    args=command_parser.parse_args(argv)
    args.reinstall=args.command=='reinstall'
    if args.command in ('show','status'):args.command='info'
    if args.command in ('reinstall','download'):args.command='install'
    out=Output(args)
    try:
        with operation_lock(args,program):
            return dispatch(args,program,out)
    except Failure as e:
        if args.json:out.event('错误',str(e),exit_code=e.code)
        else:print(tr('错误：','Error: ')+str(e),file=sys.stderr)
        return e.code
    except (OSError,ValueError,EOFError,zipfile.BadZipFile,RuntimeError,sqlite3.Error,subprocess.TimeoutExpired) as e:
        if args.json:out.event('错误',str(e),exit_code=1)
        else:print(tr('错误：','Error: ')+str(e),file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(tr('已取消','Cancelled'),file=sys.stderr);return 130


def dispatch(args,program,out):
    if args.simulate and args.command not in ('install','upgrade','remove','clean'):raise Failure(tr('--simulate 仅支持 install/reinstall/download/upgrade/remove/clean','--simulate supports install/reinstall/download/upgrade/remove/clean only'),2)
    if program=='apkm' and args.target_source and args.command not in ('search','info','install','upgrade','list','versions','policy','remove'):raise Failure(tr('--source 不适用于此命令','--source cannot be used here'),2)
    if args.command=='history':
        history(args,out);return 0
    if program=='apkm' and args.command in ('hold','unhold','showhold'):
        backend=Backend(args,out);key=target_key(backend);data=holds_state();held=set(data.get(key,[]))
        if args.command!='showhold':
            for name in args.names:
                if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+',name):raise Failure(tr('需要 Android 包名：','Android package ID required: ')+name,2)
            if args.command=='hold':held.update(args.names)
            else:held.difference_update(args.names)
            data[key]=sorted(held);write_json(CONFIG/'holds.json',data)
        out.event('锁定',key,target=key,packages=sorted(held))
        if not args.json:
            for name in sorted(held):print(name)
        return 0
    if program=='apkm' and args.command in ('versions','policy'):
        packages=catalog(out,args.target_source,search=[args.name])
        if args.command=='policy' and '=' not in args.name:
            options=candidates(packages,args.name)
            if options:
                for p in options:
                    out.event('候选',f"{p.get('source_name','?')} {p['package_id']} {p['version_name']} ({p['version_code']})",package=p)
                return 0
        package=resolve_package(packages,args.name)
        if args.command=='versions':
            for v in package.get('variants',[package]):out.event('版本',f'{v["version_code"]} {v["version_name"]} {v["abis"]}',package=v)
        else:out.event('候选',json.dumps(package,ensure_ascii=False),package=package)
        return 0
    if args.command in ('cache-info','clean'):
        cache_action(args,out);return 0
    if args.command in ('file-info','contents'):
        if args.command=='file-info':
            data=local_file_info(args.path);out.event('文件',json.dumps(data,ensure_ascii=False),file=data)
        else:
            with zipfile.ZipFile(Path(args.path).expanduser()) as z:
                if len(z.infolist())>100000:raise Failure(tr('归档条目过多','Too many archive entries'),4)
                for entry in z.infolist():out.event('条目',f'{entry.file_size} {entry.filename!r}',name=entry.filename,size=entry.file_size)
        return 0
    if program=='apkg' and args.command=='install' and args.simulate:
        for name in args.names:out.event('计划',tr('本地安装预演；未检查目标和签名','Install local file; target selection/signatures not checked'),file=local_file_info(name))
        return 0
    if program=='apkm' and args.command=='list':
        packages=catalog(out,args.target_source) if args.target_source else catalog(out)
        backend=Backend(args,out) if args.installed or args.upgradable else None
        installed=set(backend.installed()) if backend else set()
        device=backend.device_info() if args.upgradable else None
        available=device_features(backend) if device and any(p.get('features') or any(v.get('features') for v in p.get('variants',[])) for p in packages.values()) else set()
        for p in packages.values():
            name=p['name']
            if not (fnmatch.fnmatchcase(name,args.pattern) or fnmatch.fnmatchcase(p['package_id'],args.pattern)):continue
            if backend and p['package_id'] not in installed:continue
            current=backend.version(p['package_id']) if backend else None
            if device:
                try:p=select_variant(p,*device,available)
                except Failure:continue
                if current is None or current>=p['version_code']:continue
            out.event('软件',f'{name} {p["version_name"]} ({p.get("source_name","?")})' +(f' [installed: {current}]' if backend else ''),package=p,installed_version=current)
        return 0
    if args.command=='moo':
        message=(MAMA_ART+'\n\n..."Niu Lai!"...') if args.variant else (NIU_LAI_ART+'\n\n..."Ma Ma!"...')
        if args.json: out.event('moo',message)
        else: print(message)
        return 0
    if args.command=='source':
        if args.source_command != 'list' and not re.fullmatch('[a-zA-Z0-9_-]+',args.name):
            raise Failure(tr('源名仅允许字母、数字、下划线和连字符','Invalid repository name; use letters, digits, hyphen or underscore'),2)
        all_sources=sources()
        if args.source_command=='list':
            out.event('源',tr('已配置软件源','Configured repositories'),sources=all_sources)
            if not args.json:
                for n,v in all_sources.items(): print(n,v['url'])
        elif args.source_command=='add':
            if not re.fullmatch('[a-zA-Z0-9_-]+',args.name):raise Failure(tr('源名仅允许字母、数字、下划线和连字符','Invalid repository name; use letters, digits, hyphen or underscore'),2)
            key=Path(args.keyring).expanduser().resolve() if args.keyring else Path(__file__).resolve().parent/'fdroid.gpg'
            if not args.keyring and (args.type != 'fdroid' or args.url.rstrip('/') not in ['https://f-droid.org/repo','https://mirrors.tuna.tsinghua.edu.cn/fdroid/repo','https://mirror.nyist.edu.cn/fdroid/repo']):
                raise Failure(tr('该源必须用 --keyring 指定事先可信的公钥','Specify a trusted key with --keyring'),2)
            if not key.is_file():raise Failure(tr('可信公钥环不存在','Trusted keyring not found'),2)
            if args.name in all_sources:raise Failure(tr('同名源已存在；请先删除','Repository already configured'),2)
            src={'url':validate_url(args.url).rstrip('/'),'keyring':str(key),'type':args.type}
            refresh(args.name,src,out)
            all_sources[args.name]=src;write_json(CONFIG/'sources.json',all_sources)
        elif args.source_command=='set-url':
            if args.name not in all_sources:raise Failure(tr('软件源不存在','Unknown repository'),2)
            src=dict(all_sources[args.name],url=validate_url(args.url).rstrip('/'))
            refresh(args.name,src,out)
            all_sources[args.name]=src;write_json(CONFIG/'sources.json',all_sources)
        else:
            if args.name not in all_sources:raise Failure(tr('软件源不存在','Unknown repository'),2)
            del all_sources[args.name];write_json(CONFIG/'sources.json',all_sources)
            for path in index_paths(args.name):path.unlink(missing_ok=True)
        return 0
    if args.command=='update':
        configured=sources()
        if not configured:raise Failure(tr('尚未添加 APK 软件源','No APK repository configured'),2)
        selected=args.names or list(configured)
        for n in selected:
            if n not in configured:raise Failure(tr(f'软件源不存在：{n}',f'Unknown repository: {n}'),2)
        for n in selected:refresh(n,configured[n],out)
        return 0
    if program=='apkm' and args.command=='install':
        local=['/' in n or n.startswith('.') or (Path(n).suffix.lower() in ('.apk','.apks','.apkm','.xapk') and Path(n).is_file()) for n in args.names]
        if any(local) and args.target_source:raise Failure(tr('本地文件不使用 --source','Local files cannot use --source'),2)
        if any(local):
            if not all(local):raise Failure(tr('本地路径和软件源名称请分开安装','Install files separately from repository apps'),2)
            if args.download_only:raise Failure(tr('本地文件无需 download-only','Local files cannot be downloaded'),2)
            for name in args.names:
                if not Path(name).expanduser().is_file():raise Failure(tr('本地文件不存在：','File not found: ')+name,2)
            for name in args.names:
                if args.simulate:out.event('计划',tr(f'本地文件 {name}；未检查目标和签名',f'Install local file {name}; device selection/signatures not checked'),file=local_file_info(name))
                else:invoke_apkg(Path(name).expanduser(),args,out)
            return 0
    if program=='apkm' and args.command in ['search','info','install','upgrade']:
        if args.command=='search':
            packages=catalog(out,args.target_source,search=args)
            hits=[]
            for p in packages.values():
                rank=search_rank(p,args.keyword,args.names_only,args.exact)
                if rank is not None:
                    label,summary=label_for(p)
                    hits.append((rank,label,summary,p))
            for _,label,summary,p in sorted(hits,key=lambda h:(h[0],name_key(h[1]),h[3]['package_id'])):
                out.event('软件',f'{label} [{p["package_id"]}] {p["version_name"]} ({p.get("source_name","?")}) — {summary}',package=p)
            return 0
        requests=[args.name] if args.command=='info' else args.names
        packages=catalog(out,args.target_source,search=requests)
        if args.command=='info':
            p=resolve_package(packages,args.name)
            label,summary=label_for(p)
            p=dict(p,display_name=label,summary=summary)
            text='\n'.join(f'{key}: {p.get(key, "unknown")}' for key in ('name','display_name','summary','package_id','version_name','version_code','source_name','min_sdk','abis','size','source_url'))
            out.event('软件',text,package=p);return 0
        repository_plan(packages,args,out)
        return 0
    if args.command=='remove':
        pattern=r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+'
        if program=='apkm' and (args.target_source or any(not re.fullmatch(pattern,n) for n in args.names)):
            packages=catalog(out,args.target_source,search=args.names)
            resolved=[]
            for n in args.names:
                if re.fullmatch(pattern,n) and not args.target_source:
                    resolved.append(n)
                    continue
                choices=[p for p in packages.values() if n in (p['name'],p['package_id'])]
                if len(choices)>1:ambiguous(choices)
                if not choices:raise Failure(tr('需要源内名称或包名：','Expected a repository name or Android ID: ')+n,2)
                resolved.append(choices[0]['package_id'])
            args.names=resolved
        args.names=list(dict.fromkeys(args.names))
        for name in args.names:
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+',name):raise Failure('Invalid Android package ID: '+name,2)
        if args.simulate:
            for name in args.names:out.event('计划',tr('卸载 ','Remove ')+name+tr(' 及其数据',' and its data'),package_id=name)
            return 0
        if not args.yes:
            if args.json or not sys.stdin.isatty():raise Failure(tr('卸载需要 --yes 或交互确认','Uninstall requires --yes or interactive confirmation'),2)
            if input(tr('确认卸载应用及数据：','Uninstall apps and their data: ')+', '.join(args.names)+tr('？输入 yes 确认：','? Type yes: '))!='yes':raise Failure(tr('已取消','Cancelled'),1)
        if program=='apkm':
            invoke_apkg(args.names,args,out,operation='remove')
            return 0
    backend=Backend(args,out)
    if args.command=='doctor':
        sdk,abis=backend.device_info();out.event('检查',f'API {sdk}，ABI {", ".join(abis)}',sdk=sdk,abis=abis)
    elif args.command=='list':
        if args.system or args.user_apps:
            result=backend.shell(['pm','list','packages','-s' if args.system else '-3']).stdout
            packages=[line[8:] for line in result.splitlines() if line.startswith('package:')]
        else:packages=backend.installed()
        for package in packages:
            if fnmatch.fnmatchcase(package,args.pattern):out.event('应用',package,package_id=package)
    elif args.command=='info':
        version=backend.version(args.name)
        if version is None:raise Failure(tr('应用不存在或无法读取版本','App absent or version unavailable'),5)
        paths=[line.removeprefix('package:') for line in backend.shell(['pm','path',args.name]).stdout.splitlines() if line.startswith('package:')]
        out.event('应用',f'{args.name} versionCode={version}\n'+'\n'.join(paths),package_id=args.name,version_code=version,apk_paths=paths)
    elif args.command=='install':
        for name in args.names:
            path=Path(name).expanduser()
            expected=args.expected
            if path.suffix.lower().lstrip('.') in ARCHIVE_FORMATS:
                item=install_archive(path,backend,out,args.bundletool,expected)
            else:
                check_apk(path)
                item=apk_metadata(path)
                check_identity(item,expected)
                backend.install(path)
                if backend.version(item['package'])!=item['version']:
                    raise Failure(tr('安装后版本确认失败','Installed version mismatch'),5)
            record(backend,expected[2] if expected else 'install',item['package'],item['version'],expected[3] if expected else None)
    elif args.command=='remove':
        for name in args.names:backend.remove(name)
    return 0

if __name__=='__main__':
    sys.exit(main())
