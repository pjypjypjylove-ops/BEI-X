// Shared cloud security primitives. No external credentials or network calls.
import { createHash, randomBytes, scrypt, timingSafeEqual } from 'node:crypto';
import { promisify } from 'node:util';

const scryptAsync = promisify(scrypt);
export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}
export function require(ok, message = '잘못된 요청입니다.', status = 400) {
  if (!ok) throw new ApiError(status, message);
}
export const sha256 = value => createHash('sha256').update(value).digest('hex');
export const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value);
export const exact = (value, keys) => isObject(value) && Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value,k));
export const length = value => [...value].length;
export const passwordOK = value => typeof value === 'string' && length(value) >= 10 && length(value) <= 128;
export const guestID = value => typeof value === 'string' && /^[a-f0-9]{24}$/.test(value);
export async function passwordHash(password, saltHex) {
  require(passwordOK(password) && typeof saltHex === 'string' && /^[a-f0-9]{32}$/.test(saltHex));
  return (await scryptAsync(password, Buffer.from(saltHex, 'hex'), 64, {N:16384,r:8,p:1,maxmem:32*1024*1024})).toString('hex');
}
export async function verifyPassword(password, row) {
  if (!passwordOK(password) || !row || typeof row.hash !== 'string' || !/^[a-f0-9]{128}$/.test(row.hash) || !/^[a-f0-9]{32}$/.test(row.salt)) return false;
  const hash = await passwordHash(password,row.salt);
  return timingSafeEqual(Buffer.from(hash,'hex'),Buffer.from(row.hash,'hex'));
}
export async function newPassword(password) {
  require(passwordOK(password),'비밀번호는 10~128자입니다.');
  const salt=randomBytes(16).toString('hex');
  return {salt,hash:await passwordHash(password,salt)};
}
export const randomGuestID=()=>randomBytes(12).toString('hex');
export const randomSession=()=>randomBytes(32).toString('base64url');
export function readSession(headers) {
  const values=(headers.get('cookie')||'').split(';').map(x=>x.trim()).filter(x=>x.startsWith('beix_session='));
  if(values.length!==1)return '';
  const token=values[0].slice('beix_session='.length);
  return /^[a-zA-Z0-9_-]{43}$/.test(token)?token:'';
}
export const sessionCookie=(token='')=>`beix_session=${token}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=${token?28800:0}`;
export function canonicalOrigin(value) {
  let url;
  try {url=new URL(value);} catch { throw new Error('Explicit HTTPS origin required'); }
  if(url.protocol!=='https:'||url.origin!==value||url.username||url.password||url.port||!url.hostname.includes('.'))throw new Error('Explicit canonical HTTPS origin required');
  return url.origin;
}
const HEADERS = {
  'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff',
  'Referrer-Policy':'no-referrer', 'X-Frame-Options':'DENY',
  'Strict-Transport-Security':'max-age=31536000',
  'Content-Security-Policy':"default-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
};
export function response(status, data, more={}) {
  return new Response(JSON.stringify(data), {status,headers:{...HEADERS,'Content-Type':'application/json; charset=utf-8',...more}});
}
export function binaryResponse(status,raw,mime,more={}) {
  return new Response(raw,{status,headers:{...HEADERS,'Content-Type':mime,...more}});
}
export async function readJSON(request, origin, limit=1024*1024) {
  require(request.headers.get('origin')===origin && request.headers.get('x-beix-request')==='1','요청 출처 오류',403);
  require((request.headers.get('content-type')||'').split(';')[0].trim().toLowerCase()==='application/json','JSON 필요',415);
  const len=request.headers.get('content-length');
  if(len!==null)require(/^[0-9]{1,10}$/.test(len)&&Number(len)>0&&Number(len)<=limit,'요청 크기 초과',413);
  require(request.body,'JSON 필요');
  const reader=request.body.getReader(), chunks=[];let size=0;
  try{
    while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>limit){await reader.cancel().catch(()=>{});throw new ApiError(413,'요청 크기 초과');}chunks.push(Buffer.from(value));}
  }finally{reader.releaseLock();}
  require(size>0 && (len===null||Number(len)===size),'JSON 오류');
  try{return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks)));}
  catch {throw new ApiError(400,'JSON 오류');}
}
