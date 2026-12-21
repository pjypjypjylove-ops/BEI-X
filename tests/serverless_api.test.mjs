import test from 'node:test';
import assert from 'node:assert/strict';
import {createApi} from '../serverless/api.mjs';
import {PostgresStore,guestView} from '../serverless/postgres-store.mjs';
import {ApiError,passwordHash,verifyPassword,sha256,randomSession} from '../serverless/security.mjs';

const origin='https://beix.test';
const token=randomSession();
const id='0123456789abcdef01234567';
const secretText='비공개 본문';
const media=Buffer.from('synthetic file');
const digest=sha256(media);
const mediaPath='/api/media/image/'+digest;
const publicRow={id,nickname:'테스트',secret:true,body:secretText,reply:'비공개 답변',status:'public',created:'2026-12-21T00:00:00Z',salt:'private',hash:'private'};
const config={beili:'실험 기록 담당',x:'장치 담당',relationship:'동료',reference:''};
function fake(){
  const calls=[];
  const s={
    async session(t){return t===token;},
    async login(p,peer){calls.push(['login',p,peer]);if(p!=='synthetic password')throw new ApiError(401,'로그인 실패');return token;},
    async logout(t){calls.push(['logout',t]);},
    async site(admin){return {revision:1,public:{dialogue:[]},...(admin?{draft:{private:secretText}}:{})};},
    async design(admin){return {revision:0,public:{},...(admin?{draft:{}}:{})};},
    async environment(){return {time:'night',weather:'rain',city:'37.57,126.98'};},
    async saveEnvironment(v){calls.push(['env',v]);return v;},
    async listGuests(p){calls.push(['page',p]);return {entries:[guestView(publicRow)],more:false};},
    async adminGuests(){return {entries:[guestView(publicRow,{admin:true})],approval:true};},
    async guestSettings(v){calls.push(['settings',v]);return {ok:true};},
    async moderateGuest(v){calls.push(['moderate',v]);return {ok:true};},
    async guestCreate(v,peer){calls.push(['create',v,peer]);return guestView(publicRow,{owner:true});},
    async guestAction(action,v,peer){calls.push([action,v,peer]);if(v.password!=='synthetic password')throw new ApiError(403,'비밀번호 오류');return action==='read'?guestView(publicRow,{owner:true}):{ok:true};},
    async publicMedia(path,admin){if(path!==mediaPath||!admin)throw new ApiError(404,'not found');return {data:media,mime:'image/png'};},
    async dialogueState(){return {revision:1,config,history:[],remaining:20};},
    async saveDialogue(v){calls.push(['config',v]);return {revision:2,config:v.config,history:[],remaining:20};},
    async clearDialogue(){calls.push(['clear']);return {ok:true};},
    async throttle(...args){calls.push(['throttle',...args]);},
  };
  return {handle:createApi({store:s,origin,maxBody:16384}),calls};
}
function req(path,{method='GET',body,admin=false,headers={},url=origin}={}){
  return new Request(url+path,{
    method,headers:{...(method==='GET'?{}:{'Content-Type':'application/json','X-BEIX-Request':'1','Origin':origin}),...(admin?{Cookie:'beix_session='+token}:{}),...headers},
    ...(method==='GET'?{}:{body:typeof body==='string'?body:JSON.stringify(body??{})})
  });
}
test('scrypt hashes are compatible with Python existing password hashes',async()=>{
  const salt='0123456789abcdef0123456789abcdef', hash='089b07b1f2a2d6fc4ce3bb77fb890ea14996fc5bfc19db67474ff69d04087ddde554826ae92ad4f3cbaa5af01023d8152f12536c9808c6170b9c1bfa92d3cfa6';
  assert.equal(await passwordHash('테스트 password!',salt),hash);
  assert.equal(await verifyPassword('테스트 password!',{salt,hash}),true);
  assert.equal(await verifyPassword('wrong password!',{salt,hash}),false);
});
test('canonical HTTPS origin, same-origin write and size gates',async()=>{
  const {handle,calls}=fake();
  assert.equal((await handle(req('/api/login',{method:'POST',url:'https://evil.test'}))).status,403);
  assert.equal((await handle(req('/api/login',{method:'POST',headers:{Origin:'https://evil.test'}}))).status,403);
  assert.equal((await handle(req('/api/login',{method:'POST',headers:{'X-BEIX-Request':'0'}}))).status,403);
  assert.equal((await handle(req('/api/login',{method:'POST',headers:{'Content-Type':'text/plain'}}))).status,415);
  assert.equal((await handle(req('/api/login',{method:'POST',body:'x'.repeat(16385)}))).status,413);
  assert.equal((await handle(req('/api/login',{method:'POST',body:'{bad'}))).status,400);
  assert.equal(calls.length,0);
});
test('login sets secure session cookie; logout clears; duplicated cookie rejected',async()=>{
  const {handle,calls}=fake();
  const r=await handle(req('/api/login',{method:'POST',body:{password:'synthetic password'},headers:{'X-Forwarded-For':'fake'}}),{peer:'trusted-peer'});
  assert.equal(r.status,200);
  assert.match(r.headers.get('set-cookie'),/HttpOnly; Secure; SameSite=Strict; Max-Age=28800/);
  assert.deepEqual(calls[0],['login','synthetic password','trusted-peer']);
  assert.equal((await (await handle(req('/api/session',{admin:true}))).json()).authenticated,true);
  assert.equal((await (await handle(req('/api/session',{headers:{Cookie:'beix_session='+token+'; beix_session='+token}}))).json()).authenticated,false);
  const out=await handle(req('/api/logout',{method:'POST',admin:true}));
  assert.match(out.headers.get('set-cookie'),/Max-Age=0/);
});
test('public site never returns draft; administrator routes require login',async()=>{
  const {handle}=fake();
  const r=await handle(req('/api/public/site',{admin:true}));
  assert.equal(r.headers.get('cache-control'),'no-store');
  assert.equal(r.headers.get('x-content-type-options'),'nosniff');
  assert.equal((await r.json()).draft,undefined);
  assert.equal((await handle(req('/api/admin/site'))).status,401);
  assert.equal((await (await handle(req('/api/admin/site',{admin:true}))).json()).draft.private,secretText);
  assert.equal((await handle(req('/api/admin/site',{method:'PUT',admin:true}))).status,503);
});
test('secret guest body, reply, password metadata hidden from visitors',async()=>{
  const {handle}=fake();
  const r=await (await handle(req('/api/guestbook'))).json();
  assert.equal(r.entries[0].body,null);
  assert.equal(r.entries[0].reply,'');
  assert.equal(r.entries[0].hash,undefined);
  assert.equal(r.entries[0].salt,undefined);
  assert.equal(guestView({...publicRow,status:'pending'}),null);
  const admin=await (await handle(req('/api/admin/guestbook',{admin:true}))).json();
  assert.equal(admin.entries[0].body,secretText);
  assert.equal(admin.entries[0].hash,undefined);
});
test('guest creation and owner edit/read/delete validate payloads',async()=>{
  const {handle,calls}=fake();
  const good={nickname:'  테스트 ',body:'  내용 ',password:'synthetic password',secret:true};
  assert.equal((await handle(req('/api/guestbook',{method:'POST',body:{...good,password:'short'}}))).status,400);
  assert.equal((await handle(req('/api/guestbook',{method:'POST',body:good}),{peer:'peer'})).status,201);
  assert.equal(calls[0][1].nickname,'테스트');
  assert.equal(calls[0][1].body,'내용');
  assert.equal((await handle(req('/api/guestbook/read',{method:'POST',body:{id,password:'wrong password'}}))).status,403);
  assert.equal((await (await handle(req('/api/guestbook/read',{method:'POST',body:{id,password:'synthetic password'}}))).json()).body,secretText);
  assert.equal((await handle(req('/api/guestbook/edit',{method:'POST',body:{id,password:'synthetic password',body:' '}}))).status,400);
  assert.equal((await handle(req('/api/guestbook/delete',{method:'POST',body:{id,password:'synthetic password'}}))).status,200);
});
test('moderation and environment writes require authorization and valid choices',async()=>{
  const {handle}=fake();
  assert.equal((await handle(req('/api/admin/guestbook/settings',{method:'POST',body:{approval:true}}))).status,401);
  assert.equal((await handle(req('/api/admin/guestbook/moderate',{method:'POST',admin:true,body:{id,status:'fake',reply:''}}))).status,400);
  assert.equal((await handle(req('/api/admin/guestbook/moderate',{method:'POST',admin:true,body:{id,status:'hidden',reply:''}}))).status,200);
  assert.equal((await handle(req('/api/admin/environment',{method:'PUT',admin:true,body:{time:'night',weather:'rain',city:'private'}}))).status,400);
  assert.equal((await handle(req('/api/admin/environment',{method:'PUT',admin:true,body:{time:'night',weather:'rain',city:'37.57,126.98'}}))).status,200);
});
test('private media requires admin and byte ranges are bounded',async()=>{
  const {handle}=fake();
  assert.equal((await handle(req(mediaPath))).status,404);
  const r=await handle(req(mediaPath,{admin:true,headers:{Range:'bytes=0-2'}}));
  assert.equal(r.status,206);assert.equal(await r.text(),'syn');
  assert.equal(r.headers.get('content-range'),`bytes 0-2/${media.length}`);
  assert.equal((await handle(req(mediaPath,{admin:true,headers:{Range:'bytes=999-1000'}}))).status,416);
  assert.equal((await handle(req(mediaPath,{admin:true,headers:{Range:'bytes=0-1,2-3'}}))).status,416);
});
test('manual dialogue prompt/import available only to admin; direct AI stays off',async()=>{
  const {handle,calls}=fake();
  assert.equal((await handle(req('/api/admin/dialogue-ai/prompt',{method:'POST'}))).status,401);
  const state=await (await handle(req('/api/admin/dialogue-ai',{admin:true}))).json();assert.equal(state.enabled,false);
  const p=await handle(req('/api/admin/dialogue-ai/prompt',{method:'POST',admin:true,body:{kind:'pair',situation:'실험 일지 작성',previous:''}}));
  assert.match((await p.json()).prompt,/platonic/);
  const raw=JSON.stringify({lines:[{speaker:'beili',text:'기록 완료.'}]});
  assert.equal((await handle(req('/api/admin/dialogue-ai/import',{method:'POST',admin:true,body:{kind:'x',text:raw}}))).status,400);
  assert.equal((await (await handle(req('/api/admin/dialogue-ai/import',{method:'POST',admin:true,body:{kind:'beili',text:raw}}))).json()).lines[0].text,'기록 완료.');
  assert.equal((await handle(req('/api/admin/dialogue-ai/generate',{method:'POST',admin:true}))).status,503);
  assert.ok(calls.some(c=>c[0]==='throttle'));
});
test('database adapter transaction commits, rolls back and releases connections',async()=>{
  const queries=[];let released=0;
  const c={async query(sql){queries.push(sql);return {rows:[]};},release(){released++;}};
  const s=new PostgresStore({query:c.query,async connect(){return c;}});
  assert.equal(await s.transaction(async()=>42),42);
  assert.deepEqual(queries,['BEGIN','COMMIT']);
  await assert.rejects(s.transaction(async()=>{throw Error('synthetic failure');}),/synthetic failure/);
  assert.deepEqual(queries,['BEGIN','COMMIT','BEGIN','ROLLBACK']);
  assert.equal(released,2);
});
test('database adapter public queries omit draft and hide disabled lines',async()=>{
  const queries=[];
  const s=new PostgresStore({async connect(){throw Error('not needed');},async query(sql){queries.push(sql);return {rows:[{revision:'2',public:{deleted:[{}],dialogue:[{enabled:true},{enabled:false}]}}]};}});
  const result=await s.site(false);
  assert.deepEqual(result,{revision:2,public:{deleted:[],dialogue:[{enabled:true}]}});
  assert.doesNotMatch(queries[0],/draft/);
});
test('database adapter verifies stored media chunks before returning bytes',async()=>{
  const data=Buffer.from('synthetic media'),hash=sha256(data),path='/api/media/image/'+hash;
  let corrupt=false;
  const pool={async connect(){throw Error('not needed');},async query(sql){
    if(sql.includes('FROM beix_site'))return {rows:[{revision:'0',public:{deleted:[],dialogue:[],gallery:[{images:[path]}]}}]};
    if(sql.includes('FROM beix_design'))return {rows:[{revision:'0',public:{}}]};
    if(sql.includes('FROM beix_media_chunk'))return {rows:[{chunk_index:0,sha256:hash,data:corrupt?Buffer.from('tampered media!'):data}]};
    if(sql.includes('FROM beix_media'))return {rows:[{id:hash,mime:'image/png',size:data.length}]};
    throw Error('unexpected SQL');
  }};
  const store=new PostgresStore(pool);
  assert.deepEqual((await store.publicMedia(path,false)).data,data);
  await assert.rejects(store.publicMedia('/api/media/image/'+'a'.repeat(64),false),e=>e.status===404);
  corrupt=true;await assert.rejects(store.publicMedia(path,false),/Invalid media chunk/);
});
test('database rate ledger uses a transaction, hashed peer and category lock',async()=>{
  const queries=[];let count=0;
  const client={async query(sql,args=[]){queries.push([sql,args]);if(sql.includes('COUNT'))return {rows:[{n:String(count)}]};return {rows:[]};},release(){}};
  const store=new PostgresStore({query:client.query,async connect(){return client;}},{clock:()=>10});
  await store.throttle('login','203.0.113.1',8,300);
  const inserts=queries.find(x=>x[0].startsWith('INSERT'));
  assert.equal(inserts[1][0],'login:'+sha256('203.0.113.1'));
  assert.equal(inserts[1][2],310);
  assert.ok(queries.some(x=>x[0].includes('pg_advisory_xact_lock')));
  count=8;await assert.rejects(store.throttle('login','203.0.113.1',8,300),e=>e.status===429);
  assert.equal(queries.at(-1)[0],'ROLLBACK');
});
