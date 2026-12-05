'use strict';
function retrievalEvaluationDialog(){
 if(S.auth?.role!=='admin')return;
 const owner=String(S.auth.id),dialog=extraDialog(`<div class="retrieval-evaluation"><div class="dialogtop"><h2>检索诊断与评测</h2><button data-close>关闭</button></div><p>只运行本地检索，不调用DeepSeek、不写入对话历史。分数用于排序，不是准确率。</p><section><form id="retrieval-diagnostic"><label>测试问题<textarea name="question" maxlength="4000" required placeholder="例如：相机触发丢帧如何排查？"></textarea></label><label>来源数量<select name="top_k">${[1,3,5,8].map(n=>`<option ${n===5?'selected':''}>${n}</option>`).join('')}</select></label><button class="primary">试检索</button></form><div id="retrieval-diagnostic-results" aria-live="polite"></div></section><section><h3>固定问题集评测</h3><p>先试检索，复制正确来源的source_type和source_id作为预期标签。保存同一问题集，便于知识库更新前后重复比较。</p><label>导入已有JSON问题集<input id="retrieval-eval-file" type="file" accept=".json,application/json"></label><label>问题集JSON<textarea id="retrieval-eval-json" spellcheck="false"></textarea></label><div class="toolbar"><button id="retrieval-eval-run" class="primary">运行评测</button><button id="retrieval-eval-save">保存问题集</button><button id="retrieval-eval-export" hidden>导出评测报告</button></div><p class="subtle">最多50个问题，每题1至10个预期来源。Recall@K为各题召回比例的平均值；HitRate@K为至少命中一个来源的问题占比；MRR@K衡量首次命中的排序。缺失来源仍计入分母。这些指标不代表生成答案或视觉检测准确率。</p><div id="retrieval-eval-results" aria-live="polite"></div></section><p id="retrieval-eval-error" class="error" role="alert"></p></div>`);
 dialog.classList.add('retrieval-evaluation-dialog');
 let report=null,diagnosticSerial=0;
 const current=()=>dialog.isConnected&&S.auth?.role==='admin'&&String(S.auth.id)===owner;
 const example={top_k:5,cases:[{question:'填写真实现场问题',expected_sources:[{source_type:'technical_experiences',source_id:'填写正确来源ID'}]}]};
 dialog.querySelector('#retrieval-eval-json').value=JSON.stringify(example,null,2);
 dialog.querySelector('#retrieval-diagnostic').onsubmit=async event=>{
  event.preventDefault();const serial=++diagnosticSerial,form=event.target,button=form.querySelector('button');button.disabled=true;
  dialog.querySelector('#retrieval-eval-error').textContent='';
  try{
   const result=await request('/api/assistant/retrieval-test',{question:form.elements.question.value,top_k:Number(form.elements.top_k.value)});
   if(!current()||serial!==diagnosticSerial)return;
   dialog.querySelector('#retrieval-diagnostic-results').innerHTML=`<p>索引版本：${esc(result.index_version)} · ${esc(result.score_note)}</p>`+(result.results.length?result.results.map((r,i)=>`<article><strong>${i+1}. ${esc(r.title)}</strong><p>相关性 ${esc(r.score)} · 匹配词：${(r.matched_terms||[]).map(esc).join('、')}</p><pre>${esc(JSON.stringify({source_type:r.source_type,source_id:r.source_id}))}</pre><details><summary>查看片段依据</summary><p>${esc(r.text)}</p></details></article>`).join(''):'<p>没有检索到匹配来源。先检查知识是否已导入、案例是否已解决以及问题表达。</p>');
  }catch(error){if(current())dialog.querySelector('#retrieval-eval-error').textContent=error.message}
  finally{if(current())button.disabled=false}
 };
 dialog.querySelector('#retrieval-eval-file').onchange=async event=>{
  try{const file=event.target.files[0];if(!file)return;if(file.size>256000)throw Error('问题集不能超过256 KB');const value=JSON.parse(await file.text());if(current())dialog.querySelector('#retrieval-eval-json').value=JSON.stringify(value,null,2)}
  catch(error){if(current())dialog.querySelector('#retrieval-eval-error').textContent=error.message}
 };
 dialog.querySelector('#retrieval-eval-save').onclick=()=>{try{const value=JSON.parse(dialog.querySelector('#retrieval-eval-json').value);download('AOI-检索评测集.json',JSON.stringify(value,null,2),'application/json')}catch(error){dialog.querySelector('#retrieval-eval-error').textContent=error.message}};
 dialog.querySelector('#retrieval-eval-export').onclick=()=>{if(report)download('AOI-检索评测报告.json',JSON.stringify(report,null,2),'application/json')};
 dialog.querySelector('#retrieval-eval-run').onclick=async event=>{
  const button=event.target;button.disabled=true;dialog.querySelector('#retrieval-eval-error').textContent='';
  try{
   const payload=JSON.parse(dialog.querySelector('#retrieval-eval-json').value);
   report=await request('/api/assistant/evaluate',payload);if(!current())return;
   const pct=n=>(Number(n)*100).toFixed(1)+'%';
   dialog.querySelector('#retrieval-eval-results').innerHTML=`<div class="maintenance-metrics"><span>HitRate@${esc(report.top_k)}<b>${pct(report.hit_rate_at_k)}</b></span><span>Recall@${esc(report.top_k)}<b>${pct(report.recall_at_k)}</b></span><span>MRR@${esc(report.top_k)}<b>${Number(report.mrr_at_k).toFixed(3)}</b></span></div><p>问题数 ${esc(report.case_count)} · 索引版本 ${esc(report.index_version)} · 预期标签未在索引中找到 ${esc(report.unavailable_expected_count)} 项</p><div class="maintenance-scroll"><table><thead><tr><th>问题</th><th>命中</th><th>首次排名</th></tr></thead><tbody>${report.cases.map(r=>`<tr><td>${esc(r.question)}</td><td>${r.hit?'是':'否'}</td><td>${esc(r.first_relevant_rank??'未命中')}</td></tr>`).join('')}</tbody></table></div>`;
   dialog.querySelector('#retrieval-eval-export').hidden=false;dialog.querySelector('#retrieval-eval-results').scrollIntoView({block:'nearest',behavior:'smooth'});
  }catch(error){if(current())dialog.querySelector('#retrieval-eval-error').textContent=error.message}
  finally{if(current())button.disabled=false}
 };
}
