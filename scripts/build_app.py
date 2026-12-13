from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[1]
inv=json.loads((ROOT/'docs/ASSET_INVENTORY.json' if (ROOT/'docs/ASSET_INVENTORY.json').exists() else ROOT/'ASSET_INVENTORY.json').read_text())
for f in inv['files']:
    data=(ROOT/'prototype'/f['path']).read_bytes()
    if len(data)!=f['size'] or hashlib.sha256(data).hexdigest()!=f['sha256']:
        raise SystemExit('Original asset differs: '+f['path'])
s=(ROOT/'prototype/index.html').read_text()
css=(ROOT/'src/programs.css').read_text()
js=(ROOT/'src/programs.js').read_text()
desk_css=(ROOT/'src/desk_interactions.css').read_text()
desk_js=(ROOT/'src/desk_interactions.js').read_text()
needle="if(editor){c.append(make('h3','','콘텐츠 관리'))"
assert js.count(needle)==1, 'Settings hook changed'
js=js.replace(needle,"window.BEIX_DESK?.settings(c);"+needle,1)
assert '</style>' in s and '</script></html>' in s
old='function careSpeak(id,key){if(!care.dialogue)return;'
new=old+'if(window.BEIX_DIALOGUE){window.BEIX_DIALOGUE.trigger({id,key,body,roomKey,paired:!!pair});return;}'
assert s.count(old)==1, 'V7 dialogue hook changed'
s=s.replace(old,new,1)
s=s.replace('</style>', '</style><style>'+css+'\n'+desk_css+'</style>',1).replace('</script></html>','</script><script>'+js+'</script><script>'+desk_js+'</script></html>',1)
(ROOT/'dist').mkdir(exist_ok=True)
(ROOT/'dist/index.html').write_text(s,encoding='utf-8')
print('Verified',len(inv['files']),'original files; built dist/index.html')
