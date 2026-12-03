"""Bounded, owner-scoped, in-memory CRM jobs. No CRM records written to disk."""
import copy
import threading
import time
import uuid

class CRMJobs:
    def __init__(self, service):
        self.service=service
        self.lock=threading.RLock()
        self.jobs={}

    def start(self,user,payload):
        self.service.require(user)
        if not isinstance(payload,dict):raise ValueError('查询须为对象')
        # Validate before launching. Routing itself happens in the worker.
        question=payload.get('question')
        if not isinstance(question,str) or not 1<=len(question.strip())<=2000:raise ValueError('请输入1～2000字的查询问题')
        with self.lock:
            now=time.monotonic()
            self.jobs={k:v for k,v in self.jobs.items() if now-v['created']<3600 or v['status']=='running'}
            if sum(v['status']=='running' for v in self.jobs.values())>=2:raise ValueError('CRM查询繁忙，请等待当前查询完成')
            if len(self.jobs)>=20:
                oldest=min((k for k,v in self.jobs.items() if v['status']!='running'),key=lambda k:self.jobs[k]['created'])
                del self.jobs[oldest]
            key=uuid.uuid4().hex
            job={'owner':user.get('id'),'status':'running','created':now,'events':[]}
            self.jobs[key]=job
        def progress(message):
            with self.lock:
                job['events'].append({'message':message,'elapsed_seconds':round(time.monotonic()-job['created'])})
                job['events']=job['events'][-30:]
        def run():
            self.service.type_context.progress=progress
            try:
                progress('正在识别问题、时间范围和查询条件')
                result=self.service.query(user,copy.deepcopy(payload))
                with self.lock:job.update(status='done',result=result)
                progress('本次处理完成，请核对结果中的完整性及待核实项')
            except Exception as exc:
                with self.lock:job.update(status='error',error=str(exc) if isinstance(exc,(ValueError,PermissionError)) else '查询失败，请检查本机CRM连接后重试')
            finally:
                del self.service.type_context.progress
        threading.Thread(target=run,daemon=True).start()
        return {'job_id':key}

    def get(self,user,key):
        self.service.require(user)
        with self.lock:
            job=self.jobs.get(key)
            if not job or job['owner']!=user.get('id'):raise ValueError('查询任务不存在或已过期')
            return copy.deepcopy({k:v for k,v in job.items() if k not in ('owner','created')})
