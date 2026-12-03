'use strict';
pages.crm=['⌕','CRM资料检索'];
let crmEpoch=0;
async function crmPage(){
 const epoch=++crmEpoch;
 if(S.auth?.role!=='admin'){$('#content').innerHTML=title('CRM','CRM资料检索','仅管理员可访问');return}
 $('#content').innerHTML=title('CRM ASSISTANT','CRM资料检索','查询客户工单、月度售后清单与分析，结果来自本机只读 MCP。')+`<section class="panel"><p id="crm-status" role="status">正在检查配置…</p><p class="subtle">按北京时间、工单创建月份查询，仅限 CRM 授权账号可见记录。每页最多50条，可继续翻页；月度总结由 MCP 分页统计，并明确标注是否完整。</p><p class="subtle">AI 总结使用现有 DeepSeek 配置，会发送本次问题及查询结果摘要。CRM 资料不会进入公开知识库；对话仅在本页显示，离开后清空。</p><p class="subtle">销售数据、复购率与赢单率：等待补充订单与商机只读接口及统计口径。</p></section><section class="panel"><form id="crm-form"><div class="offline-params"><label>查询类型<select name="mode"><option value="auto">自动理解问题</option><option value="customer">客户工单</option><option value="month">月度工单清单</option><option value="summary">月度售后总结</option></select></label><label>客户全称<input name="customer" maxlength="100" placeholder="客户工单可在此明确指定"></label><label>创建月份<input name="month" type="month"></label><label>业务类型<input name="case_type" value="售后" maxlength="100"></label></div><p class="subtle">明确填写的条件优先；只写“11月”时按当前北京时间所在年份处理，结果会显示具体年月。客户查询不按业务类型过滤。</p><label>查询问题<textarea name="question" rows="4" maxlength="2000" required placeholder="例如：总结2026年11月售后情况；查询某客户全部工单（填写客户全称）"></textarea></label><button class="primary" type="submit">检索并总结</button><p id="crm-error" role="alert"></p></form></section><div id="crm-messages" aria-live="polite"></div>`;
 try{const status=await request('/api/crm/status');if(epoch!==crmEpoch||page!=='crm'||S.auth?.role!=='admin')return;$('#crm-status').textContent=status.message+' · '+(status.ai_configured?'AI总结已配置':'未配置AI：仅检索');}catch(e){if(epoch===crmEpoch&&page==='crm')$('#crm-status').textContent=e.message}
 const form=document.querySelector('#crm-form');if(!form||epoch!==crmEpoch||page!=='crm')return;
 let busy=false;
 async function submit(payload){
  if(busy)return;busy=true;form.querySelector('button').disabled=true;$('#crm-error').textContent='正在查询，月度汇总可能需要较长时间…';
  try{const result=await request('/api/crm/query',payload);if(epoch!==crmEpoch||page!=='crm'||S.auth?.role!=='admin')return;
   const article=document.createElement('article');article.className='panel';
   article.innerHTML=`<p><strong>问题：</strong>${esc(payload.question)}</p><p class="subtle">${esc(result.mode==='ai'?'AI总结':result.mode==='unsupported'?'能力说明':'仅检索')} · ${esc(result.tool||'')} · ${esc(result.plan?.month||'全部历史')} · ${esc(result.queried_at||'')}</p><p><strong>${esc(result.scope||'')}</strong></p><div style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(result.answer)}</div><details open><summary>查看本次 CRM 原始依据</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:600px;overflow:auto"></pre></details>`;
   article.querySelector('pre').textContent=JSON.stringify(result.data,null,2);
   if(result.data?.['还有下一页']&&result.data?.['下一页游标']){const more=document.createElement('button');more.textContent='继续读取下一页（本次结果仅为一页）';more.onclick=()=>submit({...payload,...result.plan,before_id:result.data['下一页游标']});article.append(more)}
   $('#crm-messages').prepend(article);while($('#crm-messages').children.length>10)$('#crm-messages').lastElementChild.remove();$('#crm-error').textContent='';
  }catch(e){if(epoch===crmEpoch&&page==='crm')$('#crm-error').textContent=e.message}finally{busy=false;if(epoch===crmEpoch&&page==='crm')form.querySelector('button').disabled=false}
 }
 form.onsubmit=e=>{e.preventDefault();submit(Object.fromEntries(new FormData(form)))};
}
