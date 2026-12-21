import hashlib
import io
import json
import zipfile
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.models import Dataset,DatasetVersion,TrainingCandidate,TrainingCheckpoint,TrainingJob,User
from sera_ocr.training.services import claim_job,recover_expired
from sera_ocr.training.worker import execute_job
from tests.test_annotations import auth


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def setup_assets(app,client,settings,tmp_path):
    client.get('/api/v1/documents',headers=auth('test-user'))
    root=tmp_path/'PaddleOCR';(root/'tools').mkdir(parents=True)
    for name in ('train.py','export_model.py'):(root/'tools'/name).write_text('# official test fixture')
    config=root/'official.yml';checkpoint=root/'base.pdparams';dictionary=root/'dict.txt'
    config.write_text('Architecture: PP-OCRv6');checkpoint.write_bytes(b'approved weights');dictionary.write_text('a\nb\n')
    settings.training_runtime_root=root;settings.training_min_free_bytes=0
    settings.training_assets=json.dumps({'official-rec':{'training_type':'RECOGNITION','architecture':'PP-OCRv6','config':'official.yml','config_sha256':digest(config),'checkpoint':'base.pdparams','checkpoint_sha256':digest(checkpoint),'dictionary':'dict.txt','dictionary_sha256':digest(dictionary)}})
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as archive:archive.writestr('rec/train/labels.txt','rec/train/images/x.png\ttext\n')
    key,sha=app.state.storage.write_bytes('datasets/training-fixture.zip',stream.getvalue())
    with app.state.session_factory() as session:
        user=session.scalar(select(User).where(User.subject=='test-user'));dataset=Dataset(name='train',dataset_type='RECOGNITION',created_by_id=user.id);session.add(dataset);session.flush()
        version=DatasetVersion(dataset_id=dataset.id,version_number=1,state='PUBLISHED',random_seed=42,train_ratio=.8,validation_ratio=.1,test_ratio=.1,validation_summary={'valid':True},manifest_storage_key='manifest',manifest_sha256='m'*64,export_storage_key=key,export_sha256=sha,created_by_id=user.id,published_by_id=user.id,published_at=utcnow());session.add(version);session.commit();return version.id


def request(version_id):
    return {'dataset_version_id':version_id,'training_type':'RECOGNITION','base_assets':{'RECOGNITION':'official-rec'},'configuration':{'epochs':2,'batch_size':2,'learning_rate':.001,'warmup_epochs':0,'optimizer':'Adam','device':'cpu','gpu_device':0,'evaluation_interval':1,'checkpoint_interval':1,'data_loader_workers':0,'random_seed':42}}


class FakeRunner:
    def run(self,args,cwd,on_line,cancelled,heartbeat):
        heartbeat();on_line('epoch: [1/2], loss: 0.5, acc: 0.7')
        if str(args[1]).endswith('train.py'):
            output=Path(next(x.split('=',1)[1] for x in args if x.startswith('Global.save_model_dir=')));(output/'best.pdparams').write_bytes(b'trained')
        else:
            output=Path(next(x.split('=',1)[1] for x in args if x.startswith('Global.save_inference_dir=')))
            for name in ('inference.json','inference.pdiparams','inference.yml'):(output/name).write_bytes(f'valid-{name}'.encode())
        return 0


def test_training_job_execution_candidate_and_idempotency(app,client,settings,tmp_path):
    version_id=setup_assets(app,client,settings,tmp_path);headers={**auth('test-user'),'Idempotency-Key':'train-once'}
    created=client.post('/api/v1/training/jobs',headers=headers,json=request(version_id));assert created.status_code==202,created.text;job_id=created.json()[0]['id']
    repeated=client.post('/api/v1/training/jobs',headers=headers,json=request(version_id));assert repeated.json()[0]['id']==job_id
    with app.state.session_factory() as session:claimed=claim_job(session,settings,'worker-1');assert claimed.id==job_id
    execute_job(app.state.session_factory,settings,app.state.storage,job_id,FakeRunner())
    detail=client.get(f'/api/v1/training/jobs/{job_id}',headers=auth('test-user')).json();assert detail['state']=='COMPLETED';assert detail['progress']==1
    assert client.get(f'/api/v1/training/jobs/{job_id}/logs',headers=auth('test-user')).status_code==200
    assert client.get(f'/api/v1/training/jobs/{job_id}/candidate',headers=auth('test-user')).json()['status']=='UNEVALUATED'
    with app.state.session_factory() as session:
        assert session.scalar(select(TrainingCheckpoint).where(TrainingCheckpoint.job_id==job_id));assert session.scalar(select(TrainingCandidate).where(TrainingCandidate.job_id==job_id))


def test_cancel_resume_lease_recovery_and_permissions(app,client,settings,tmp_path):
    version_id=setup_assets(app,client,settings,tmp_path)
    assert client.post('/api/v1/training/jobs',headers={**auth('viewer-user'),'Idempotency-Key':'no'},json=request(version_id)).status_code==403
    created=client.post('/api/v1/training/jobs',headers={**auth('test-user'),'Idempotency-Key':'cancel'},json=request(version_id)).json()[0];job_id=created['id']
    cancelled=client.post(f'/api/v1/training/jobs/{job_id}/cancel',headers=auth('test-user'));assert cancelled.json()['state']=='CANCELLED'
    assert client.post(f'/api/v1/training/jobs/{job_id}/resume',headers=auth('test-user'),json={}).status_code==422
    with app.state.session_factory() as session:
        job=session.get(TrainingJob,job_id);checkpoint=TrainingCheckpoint(job_id=job.id,epoch=1,weights_storage_key=f'training/{job.id}/resume.pdparams',weights_sha256='a'*64,compatibility={'training_type':job.training_type,'base_asset':job.base_asset,'dataset_version_id':job.dataset_version_id},created_at=utcnow());session.add(checkpoint);app.state.storage.write_bytes(checkpoint.weights_storage_key,b'resume');session.commit()
    resumed=client.post(f'/api/v1/training/jobs/{job_id}/resume',headers=auth('test-user'),json={});assert resumed.status_code==200;assert resumed.json()['state']=='QUEUED'
    with app.state.session_factory() as session:
        claimed=claim_job(session,settings,'dead-worker');claimed.state='RUNNING';claimed.lease_expires_at=utcnow()-timedelta(seconds=1);session.commit();assert recover_expired(session)==1;assert session.get(TrainingJob,job_id).state=='INTERRUPTED'


def test_preflight_failure_is_persisted(app,client,settings,tmp_path):
    version_id=setup_assets(app,client,settings,tmp_path);settings.training_runtime_root=tmp_path/'missing-runtime'
    job_id=client.post('/api/v1/training/jobs',headers={**auth('test-user'),'Idempotency-Key':'bad-runtime'},json=request(version_id)).json()[0]['id']
    with app.state.session_factory() as session:claim_job(session,settings,'worker')
    execute_job(app.state.session_factory,settings,app.state.storage,job_id,FakeRunner())
    detail=client.get(f'/api/v1/training/jobs/{job_id}',headers=auth('test-user')).json();assert detail['state']=='FAILED';assert detail['error_code']=='PREFLIGHT_FAILED'
