// PostgreSQL adapter. A reviewed server-side pool must be explicitly injected.
// No connection on import, no environment secret handling, no browser DB access.
import { require, sha256, verifyPassword, newPassword, randomGuestID, randomSession, guestID } from './security.mjs';

function one(result){return result.rows[0]??null;}
function revision(value){const n=Number(value);if(!Number.isSafeInteger(n)||n<0)throw Error('Invalid DB revision');return n;}
function timestamp(value){return new Date(value).toISOString();}
export function guestView(row,{admin=false,owner=false}={}){
  if(!row||(!admin&&!owner&&row.status!=='public'))return null;
  const allowed=admin||owner||!row.secret;
  return {id:row.id,nickname:row.nickname,body:allowed?row.body:null,secret:!!row.secret,status:row.status,reply:allowed?row.reply:'',created:timestamp(row.created)};
}
export class PostgresStore {
  constructor(pool,{clock=()=>Math.floor(Date.now()/1000)}={}){
    if(!pool||typeof pool.query!=='function'||typeof pool.connect!=='function')throw Error('Server-side PostgreSQL pool required');
    this.pool=pool;this.clock=clock;
  }
  async transaction(fn){
    const c=await this.pool.connect();
    try{await c.query('BEGIN');const result=await fn(c);await c.query('COMMIT');return result;}
    catch(e){try{await c.query('ROLLBACK');}catch{}throw e;}
    finally{c.release();}
  }
  async throttle(category,peer,limit,seconds){
    // Advisory lock serializes count + insert across serverless instances.
    // Only host-supplied peer metadata is accepted; missing peer shares a bucket.
    const bucket=category+':'+sha256(String(peer||'unknown')),all=category+':all',now=this.clock();
    await this.transaction(async c=>{
      await c.query('SELECT pg_advisory_xact_lock(hashtext($1))',['beix-rate:'+category]);
      await c.query('DELETE FROM beix_rate_hits WHERE expires <= $1',[now]);
      const count=async label=>Number(one(await c.query('SELECT COUNT(*) AS n FROM beix_rate_hits WHERE bucket=$1',[label])).n);
      require(await count(bucket)<limit && await count(all)<limit*10,'요청이 너무 많습니다. 잠시 후 다시 시도하세요.',429);
      await c.query('INSERT INTO beix_rate_hits (bucket,expires) VALUES ($1,$3),($2,$3)',[bucket,all,now+seconds]);
    });
  }
  async session(token){
    if(!token)return false;
    return !!one(await this.pool.query('SELECT 1 FROM beix_sessions WHERE token=$1 AND expires>$2',[sha256(token),this.clock()]));
  }
  async login(password,peer){
    await this.throttle('login',peer,8,300);
    const row=one(await this.pool.query('SELECT salt,hash FROM beix_admin WHERE id=1'));
    require(await verifyPassword(password,row),'로그인 실패',401);
    const token=randomSession(),now=this.clock();
    await this.transaction(async c=>{
      await c.query('DELETE FROM beix_sessions WHERE expires <= $1',[now]);
      await c.query('INSERT INTO beix_sessions (token,expires) VALUES ($1,$2)',[sha256(token),now+28800]);
    });
    return token;
  }
  async logout(token){if(token)await this.pool.query('DELETE FROM beix_sessions WHERE token=$1',[sha256(token)]);}
  async initializeAdmin(password){
    // Offline trusted operator only; intentionally not exposed as an HTTP route.
    const {salt,hash}=await newPassword(password);
    await this.transaction(async c=>{
      const result=await c.query('INSERT INTO beix_admin (id,salt,hash) VALUES (1,$1,$2) ON CONFLICT (id) DO NOTHING',[salt,hash]);
      require(result.rowCount===1,'이미 설정됨',409);
    });
  }
  async site(admin=false){
    const result=one(await this.pool.query(admin?'SELECT revision,draft,public FROM beix_site WHERE id=1':'SELECT revision,public FROM beix_site WHERE id=1'));
    if(!result)throw Error('Site not initialized');
    const pub=structuredClone(result.public);
    if(!admin){pub.deleted=[];pub.dialogue=pub.dialogue.filter(x=>x.enabled);}
    return {revision:revision(result.revision),...(admin?{draft:result.draft}:{}),public:pub};
  }
  async design(admin=false){
    const row=one(await this.pool.query(admin?'SELECT revision,draft,public FROM beix_design WHERE id=1':'SELECT revision,public FROM beix_design WHERE id=1'));
    if(!row)throw Error('Design not initialized');
    return {revision:revision(row.revision),...(admin?{draft:row.draft}:{}),public:row.public};
  }
  async environment(){const row=one(await this.pool.query('SELECT config FROM beix_environment WHERE id=1'));if(!row)throw Error('Environment not initialized');return row.config;}
  async saveEnvironment(config){const r=await this.pool.query('UPDATE beix_environment SET config=$1::jsonb WHERE id=1',[JSON.stringify(config)]);if(r.rowCount!==1)throw Error('Environment not initialized');return config;}
  async dialogueState(){
    const row=one(await this.pool.query('SELECT revision,config,history,day,used FROM beix_dialogue_ai WHERE id=1'));
    if(!row)throw Error('Dialogue not initialized');
    const today=new Date(this.clock()*1000).toISOString().slice(0,10);
    return {revision:revision(row.revision),config:row.config,history:row.history,remaining:20-(row.day===today?row.used:0)};
  }
  async saveDialogue({revision:rev,config}){
    const r=await this.pool.query('UPDATE beix_dialogue_ai SET revision=revision+1,config=$1::jsonb WHERE id=1 AND revision=$2',[JSON.stringify(config),rev]);
    require(r.rowCount===1,'다른 설정이 저장되었습니다.',409);
    return this.dialogueState();
  }
  async clearDialogue(){const r=await this.pool.query("UPDATE beix_dialogue_ai SET history='[]'::jsonb WHERE id=1");if(r.rowCount!==1)throw Error('Dialogue not initialized');return {ok:true};}
  async publicMedia(path,admin=false){
    const match=/^\/api\/media\/(image|audio)\/([a-f0-9]{64})$/.exec(path);
    require(match,'파일을 찾을 수 없습니다.',404);
    function includes(v){if(typeof v==='string')return v===path;if(v&&typeof v==='object')return Object.values(v).some(includes);return false;}
    if(!admin){
      const site=await this.site(false),design=await this.design(false);
      require(includes(site.public)||includes(design.public),'파일을 찾을 수 없습니다.',404);
    }
    const meta=one(await this.pool.query('SELECT id,mime,size FROM beix_media WHERE id=$1',[match[2]]));
    require(meta&&meta.mime.startsWith(match[1]+'/'),'파일을 찾을 수 없습니다.',404);
    if(!Number.isInteger(meta.size)||meta.size<1||meta.size>8388608)throw Error('Invalid media size');
    const result=await this.pool.query('SELECT chunk_index,sha256,data FROM beix_media_chunk WHERE media_id=$1 ORDER BY chunk_index',[meta.id]);
    const chunks=result.rows;
    if(chunks.length!==Math.ceil(meta.size/524288))throw Error('Invalid media chunk count');
    for(let i=0;i<chunks.length;i++){
      const row=chunks[i];const expected=Math.min(524288,meta.size-i*524288);
      if(row.chunk_index!==i||!Buffer.isBuffer(row.data)||row.data.length!==expected||sha256(row.data)!==row.sha256)throw Error('Invalid media chunk');
    }
    const data=Buffer.concat(chunks.map(row=>row.data));
    if(sha256(data)!==meta.id)throw Error('Invalid media digest');
    return {data,mime:meta.mime};
  }
  async listGuests(page){const result=await this.pool.query("SELECT id,nickname,body,secret,status,reply,created FROM beix_guest WHERE status='public' ORDER BY created DESC,id DESC LIMIT 11 OFFSET $1",[page*10]);return {entries:result.rows.slice(0,10).map(r=>guestView(r)),more:result.rows.length>10};}
  async adminGuests(){
    const result=await this.pool.query('SELECT id,nickname,body,secret,status,reply,created FROM beix_guest ORDER BY created DESC,id DESC LIMIT 500');
    const settings=one(await this.pool.query('SELECT approval FROM beix_settings WHERE id=1'));if(!settings)throw Error('Guest settings not initialized');
    return {entries:result.rows.map(r=>guestView(r,{admin:true})),approval:settings.approval};
  }
  async guestCreate({nickname,body,password,secret},peer){
    await this.throttle('post',peer,5,60);const {salt,hash}=await newPassword(password),id=randomGuestID();
    const row=await this.transaction(async c=>{
      const settings=one(await c.query('SELECT approval FROM beix_settings WHERE id=1 FOR SHARE'));if(!settings)throw Error('Guest settings not initialized');
      return one(await c.query('INSERT INTO beix_guest (id,nickname,body,secret,salt,hash,status,reply,created) VALUES ($1,$2,$3,$4,$5,$6,$7,\'\',now()) RETURNING id,nickname,body,secret,status,reply,created',[id,nickname,body,secret,salt,hash,settings.approval?'pending':'public']));
    });
    return guestView(row,{owner:true});
  }
  async guestAction(action,{id,password,body},peer){
    require(guestID(id));await this.throttle('owner',peer,12,300);
    return this.transaction(async c=>{
      const row=one(await c.query('SELECT * FROM beix_guest WHERE id=$1 FOR UPDATE',[id]));
      require(row,'글을 찾을 수 없습니다.',404);
      require(await verifyPassword(password,row),'비밀번호가 일치하지 않습니다.',403);
      require(row.status!=='deleted','삭제된 글',404);
      if(action==='read')return guestView(row,{owner:true});
      if(action==='edit')await c.query('UPDATE beix_guest SET body=$1 WHERE id=$2',[body,id]);
      else if(action==='delete')await c.query("UPDATE beix_guest SET status='deleted' WHERE id=$1",[id]);
      else throw Error('Invalid internal guest action');
      return {ok:true};
    });
  }
  async guestSettings(approval){const r=await this.pool.query('UPDATE beix_settings SET approval=$1 WHERE id=1',[approval]);if(r.rowCount!==1)throw Error('Guest settings not initialized');return {ok:true};}
  async moderateGuest({id,status,reply}){
    const r=await this.pool.query('UPDATE beix_guest SET status=$1,reply=$2 WHERE id=$3',[status,reply,id]);require(r.rowCount===1,'글을 찾을 수 없습니다.',404);return {ok:true};
  }
}
