/* Unit-level UI state test with fake DOM and API; not a browser layout test. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const source=readFileSync(new URL('../src/dialogue_ai.js', import.meta.url),'utf8');
class Elem{
 constructor(tag,content=''){this.tag=tag;this.textContent=content;this.children=[];this.dataset={};this.style={};this.value='';this.events={};this.isConnected=true;this.disabled=false}
 append(...children){for(const child of children){child.parentElement=this;this.children.push(child)}}
 insertBefore(child,before){child.parentElement=this;this.children.splice(this.children.indexOf(before),0,child)}
 replaceChildren(...children){this.children=[];this.append(...children)}
 addEventListener(type,fn){this.events[type]=fn}
 focus(){this.focused=true} select(){this.selected=true}
}
function setup(){
 const root=new Elem('main'), calls=[], copied=[], failures=[];
 let defer=null;
 const ctx={editor:true,make:(tag,cls,text)=>new Elem(tag,text),note:(node,text)=>node.append(new Elem('p',text)),
  textField:(parent,label,value)=>{const wrap=new Elem('label',label),field=new Elem('textarea');field.value=value;parent.append(wrap);wrap.append(field);return field},
  selectField:(parent,label,values,value)=>{const field=new Elem('select',label);field.value=value;parent.append(field);return field},
  btn:(text,click)=>Object.assign(new Elem('button',text),{click}),
  safe:async fn=>{try{await fn()}catch(e){failures.push(e.message)}},
  api:async (path,method,body)=>{calls.push({path,method,body});
    if(path.endsWith('/prompt'))return defer?await defer:{prompt:'Output only JSON: '+body.situation};
    return {enabled:false,remaining:20,limit:20,revision:0,config:{beili:'',x:'',relationship:'',reference:''},history:[]}},
  navigator:{clipboard:{writeText:async value=>copied.push(value)}},
  msg:()=>{},clone:structuredClone,
 };
 vm.createContext(ctx);vm.runInContext(source,ctx);ctx.dialogueAI(root);
 const all=node=>[node,...node.children.flatMap(all)];
 const button=text=>all(root).find(e=>e.tag==='button'&&e.textContent===text);
 const field=text=>all(root).find(e=>e.tag==='label'&&e.textContent===text)?.children[0];
 return {root,calls,copied,failures,ctx,button,field,delay:p=>defer=p};
}
const ready=()=>new Promise(resolve=>setImmediate(resolve));
test('prompt is opt-in, copy works and changed input clears selection',async()=>{
 const t=setup();await ready();const field=t.field('상황 / 작가의 연출 요청'),output=t.field('복사할 AI 요청문');
 assert.equal(output.parentElement.style.display,'none');
 assert.equal(t.button('요청문 복사').disabled,true);
 field.value='연구실';await t.button('AI 요청문 만들기').click();
 assert.equal(output.value,'Output only JSON: 연구실');
 assert.equal(output.parentElement.style.display,'');
 assert.equal(t.button('요청문 복사').disabled,false);
 await t.button('요청문 복사').click();
 assert.deepEqual(t.copied,['Output only JSON: 연구실']);
 assert.equal(t.calls.filter(c=>c.path.endsWith('/prompt')).length,1);
 assert.equal(t.calls.some(c=>c.path.endsWith('/generate')),false);
 field.value='새 상황';field.events.input();
 assert.equal(output.value,'');assert.equal(t.button('요청문 복사').disabled,true);
 assert.deepEqual(t.failures,[]);
});
test('late prompt never replaces a changed situation; manual clipboard fallback',async()=>{
 const t=setup();await ready();const field=t.field('상황 / 작가의 연출 요청'),output=t.field('복사할 AI 요청문');
 let finish;t.delay(new Promise(resolve=>finish=resolve));
 field.value='old';const request=t.button('AI 요청문 만들기').click();field.value='new';field.events.input();
 finish({prompt:'stale'});await request;
 assert.equal(output.value,'');
 t.delay(null);await t.button('AI 요청문 만들기').click();
 t.ctx.navigator.clipboard.writeText=async()=>{throw Error('blocked')};
 await t.button('요청문 복사').click();
 assert.equal(output.selected,true);assert.equal(output.value,'Output only JSON: new');
 assert.deepEqual(t.failures,[]);
});
