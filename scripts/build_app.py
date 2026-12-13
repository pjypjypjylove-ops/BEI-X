from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[1]
inv=json.loads((ROOT/'docs/ASSET_INVENTORY.json' if (ROOT/'docs/ASSET_INVENTORY.json').exists() else ROOT/'ASSET_INVENTORY.json').read_text())
for f in inv['files']:
    data=(ROOT/'prototype'/f['path']).read_bytes()
    if len(data)!=f['size'] or hashlib.sha256(data).hexdigest()!=f['sha256']:
        raise SystemExit('Original asset differs: '+f['path'])
s=(ROOT/'prototype/index.html').read_text()
# Retire the prototype's direct upstream weather request and its old local-clock timers.
a=s.index('let weatherSeq=0;async function changeWeather()')
b=s.index("document.querySelector('#time').onchange=time;",a)
s=s[:a]+"function changeWeather(){let n=document.querySelector('#weather').value;if(n!=='auto')showWeather(n)}\n"+s[b:]
old_timer="time();changeWeather();setInterval(time,60000);setInterval(()=>{if(document.querySelector('#weather').value==='auto')changeWeather()},900000);"
assert s.count(old_timer)==1, 'V7 weather timer changed'
s=s.replace(old_timer,'time();changeWeather();',1)
css=(ROOT/'src/programs.css').read_text()
js=(ROOT/'src/programs.js').read_text()
desk_css=(ROOT/'src/desk_interactions.css').read_text()
desk_js=(ROOT/'src/desk_interactions.js').read_text()
env_js=(ROOT/'src/environment.js').read_text()
design_js=(ROOT/'src/design.js').read_text()
design_css=(ROOT/'src/design.css').read_text()
start=js.index("for(const [id,label] of [['time','시간']")
end=js.index('const fx=check',start)
js=js[:start]+"window.BEIX_ENVIRONMENT?.settings(c,editor,typeof api==='function'?api:null);"+js[end:]
needle="if(editor){c.append(make('h3','','콘텐츠 관리'))"
assert js.count(needle)==1, 'Settings hook changed'
js=js.replace(needle,"window.BEIX_DESK?.settings(c);window.BEIX_DESIGN?.settings(c,editor,typeof api==='function'?api:null);"+needle,1)
assert '</style>' in s and '</script></html>' in s
old='function careSpeak(id,key){if(!care.dialogue)return;'
new=old+'if(window.BEIX_DIALOGUE){window.BEIX_DIALOGUE.trigger({id,key,body,roomKey,paired:!!pair});return;}'
assert s.count(old)==1, 'V7 dialogue hook changed'
s=s.replace(old,new,1)
s=s.replace('</style>', '</style><style>'+css+'\n'+desk_css+'\n'+design_css+'</style>',1).replace('</script></html>','</script><script>'+js+'</script><script>'+desk_js+'</script><script>'+env_js+'</script><script>'+design_js+'</script></html>',1)
(ROOT/'dist').mkdir(exist_ok=True)
(ROOT/'dist/index.html').write_text(s,encoding='utf-8')
print('Verified',len(inv['files']),'original files; built dist/index.html')
