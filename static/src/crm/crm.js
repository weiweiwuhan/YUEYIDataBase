'use strict';
pages.crm=['⌕','CRM资料检索'];
let crmEpoch=0;
function crmEventMarkup(events){
 const rows=Array.isArray(events)?events:[];
 return rows.map((item,index)=>{
  const message=typeof item==='string'?item:typeof item?.message==='string'?item.message:typeof item?.text==='string'?item.text:'';
  const elapsed=typeof item?.elapsed_seconds==='number'?` · ${item.elapsed_seconds}秒`:'';
  return `<div class="crm-event"><span>${index+1}</span><div>${esc(message.trim()||'未收到本步骤说明，正在等待后续状态')}${esc(elapsed)}</div></div>`;
 }).join('')||'<p>等待服务器返回执行状态…</p>';
}
function crmRelationLabel(link){
 const id=String(link['关联ID']||''),name=String(link['关联名称']||'');
 return name&&name!==id?name+'（ID：'+id+'）':'名称未解析（ID：'+id+'）';
}
function crmVirtualDetails(rows,label,columns,className){
 const details=document.createElement('details');details.className=className;
 const summary=document.createElement('summary');summary.textContent=label+' · 点击展开（仅展示已检索数据，不重新请求CRM）';details.append(summary);
 let initialized=false;
 details.addEventListener('toggle',()=>{
  if(!details.open||initialized)return;initialized=true;
  const viewport=document.createElement('div');viewport.className='crm-virtual';viewport.innerHTML='<table><thead><tr>'+columns.map(c=>'<th>'+esc(c[0])+'</th>').join('')+'</tr></thead><tbody></tbody></table>';details.append(viewport);
  let current=-1,queued=false;
  const render=()=>{
   queued=false;const first=Math.max(0,Math.floor(viewport.scrollTop/52)-5);
   if(current===first)return;current=first;const end=Math.min(rows.length,first+40);
   const spacer=height=>'<tr class="crm-spacer"><td colspan="'+columns.length+'" style="height:'+height+'px"></td></tr>';
   viewport.querySelector('tbody').innerHTML=spacer(first*52)+rows.slice(first,end).map((row,offset)=>'<tr data-crm-row="'+(first+offset)+'" tabindex="0">'+columns.map(c=>{const value=c[1](row);return '<td><div>'+esc(value==null?'':typeof value==='object'?JSON.stringify(value):value)+'</div></td>'}).join('')+'</tr>').join('')+spacer(Math.max(0,rows.length-end)*52);
  };
  viewport.addEventListener('click',event=>{const target=event.target.closest('[data-crm-row]');if(!target)return;const row=rows[Number(target.dataset.crmRow)];extraDialog('<div class="dialogtop"><h2>单条原始记录</h2><button type="button" data-close>✕</button></div><p>长问题描述如被工具截断，会在记录中明确标记。</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:65vh;overflow:auto">'+esc(JSON.stringify(row,null,2))+'</pre>')});
  viewport.addEventListener('scroll',()=>{if(!queued){queued=true;requestAnimationFrame(render)}});render();
 });
 return details;
}
function crmRawDetails(data){
 const details=document.createElement('details');details.className='crm-raw';details.innerHTML='<summary>查看本次CRM原始依据（默认折叠）</summary>';
 let initialized=false;
 details.addEventListener('toggle',()=>{
  if(!details.open||initialized)return;initialized=true;
  const preview={...data};let limited=false;
  for(const key of ['合同','工单','活动记录'])if(Array.isArray(preview[key])&&preview[key].length>20){preview[key]=preview[key].slice(0,20);limited=true}
  if(Array.isArray(preview['分项查询']))preview['分项查询']=preview['分项查询'].map(item=>{const child={...item['数据']};for(const key of ['合同','工单','活动记录'])if(Array.isArray(child[key])&&child[key].length>20){child[key]=child[key].slice(0,20);limited=true}return {...item,'数据':child}});
  if(limited)preview['显示说明']='此处仅预览前20条明细；完整记录已检索，可在列表查看或下载原始依据。统计总量未截断。';
  const pre=document.createElement('pre');pre.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-height:500px;overflow:auto';pre.textContent=JSON.stringify(preview,null,2);details.append(pre);
  const download=document.createElement('button');download.type='button';download.textContent='下载完整原始依据JSON';download.onclick=()=>{
   const link=document.createElement('a'),url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));link.href=url;link.download='crm-query.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };details.append(download);
 });return details;
}
async function crmPage(){
 const epoch=++crmEpoch;
 if(S.auth?.role!=='admin'){$('#content').innerHTML=title('CRM','CRM资料检索','仅管理员可访问');return}
 $('#content').innerHTML=title('CRM ASSISTANT','CRM资料检索','直接描述你的问题，我会理解需求、检索资料并总结。')+`<section class="panel crm-composer"><form id="crm-form"><label>检索范围<select name="domain"><option value="contracts">交易管理 · 订单/合同</option><option value="service">服务工单</option><option value="activities">活动记录</option></select></label><label>查询问题<textarea name="question" rows="6" maxlength="2000" required placeholder="例如：查询2026年1月订单；11月业绩多少；2024至2026年业绩变化；今年哪些客户重复下单？"></textarea></label><details id="crm-advanced"><summary>高级筛选（可选）</summary><div class="offline-params"><label>查询类型<select name="mode"><option value="auto">自动理解问题</option><option value="contract">订单/合同检索</option><option value="analytics">订单业绩统计</option><option value="cases">售后工单分析</option><option value="activities">活动记录分析</option></select></label><label>合同关键词<input name="keyword" maxlength="100" placeholder="编号或名称关键词"></label><label>客户全称<input name="customer" maxlength="100" placeholder="客户工单可在此明确指定"></label><label>售前项目名称或ID<input name="project_name" maxlength="100" placeholder="活动记录可选"></label><label>创建月份<input name="month" type="month"></label><label data-service-filter>工单状态<select name="status"><option value="">全部状态</option><option>待指派</option><option>待分配</option><option>待处理</option><option>处理中</option><option>未审批</option><option>已完成</option><option>未完结</option><option>处理超7天</option></select></label><label data-service-filter>实际处理人<input name="employee" maxlength="100" placeholder="准确姓名或员工ID"></label><label data-service-filter>业务类型<input name="case_type" placeholder="自动：按问题确定业务范围" maxlength="100" list="crm-type-options"><datalist id="crm-type-options"></datalist></label></div><button type="button" data-service-filter id="crm-load-types">读取业务类型</button><p data-service-filter id="crm-type-message" role="status"></p><p class="subtle">明确填写的条件优先；只写“11月”时按当前北京时间所在年份处理，结果会显示具体年月。客户查询也会使用业务类型条件。</p></details><div class="toolbar"><button class="primary" type="submit">发送</button></div><p id="crm-error" role="alert"></p></form></section><div id="crm-messages" aria-live="polite"></div>`;
 const updateDomain=()=>{const service=$('#crm-form [name=domain]').value==='service';document.querySelectorAll('[data-service-filter]').forEach(node=>node.hidden=!service)};
 $('#crm-form [name=domain]').onchange=updateDomain;updateDomain();
 let blockedPayload=null;
 const form=document.querySelector('#crm-form');if(!form||epoch!==crmEpoch||page!=='crm')return;
 $('#crm-load-types').onclick=async()=>{
  const button=$('#crm-load-types');button.disabled=true;$('#crm-type-message').textContent='正在读取业务类型…';
  try{const result=await request('/api/crm/types');if(epoch!==crmEpoch||page!=='crm'||S.auth?.role!=='admin')return;
   $('#crm-type-options').innerHTML=(result['业务类型']||[]).map(t=>`<option value="ID:${esc(t.id)}">${esc(t.name)}</option>`).join('');
   const types=result['业务类型']||[],selected=new Set(result['售后类型配置']?.aftersales_type_ids||[]);
   $('#crm-type-message').textContent=types.length?'请根据工单编号在CRM核对类型，选择售后类型后保存。':'未读到类型ID，请在CRM确认业务类型后填写 ID:数字。';
   const dialog=extraDialog(`<form style="display:flex;flex-direction:column;max-height:82vh"><div class="dialogtop" style="flex-shrink:0"><h2>确认售后业务类型</h2><button type="button" data-close>✕</button></div><div style="overflow:auto;min-height:0;flex:1"><p>类型识别样本不限月份，不代表当前月份统计。请用工单编号在CRM确认类型后勾选；可以选择多个。</p>${types.map(t=>`<fieldset><legend><label><input type="checkbox" style="width:auto" name="ids" value="${esc(t.id)}" ${selected.has(t.id)?'checked':''}> 作为售后：${esc(t.name)} · ID:${esc(t.id)}</label></legend>${(t['工单样本']||[]).map(row=>`<p><strong>${esc(row['工单编号']||'未返回编号')}</strong> · ${esc(row['主题']||'未返回主题')}<br><span class="subtle">客户：${esc(row['客户名称']||row['客户ID']||'未关联')} · ${esc(row['创建时间']||'')}</span></p>`).join('')||'<p class="subtle">没有可用样本，请在CRM核对此ID。</p>'}</fieldset>`).join('')}<label>其他已确认的类型ID（可选，逗号分隔）<input name="manual_ids" placeholder="仅填写你已在CRM确认的类型ID"></label><p class="error" role="alert"></p></div><div class="formfoot" style="flex-shrink:0;border-top:1px solid var(--line);padding-top:12px;background:var(--panel)"><span data-type-count aria-live="polite"></span><button class="primary" type="submit">${blockedPayload?'保存售后类型并重试':'保存已确认的售后类型'}</button></div></form>`);
   const selection=()=>{const values=new FormData(dialog.querySelector('form'));return [...new Set([...values.getAll('ids'),...String(values.get('manual_ids')||'').split(/[,，]/).map(v=>v.trim()).filter(Boolean)])]};
   const refreshSelection=()=>{const count=selection().length;dialog.querySelector('[data-type-count]').textContent='已选 '+count+' 类'+(count?'':' · 请勾选至少一类');dialog.querySelector('[type=submit]').disabled=count===0};
   dialog.querySelector('form').addEventListener('input',refreshSelection);refreshSelection();
   dialog.querySelector('form').onsubmit=async event=>{
    event.preventDefault();const submitButton=event.target.querySelector('[type=submit]');submitButton.disabled=true;
    try{const values=new FormData(event.target),ids=[...new Set([...values.getAll('ids'),...String(values.get('manual_ids')||'').split(/[,，]/).map(v=>v.trim()).filter(Boolean)])];
     if(!ids.length||ids.length>20||ids.some(v=>!(/^[1-9][0-9]{0,39}$/).test(v)))throw Error('请选择至少一个已确认的售后类型，最多20个。');
     await request('/api/crm/settings',{aftersales_type_ids:ids});dialog.close();$('#crm-type-message').textContent='售后类型已保存，后续查询自动使用。';
     if(blockedPayload){const retry={...blockedPayload,case_type:'售后',mode:'auto'};blockedPayload=null;submit(retry)}
    }catch(e){dialog.querySelector('.error').textContent=e.message}finally{refreshSelection()}
   };
  }catch(e){if(epoch===crmEpoch&&page==='crm')$('#crm-type-message').textContent=e.message}finally{button.disabled=false}
 };
 const conversation=[];
 let busy=false;
 async function submit(payload){
  if(busy)return;busy=true;form.querySelector('[type=submit]').disabled=true;$('#crm-error').textContent='正在理解问题并处理…';
  const article=document.createElement('article');article.className='panel crm-response';
  article.innerHTML=`<h3>${esc(payload.question)}</h3><div class="crm-process" role="status"><strong>执行进度</strong><div data-crm-events>正在提交查询任务…</div><span data-elapsed></span></div>`;
  $('#crm-messages').prepend(article);while($('#crm-messages').children.length>10)$('#crm-messages').lastElementChild.remove();
  article.scrollIntoView({behavior:'smooth',block:'nearest'});
  const started=Date.now();
  try{const job=await request('/api/crm/jobs',{...payload,context:conversation.slice(-6)});
   let status;
   while(true){
    if(epoch!==crmEpoch||page!=='crm'||S.auth?.role!=='admin')return;
    status=await request('/api/crm/job?id='+encodeURIComponent(job.job_id));
    if(epoch!==crmEpoch||page!=='crm'||S.auth?.role!=='admin')return;
    article.querySelector('[data-crm-events]').innerHTML=crmEventMarkup(status.events);
    article.querySelector('[data-elapsed]').textContent='已用时 '+Math.round((Date.now()-started)/1000)+' 秒 · 后台自动分页中';
    if(status.status==='error')throw Error(status.error);
    if(status.status==='done')break;
    await new Promise(resolve=>setTimeout(resolve,1000));
   }
   const result=status.result;if(epoch!==crmEpoch||page!=='crm'||S.auth?.role!=='admin')return;

   article.innerHTML=`<p><strong>问题：</strong>${esc(payload.question)}</p><p class="subtle">${esc(result.mode==='ai'?'AI总结':result.mode==='clarify'?'需要补充':result.mode==='capabilities'||result.mode==='general'?'直接回答':result.mode==='unsupported'?'能力说明':'检索结果')} ${esc(result.plan?.month||'')} · ${esc(result.queried_at?new Date(result.queried_at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'')}</p><p><strong>${esc(result.scope||'')}</strong></p><p class="subtle">${esc(result.plan?.understanding||'')}</p><div style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(result.answer)}</div>`;
   if(result.data&&Object.keys(result.data).length)article.append(crmRawDetails(result.data));
   const datasets=Array.isArray(result.data?.['分项查询'])?result.data['分项查询'].map(item=>item['数据']):[result.data];
   const cache=(datasets.find(item=>item?.['缓存状态']&&!item['缓存状态']['命中缓存'])||datasets.find(item=>item?.['缓存状态']))?.['缓存状态'];if(cache?.['同步时间戳']){const note=document.createElement('p');note.className='subtle crm-cache';note.textContent=(cache['命中缓存']?'命中本地缓存':'本次同步：'+cache['同步方式'])+' · 上次同步 '+new Date(cache['同步时间戳']*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})+' · '+(cache['原因']||'')+' · 缓存 '+cache['缓存记录数']+' 条';article.append(note)}
   if(Array.isArray(result.data?.['月度业绩'])){
    const showGrowth=/增长|环比|同比|趋势|对比|比较/.test(payload.question);
    const growthPrefix=result.data['业绩可确认']?'':'小计';
    const growthKeys=['订单数环比','金额环比','订单数同比','金额同比'];
    const monthly=document.createElement('section');monthly.className='crm-monthly';monthly.innerHTML=`<h3>月度业绩</h3><div style="overflow:auto"><table><thead><tr><th>月份</th><th>有效订单数</th><th>金额（CNY）</th>${showGrowth?growthKeys.map(key=>`<th>${esc(growthPrefix+key)}</th>`).join(''):''}<th>核实状态</th></tr></thead><tbody>${result.data['月度业绩'].map(row=>`<tr><td>${esc(row['月份'])}</td><td>${esc(row['有效订单数']??'待核对')}</td><td>${esc(row['金额']??'未确认')}</td>${showGrowth?growthKeys.map(key=>`<td>${esc(row[growthPrefix+key]??'未计算')}</td>`).join(''):''}<td>${esc(row['状态'])}</td></tr>`).join('')}</tbody></table></div>`;article.append(monthly);
   }
   if(Array.isArray(result.data?.['年度扫描覆盖'])){
    const coverage=document.createElement('section');coverage.className='crm-coverage';coverage.innerHTML=`<h3>数据核对</h3><p class="subtle">原始客户数包含未审批等订单；核实有效客户数按所选业绩口径筛选。API授权可见范围可能与网页登录账号不同。</p><div style="overflow:auto"><table><thead><tr><th>年度</th><th>原始订单</th><th>原始客户</th><th>核实有效客户</th></tr></thead><tbody>${result.data['年度扫描覆盖'].map(row=>`<tr><td>${esc(row['年度'])}</td><td>${esc(row['已扫描原始订单数'])}</td><td>${esc(row['原始下单客户数']??'未提供')}</td><td>${esc(row['核实有效下单客户数']??'未提供')}</td></tr>`).join('')}</tbody></table></div>`;article.append(coverage);
   }
   for(const dataset of datasets)if(Array.isArray(dataset?.['工单'])){
    const category=(dataset['问题分类筛选']||[]).join('、');
    article.append(crmVirtualDetails(dataset['工单'],(category?category+'清单':'工单清单')+' · 匹配 '+(dataset['匹配工单数']??dataset['工单'].length)+' 条'+(dataset['工单列表截断']?'（工具列表已截断）':''),[['编号',r=>r['工单编号']||r['工单ID']],['主题',r=>r['主题']],['客户',r=>r['客户名称']||r['客户ID']],['状态',r=>r['状态']],['创建时间',r=>r['创建时间']],['问题描述',r=>r['问题描述']||'原文未填写'],['售后分类',r=>(r['售后分类']||[]).join('、')]],'crm-case-list'));
   }
   if(result.data?.['来源对象']==='activityrecord'){
    if(Array.isArray(result.data['按月活动统计'])){
     const monthly=document.createElement('section');monthly.innerHTML='<h3>实际查询月份与活动数量</h3><div style="overflow:auto"><table><thead><tr><th>月份</th><th>扫描活动数</th><th>匹配活动数</th></tr></thead><tbody>'+result.data['按月活动统计'].map(row=>'<tr><td>'+esc(row['月份'])+'</td><td>'+esc(row['扫描活动数'])+'</td><td>'+esc(row['匹配活动数'])+'</td></tr>').join('')+'</tbody></table></div>';article.append(monthly);
    }
    const section=document.createElement('section');section.innerHTML='<h3>客户 / 售前项目关联</h3>';
    for(const group of result.data['按关联对象汇总']||[]){const button=document.createElement('button');button.type='button';button.className='crm-relation';button.textContent=group['关联类型']+' · '+crmRelationLabel(group)+' · '+group['活动数']+'条';button.onclick=()=>submit({...payload,mode:'activities',customer:'',project_name:'',customer_id:group['关联类型']==='客户'?group['关联ID']:'',project_id:group['关联类型']==='售前项目'?group['关联ID']:''});section.append(button);if(group['关联类型']==='客户'&&/^[1-9][0-9]{0,39}$/.test(group['关联ID'])){const link=document.createElement('a');link.textContent='打开CRM客户';link.href='https://crm-p05.xiaoshouyi.com/bff/neoweb#/entityDetail/account/'+group['关联ID']+'?objectApiKey=account&recordId='+group['关联ID']+'&objectId=1';link.target='_blank';link.rel='noopener noreferrer';section.append(link)}}
    article.append(section);
    article.append(crmVirtualDetails(result.data['活动记录']||[],'活动时间线 · 匹配'+result.data['匹配活动数']+'条，返回'+(result.data['活动记录']||[]).length+'条'+(result.data['活动列表截断']?'（展示已达上限，请按客户/项目收敛范围）':''),[['创建时间',r=>r['创建时间']],['客户 / 项目',r=>(r['关联对象']||[]).map(x=>x['关联类型']+'：'+crmRelationLabel(x)).join('；')],['活动原文',r=>r['内容']],['发布人',r=>r['发布人']]],'crm-activity-list'));
   }
   if(Array.isArray(result.data?.['合同']))article.append(crmVirtualDetails(result.data['合同'],'订单列表 · '+result.data['合同'].length+' 条 · '+(result.data['完整扫描']?'已读取全部分页':'扫描尚未完整'),[['编号',r=>r['合同编号']||r['合同ID']],['客户',r=>r['客户']||r['客户ID']],['创建时间',r=>r['创建时间']],['金额原值',r=>r['合同金额']],['审批状态',r=>r['审批状态']]],'crm-order-list'));
   conversation.push({role:'user',content:payload.question.slice(0,2000)},{role:'assistant',content:(result.answer+'\n查询条件：'+JSON.stringify({...result.plan,next_cursor:result.data?.['下一页游标']})).slice(0,3000)});
   if(result.mode==='clarify'&&!result.data?.['需要确认业务类型']){
    const showChoices=()=>{
     const questions=result.clarifications||[];
     const dialog=extraDialog(`<form class="crm-clarify"><div class="dialogtop"><h2>确认查询口径</h2><button type="button" data-close>✕</button></div><p>${esc(payload.question)}</p>${questions.length?questions.map((q,index)=>`<fieldset><legend>${esc(q.title)}</legend>${q.options.map((o,j)=>`<label><input type="radio" style="width:auto" name="choice${index}" value="${j}" required> ${esc(o.label)}</label>`).join('')}</fieldset>`).join(''):'<label>补充确认内容<textarea name="clarification" maxlength="1000" required style="width:100%;min-height:100px"></textarea></label>'}<button class="primary" type="submit">确认并自动查询</button></form>`);
     dialog.querySelector('form').onsubmit=event=>{
      event.preventDefault();const values=new FormData(event.target),answers={},texts=[];
      questions.forEach((q,i)=>{const option=q.options[Number(values.get('choice'+i))];if(q.id==='metric')answers.metric=option.value;if(q.id==='month')answers.month=option.value;if(q.id==='domain')answers.domain=option.value;texts.push(q.title+'：'+option.label)});
      dialog.close();submit({...payload,mode:answers.metric?'analytics':'auto',...(answers.month?{month:answers.month}:{}),...(answers.domain?{domain:answers.domain}:{}),clarification_answers:answers,clarification_text:questions.length?texts.join('；'):String(values.get('clarification')||'')});
     };
    };
    const choose=document.createElement('button');choose.textContent='选择口径并继续';choose.onclick=showChoices;article.append(choose);
    if(result.clarifications?.length)showChoices();
   }
   if(result.data?.['需要确认业务类型']){blockedPayload={...payload};const choose=document.createElement('button');choose.textContent='读取并选择业务类型';choose.onclick=()=>{$('#crm-advanced').open=true;$('#crm-load-types').click()};article.append(choose)}

   if(result.timings){const timing=document.createElement('p');timing.className='subtle';timing.textContent='理解与规划 '+(result.timings.planning_seconds||0)+'秒 · 数据读取与统计 '+result.timings.data_seconds+'秒 · 问答模型 '+result.timings.answer_seconds+'秒';article.append(timing)}
   const log=document.createElement('details');log.className='crm-process';log.innerHTML='<summary>查看执行进度</summary><div data-crm-events>'+crmEventMarkup(status.events)+'</div>';article.prepend(log);$('#crm-error').textContent='';
  }catch(e){if(epoch===crmEpoch&&page==='crm'){$('#crm-error').textContent=e.message;article.innerHTML='<p role="alert">'+esc(e.message)+'</p>'}}finally{busy=false;if(epoch===crmEpoch&&page==='crm')form.querySelector('[type=submit]').disabled=false}
 }
 form.onsubmit=e=>{e.preventDefault();submit(Object.fromEntries(new FormData(form)))};
}
