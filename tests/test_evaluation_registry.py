import hashlib
from sqlalchemy import select
from sera_ocr.evaluation.worker import claim,execute
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.models import DatasetSample,ModelPipeline,RegistryVersion,TrainingCandidate,TrainingJob
from sera_ocr.training.services import claim_job
from sera_ocr.training.worker import execute_job
from tests.test_annotations import auth
from tests.test_training import FakeRunner,request,setup_assets

class FakeEvaluationRunner:
    def evaluate(self,role,version,baseline,samples,storage,work,preprocessing):
        return {'predictions':['wrong' if role=='BASELINE' else 'text' for _ in samples],'latencies_ms':[20 if role=='BASELINE' else 15 for _ in samples],'model_size_bytes':100,'resources':{'cpu_utilization_percent':20,'peak_memory_bytes':1000,'gpu_utilization_percent':None},'smoke':True}

def candidate_fixture(app,client,settings,tmp_path):
    version_id=setup_assets(app,client,settings,tmp_path)
    image=b'fixture-image';key,image_hash=app.state.storage.write_bytes('evaluation/test.png',image)
    with app.state.session_factory() as session:
        session.add(DatasetSample(version_id=version_id,annotation_revision_id=session.execute(select(__import__('sera_ocr.persistence.models',fromlist=['AnnotationRevision']).AnnotationRevision.id)).scalar() or 'missing',annotation_region_id=None,document_id='missing',page_id='missing',source_group_key='test',sample_kind='RECOGNITION',image_storage_key=key,image_sha256=image_hash,label_text='text',label_sha256=hashlib.sha256(b'text').hexdigest(),split='TEST',created_at=utcnow()))
        # SQLite tests do not enforce FKs; evaluation lineage fields remain explicit.
        session.commit()
    created=client.post('/api/v1/training/jobs',headers={**auth('test-user'),'Idempotency-Key':'eval-training'},json=request(version_id)).json()[0]
    with app.state.session_factory() as session:claim_job(session,settings,'trainer')
    execute_job(app.state.session_factory,settings,app.state.storage,created['id'],FakeRunner())
    with app.state.session_factory() as session:return session.scalar(select(TrainingCandidate).where(TrainingCandidate.job_id==created['id'])).id,version_id

def test_registry_evaluation_gate_and_admin_approval(app,client,settings,tmp_path):
    candidate_id,_=candidate_fixture(app,client,settings,tmp_path)
    registered=client.post('/api/v1/registry/versions',headers=auth('test-user'),json={'candidate_id':candidate_id,'model_name':'invoice-rec','version':'1.0.0'});assert registered.status_code==201,registered.text;version_id=registered.json()['id']
    duplicate=client.post('/api/v1/registry/versions',headers=auth('test-user'),json={'candidate_id':candidate_id,'model_name':'invoice-rec','version':'1.0.1'});assert duplicate.status_code in {409,422}
    with app.state.session_factory() as session:baseline=session.scalar(select(ModelPipeline)).id
    queued=client.post('/api/v1/evaluations',headers=auth('test-user'),json={'registry_version_id':version_id,'baseline_pipeline_id':baseline,'gate_policy':{'require_smoke':True,'cer_max_regression':0,'exact_match_min':1,'p95_latency_max_ratio':1},'preprocessing':{}});assert queued.status_code==202,queued.text;job_id=queued.json()['id']
    assert client.post(f'/api/v1/registry/versions/{version_id}/decision',headers=auth('admin-user'),json={'approve':True}).status_code==409
    with app.state.session_factory() as session:assert claim(session).id==job_id
    execute(app.state.session_factory,app.state.storage,job_id,FakeEvaluationRunner())
    comparison=client.get(f'/api/v1/evaluations/{job_id}/comparison',headers=auth('test-user')).json();assert comparison['decision']['passed'] is True;assert len(comparison['results'])==2
    assert client.post(f'/api/v1/registry/versions/{version_id}/decision',headers=auth('test-user'),json={'approve':True}).status_code==403
    approved=client.post(f'/api/v1/registry/versions/{version_id}/decision',headers=auth('admin-user'),json={'approve':True});assert approved.status_code==200;assert approved.json()['state']=='APPROVED'
    with app.state.session_factory() as session:
        row=session.get(RegistryVersion,version_id);assert row.gate_status=='PASSED';assert row.evaluation_metrics['candidate']['exact_match_accuracy']==1

def test_gate_failure_cannot_be_approved(app,client,settings,tmp_path):
    candidate_id,_=candidate_fixture(app,client,settings,tmp_path)
    registered=client.post('/api/v1/registry/versions',headers=auth('test-user'),json={'candidate_id':candidate_id,'model_name':'strict-rec','version':'1'}).json();
    with app.state.session_factory() as session:baseline=session.scalar(select(ModelPipeline)).id
    job=client.post('/api/v1/evaluations',headers=auth('test-user'),json={'registry_version_id':registered['id'],'baseline_pipeline_id':baseline,'gate_policy':{'p95_latency_max_ratio':.5,'require_smoke':True},'preprocessing':{}}).json()
    with app.state.session_factory() as session:claim(session)
    execute(app.state.session_factory,app.state.storage,job['id'],FakeEvaluationRunner())
    denied=client.post(f"/api/v1/registry/versions/{registered['id']}/decision",headers=auth('admin-user'),json={'approve':True});assert denied.status_code==409
