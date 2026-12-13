"""Offline backup/restore of local server data, excluding admin credentials and sessions.
Stop server before running. Restore to a new directory; never overwrite the current data.
"""
import argparse, hashlib, json, os, re, sqlite3, tempfile, shutil
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server.app import Store, refs, sniff, MAX_STORAGE, MAX_FILE, SCHEMA, validate, MEDIA
from server.environment import valid_settings
from server.design import validate_design, png_size, SLOTS, REF
from server.dialogue_ai import validate_backup as validate_ai_backup

def sha(b): return hashlib.sha256(b).hexdigest()
def backup(src,dest):
    src=Path(src);dest=Path(dest)
    if not (src/'site.sqlite3').is_file():raise ValueError('No server database')
    if dest.exists():raise ValueError('Backup already exists')
    with tempfile.TemporaryDirectory() as tmp:
        snap=Path(tmp)/'site.sqlite3';original=sqlite3.connect((src/'site.sqlite3').resolve().as_uri()+'?mode=ro',uri=True);db=sqlite3.connect(snap)
        try:original.backup(db)
        finally:original.close()
        db.execute('DELETE FROM admin');db.execute('DELETE FROM sessions');db.commit();db.execute('VACUUM');rows=db.execute('SELECT id,mime,size FROM media').fetchall();db.close()
        files={'site.sqlite3':snap.read_bytes()};total=0
        for digest,mime,size in rows:
            if not re.fullmatch('[0-9a-f]{64}',digest):raise ValueError('Invalid media ID')
            b=(src/'media'/digest).read_bytes();total+=len(b)
            if len(b)!=size or size>MAX_FILE or sha(b)!=digest or not sniff(mime,b) or total>MAX_STORAGE:raise ValueError('Invalid media')
            files['media/'+digest]=b
        manifest={'format':'beix-local-backup-v1','files':{k:{'size':len(b),'sha256':sha(b)} for k,b in files.items()}}
        # Create a private file exclusively; unlink on failure.
        fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        try:
            with os.fdopen(fd,'wb') as f,ZipFile(f,'w',compression=ZIP_DEFLATED) as z:
                z.writestr('manifest.json',json.dumps(manifest));
                for k,b in files.items():z.writestr(k,b)
        except Exception:dest.unlink(missing_ok=True);raise
    return len(files)

def restore(archive,dest):
    dest=Path(dest);archive=Path(archive)
    if dest.exists():raise ValueError('Restore requires a new directory')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage=Path(tmp)/'data';stage.mkdir();(stage/'media').mkdir()
        with ZipFile(archive) as z:
            infos=z.infolist();names=[i.filename for i in infos]
            if len(names)!=len(set(names)) or len(names)>10000 or 'manifest.json' not in names or 'site.sqlite3' not in names:raise ValueError('Invalid archive entries')
            if any(n not in ('manifest.json','site.sqlite3') and not re.fullmatch(r'media/[0-9a-f]{64}',n) for n in names):raise ValueError('Unsafe archive path')
            if sum(i.file_size for i in infos)>MAX_STORAGE+64*1024*1024:raise ValueError('Archive too large')
            if z.getinfo('manifest.json').file_size>2*1024*1024 or z.getinfo('site.sqlite3').file_size>64*1024*1024:raise ValueError('Manifest or DB too large')
            m=json.loads(z.read('manifest.json'))
            if m.get('format')!='beix-local-backup-v1' or set(m['files'])!=set(names)-{'manifest.json'}:raise ValueError('Manifest mismatch')
            for n,meta in m['files'].items():
                if n.startswith('media/') and z.getinfo(n).file_size>MAX_FILE:raise ValueError('Media too large')
                b=z.read(n)
                if len(b)!=meta['size'] or sha(b)!=meta['sha256'] or (n.startswith('media/') and sha(b)!=n.split('/')[1]):raise ValueError('Checksum mismatch')
                (stage/n).write_bytes(b)
        db=sqlite3.connect((stage/'site.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
        try:
            db.execute('PRAGMA trusted_schema=OFF');db.execute('PRAGMA query_only=ON')
            with tempfile.TemporaryDirectory() as fresh:
                clean=Store(fresh);schema=clean.db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall();clean.db.close()
            found=db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
            expected=[tuple(x) for x in schema]
            legacy=[x for x in expected if x[1] not in ('environment','design')]
            predesign=[x for x in expected if x[1]!='design']
            noenv=[x for x in expected if x[1]!='environment']
            variants=(expected,legacy,predesign,noenv)
            variants=variants+tuple([x for x in v if x[1]!='dialogue_ai'] for v in variants)
            if found not in variants or db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Database schema or integrity mismatch')
            if any(x[1]=='dialogue_ai' for x in found):validate_ai_backup(db)
            if any(x[1]=='environment' for x in found):
                env=db.execute('SELECT id,config FROM environment').fetchall()
                if len(env)!=1 or env[0][0]!=1 or not valid_settings(json.loads(env[0][1])):raise ValueError('Invalid environment settings')
            if db.execute('SELECT COUNT(*) FROM admin').fetchone()[0] or db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]:raise ValueError('Credentials must not be included')
            rows=db.execute('SELECT id,mime,size FROM media').fetchall();ids={x[0] for x in rows}
            if ids!={p.name for p in (stage/'media').iterdir()}:raise ValueError('Media inventory mismatch')
            types={}
            for digest,mime,size in rows:
                b=(stage/'media'/digest).read_bytes()
                if len(b)!=size or not sniff(mime,b):raise ValueError('Media format mismatch')
                types[digest]=mime
            def media(value,kind):
                match=MEDIA.fullmatch(value)
                if not match or match[1]!=kind or not types.get(match[2],'').startswith(kind+'/'):raise ValueError('Invalid media reference')
                return value
            if any(x[1]=='design' for x in found):
                designs=db.execute('SELECT id,revision,draft,public FROM design').fetchall()
                if len(designs)!=1 or designs[0][0]!=1 or type(designs[0][1]) is not int or designs[0][1]<0:raise ValueError('Invalid design state')
                def design_media(slot,value):
                    match=REF.fullmatch(value) if isinstance(value,str) else None
                    if not match or types.get(match[1])!='image/png' or png_size((stage/'media'/match[1]).read_bytes())!=SLOTS[slot]:raise ValueError('Invalid design asset')
                    return value
                for raw in designs[0][2:]:validate_design(json.loads(raw),design_media)
            data=db.execute('SELECT revision,draft,public FROM site WHERE id=1').fetchall()
            if len(data)!=1 or type(data[0][0]) is not int or data[0][0]<0:raise ValueError('Invalid site state')
            for raw in data[0][1:]:validate(json.loads(raw),SCHEMA,media)
            if json.loads(data[0][2])['deleted']:raise ValueError('Invalid public deleted records')
        finally:db.close()
        os.chmod(stage,0o700);stage.rename(dest)
    return dest

def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True);b=sub.add_parser('backup');b.add_argument('data');b.add_argument('archive');r=sub.add_parser('restore');r.add_argument('archive');r.add_argument('new_data');a=p.parse_args()
    if a.cmd=='backup':print('Backup created:',backup(a.data,a.archive),'files')
    else:print('Restored to',restore(a.archive,a.new_data),'— initialize a new administrator with --setup')
if __name__=='__main__':main()
