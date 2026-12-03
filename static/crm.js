'use strict';
pages.crm=['⌕','CRM资料检索'];
let crmEpoch=0;
async function crmPage(){
 const epoch=++crmEpoch;
 if(S.auth?.role!=='admin'){$('#content').innerHTML=title('CRM','CRM资料检索','仅管理员可访问');return}
 $('#content').innerHTML=title('CRM ASSISTANT','CRM资料检索','直接描述你的问题，我会理解需求、检索资料并总结。')+`<section class="panel"><form id="crm-form"><label>查询问题<textarea name="question" rows="5" maxlength="2000" required placeholder="例如：你能检索什么？看看最近的售后；对比10月和11月售后情况。"></textarea></label><details id="crm-advanced"><summary>高级筛选（可选）</summary><div class="offline-params"><label>查询类型<select name="mode"><option value="auto">自动理解问题</option><option value="customer">客户工单</option><option value="month">月度工单清单</option><option value="summary">月度售后总结</option></select></label><label>客户全称<input name="customer" maxlength="100" placeholder="客户工单可在此明确指定"></label><label>创建月份<input name="month" type="month"></label><label>业务类型<input name="case_type" value="售后" maxlength="100" list="crm-type-options"><datalist id="crm-type-options"></datalist></label></div><button type="button" id="crm-load-types">读取业务类型</button><p id="crm-type-message" role="status"></p><p class="subtle">明确填写的条件优先；只写“11月”时按当前北京时间所在年份处理，结果会显示具体年月。客户查询不按业务类型过滤。</p></details><button class="primary" type="submit">发送</button><p id="crm-error" role="alert"></p></form></section><div id="crm-messages" aria-live="polite"></div>`;
 const form=document.querySelector('#crm-form');if(!form||epoch!==crmEpoch||page!=='crm')return;
 $('#crm-load-types').onclick=async()=>{
  const button=$('#crm-load-types');button.disabled=true;$('#crm-type-message').textContent='正在读取业务类型…';
  try{const result=await request('/api/crm/types');if(epoch!==crmEpoch||page!=='crm'||S.auth?.role!=='admin')return;
   $('#crm-type-options').innerHTML=(result['业务类型']||[]).map(t=>`<option value="ID:${esc(t.id)}">${esc(t.name)}</option>`).join('');
   $('#crm-type-message').textContent=(result['业务类型']||[]).length?'已读取类型，请在业务类型输入框选择；未命名ID请先在CRM确认。':'未读到类型ID，请在CRM确认业务类型后填写 ID:数字。';
  }catch(e){if(epoch===crmEpoch&&page==='crm')$('#crm-type-message').textContent=e.message}finally{button.disabled=false}
 };
 const conversation=[];
 let busy=false;
 async function submit(payload){
  if(busy)return;busy=true;form.querySelector('[type=submit]').disabled=true;$('#crm-error').textContent='正在理解问题并处理…';
  try{const result=await request('/api/crm/query',{...payload,context:conversation.slice(-6)});if(epoch!==crmEpoch||page!=='crm'||S.auth?.role!=='admin')return;
   const article=document.createElement('article');article.className='panel';
   article.innerHTML=`<p><strong>问题：</strong>${esc(payload.question)}</p><p class="subtle">${esc(result.mode==='ai'?'AI总结':result.mode==='clarify'?'需要补充':result.mode==='capabilities'||result.mode==='general'?'直接回答':result.mode==='unsupported'?'能力说明':'检索结果')} ${esc(result.plan?.month||'')} · ${esc(result.queried_at?new Date(result.queried_at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'')}</p><p><strong>${esc(result.scope||'')}</strong></p><p class="subtle">${esc(result.plan?.understanding||'')}</p><div style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(result.answer)}</div><details><summary>查看本次 CRM 原始依据</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:600px;overflow:auto"></pre></details>`;
   article.querySelector('pre').textContent=JSON.stringify(result.data,null,2);
   if(!result.data||!Object.keys(result.data).length)article.querySelector('details').remove();
   conversation.push({role:'user',content:payload.question.slice(0,2000)},{role:'assistant',content:(result.answer+'\n查询条件：'+JSON.stringify({...result.plan,next_cursor:result.data?.['下一页游标']})).slice(0,3000)});
   if(result.data?.['需要确认业务类型']){const choose=document.createElement('button');choose.textContent='读取并选择业务类型';choose.onclick=()=>{$('#crm-advanced').open=true;$('#crm-load-types').click()};article.append(choose)}
   if(result.data?.['还有下一页']&&result.data?.['下一页游标']){const more=document.createElement('button');more.textContent='继续读取下一页（本次结果仅为一页）';more.onclick=()=>submit({...payload,...result.plan,before_id:result.data['下一页游标']});article.append(more)}
   $('#crm-messages').append(article);while($('#crm-messages').children.length>10)$('#crm-messages').firstElementChild.remove();$('#crm-error').textContent='';
  }catch(e){if(epoch===crmEpoch&&page==='crm')$('#crm-error').textContent=e.message}finally{busy=false;if(epoch===crmEpoch&&page==='crm')form.querySelector('[type=submit]').disabled=false}
 }
 form.onsubmit=e=>{e.preventDefault();submit(Object.fromEntries(new FormData(form)))};
}
