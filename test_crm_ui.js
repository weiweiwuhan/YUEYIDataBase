const fs=require('fs'),vm=require('vm'),assert=require('assert');
const ctx={pages:{},esc:v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))};
vm.createContext(ctx);vm.runInContext(fs.readFileSync('static/crm.js','utf8'),ctx);
for(const events of [[{}],[{message:''}],[''],null])assert.match(ctx.crmEventMarkup(events),/等待|未收到/);
assert.match(ctx.crmEventMarkup([{message:'读取44页',elapsed_seconds:5}]),/读取44页.*5秒/);
assert.match(ctx.crmEventMarkup([{text:'旧字段状态'}]),/旧字段状态/);
assert(!ctx.crmEventMarkup([{message:'<script>bad</script>'}]).includes('<script>'));
console.log('PASS: CRM progress has visible text, fallback for blank/legacy events, and escaped messages');
