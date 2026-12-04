const fs=require('fs'),vm=require('vm'),assert=require('assert');
const ctx={pages:{},esc:v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))};
vm.createContext(ctx);vm.runInContext(fs.readFileSync('static/src/crm/crm.js','utf8'),ctx);
assert.equal(ctx.crmRelationLabel({'关联ID':'101','关联名称':'测试客户甲'}),'测试客户甲（ID：101）');
assert.equal(ctx.crmRelationLabel({'关联ID':'101','关联名称':'101'}),'名称未解析（ID：101）');
for(const events of [[{}],[{message:''}],[''],null])assert.match(ctx.crmEventMarkup(events),/等待|未收到/);
assert.match(ctx.crmEventMarkup([{message:'读取44页',elapsed_seconds:5}]),/读取44页.*5秒/);
assert.match(ctx.crmEventMarkup([{text:'旧字段状态'}]),/旧字段状态/);
assert(!ctx.crmEventMarkup([{message:'<script>bad</script>'}]).includes('<script>'));
console.log('PASS: CRM progress has visible text, fallback for blank/legacy events, and escaped messages');
// Minimal DOM harness verifies deferred work and bounded rows independently of layout.
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.listeners={};this.open=false;this.scrollTop=0;this.innerHTML='';this.style={};this.body={innerHTML:''}}
 append(child){this.children.push(child)}
 addEventListener(name,callback){this.listeners[name]=callback}
 querySelector(name){if(name==='tbody')return this.body;return null}
}
ctx.document={createElement:tag=>new Element(tag)};ctx.requestAnimationFrame=callback=>callback();
const many=Array.from({length:4442},(_,i)=>({id:'ROW-'+i,description:'<script>bad</script>'}));
const list=ctx.crmVirtualDetails(many,'全部记录',[['编号',r=>r.id],['描述',r=>r.description]],'test');
assert.equal(list.children.length,1);assert.equal(list.open,false);
list.open=true;list.listeners.toggle();const viewport=list.children[1];
assert((viewport.body.innerHTML.match(/data-crm-row=/g)||[]).length<=40);
assert(!viewport.body.innerHTML.includes('<script>'));
viewport.scrollTop=(many.length-8)*52;viewport.listeners.scroll();
assert(viewport.body.innerHTML.includes('ROW-4441'));assert((viewport.body.innerHTML.match(/data-crm-row=/g)||[]).length<=40);
let touched=0;const data=new Proxy({合同:many},{ownKeys(target){touched++;return Reflect.ownKeys(target)}});
const raw=ctx.crmRawDetails(data);assert.equal(touched,0);raw.open=true;raw.listeners.toggle();assert(touched>0);
const preview=raw.children.find(child=>child.tag==='pre').textContent;assert(preview.includes('前20条'));assert(!preview.includes('ROW-4441'));
console.log('PASS: 4442 records stay collapsed and lazy; opened tables render at most 40 rows and raw preview is bounded');
