#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP_DIR="$(mktemp -d)"
AI_PID=""; GO_PID=""; CREATED_SETTING=0
set -a; . "$ROOT_DIR/deploy/.env"; set +a
cleanup() {
  for pid in "$GO_PID" "$AI_PID"; do if [[ -n "$pid" ]]; then kill "$pid" >/dev/null 2>&1 || true; wait "$pid" 2>/dev/null || true; fi; done
  if [[ "$CREATED_SETTING" == "1" ]]; then rm -f -- "$ROOT_DIR/api/setting.yaml"; fi
  rm -rf -- "$TMP_DIR"
}
trap cleanup EXIT
if ! command -v go >/dev/null && [[ -x "$HOME/go/bin/go" ]]; then export PATH="$HOME/go/bin:$PATH"; fi
export ROOT_DIR TMP_DIR
python3 - <<'PY'
import os
from pathlib import Path
root=Path(os.environ['ROOT_DIR'])
c=(root/'api/setting.example.yaml').read_text().replace('addr: 8080','addr: 18080',1)
c=c.replace('signing-key: please-change-me-use-openssl-rand-base64-48',f"signing-key: {os.environ['PDL_JWT_SECRET']}",1)
c=c.replace('log-mode: info','log-mode: warn',1).replace('director: logs',f"director: {os.environ['TMP_DIR']}/logs",1)
(root/'api/setting.yaml').write_text(c); (root/'api/setting.yaml').chmod(0o600)
PY
CREATED_SETTING=1
(cd "$ROOT_DIR/api" && go run main.go -db) >/dev/null 2>&1
(cd "$ROOT_DIR/ai" && .venv/bin/alembic upgrade head) >/dev/null 2>&1
(cd "$ROOT_DIR/api" && go build -o "$TMP_DIR/api-server" .)
(cd "$ROOT_DIR/ai" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000 --log-level warning) >"$TMP_DIR/ai.log" 2>&1 & AI_PID=$!
(cd "$ROOT_DIR/api" && GOVUEADMIN_TEST_CAPTCHA=0000 "$TMP_DIR/api-server") >"$TMP_DIR/go.log" 2>&1 & GO_PID=$!
for _ in $(seq 1 30); do if curl --silent --fail http://127.0.0.1:18080/healthz >/dev/null 2>&1 && curl --silent --fail -H "X-Service-Token: $PDL_SERVICE_TOKEN" http://127.0.0.1:18000/internal/health >/dev/null 2>&1; then break; fi; sleep 1; done
cd "$ROOT_DIR/ai"
.venv/bin/python -m app.worker --once --owner conversation-cli
.venv/bin/python - <<'PY'
import hashlib
import os
import uuid
from datetime import UTC, datetime, timedelta
import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models import Conversation, Document, DocumentVersion, IngestJob
from app.worker import Worker

base='http://127.0.0.1:18080'; ai='http://127.0.0.1:18000'
settings=get_settings(); engine=create_engine(settings.pg_dsn)
conversations=[]
with httpx.Client(timeout=20) as http:
    def login(name,password):
        cap=http.get(base+'/api/v1/system/captcha').json()['data']['captchaId']
        return http.post(base+'/api/v1/system/login',json={'username':name,'password':password,'captchaId':cap,'captchaCode':'0000'}).json()['data']['token']
    admin_token=login('admin','admin123'); admin={'Authorization':'Bearer '+admin_token}
    username='conversation_'+uuid.uuid4().hex[:10]
    user=http.post(base+'/api/v1/system/users',headers=admin,json={'username':username,'password':'Test123!','roleId':2,'status':1}).json()['data']
    user_token=login(username,'Test123!'); user_headers={'Authorization':'Bearer '+user_token}
    a=http.post(base+'/api/v1/conversations',headers=admin,json={'title':'管理员会话'}); assert a.status_code==201,a.text
    b=http.post(base+'/api/v1/conversations',headers=user_headers,json={'title':'用户会话'}); assert b.status_code==201,b.text
    a_id=a.json()['id']; b_id=b.json()['id']; conversations=[a_id,b_id]
    admin_items=http.get(base+'/api/v1/conversations',headers=admin).json()['items'];user_items=http.get(base+'/api/v1/conversations',headers=user_headers).json()['items']
    assert a_id in {item['id'] for item in admin_items} and b_id not in {item['id'] for item in admin_items}
    assert b_id in {item['id'] for item in user_items} and a_id not in {item['id'] for item in user_items}
    assert http.get(base+f'/api/v1/conversations/{b_id}/messages',headers=admin).status_code==403
    assert http.get(base+f'/api/v1/conversations/{a_id}/messages',headers=user_headers).status_code==403
    internal={'X-Service-Token':os.environ['PDL_SERVICE_TOKEN'],'X-Request-ID':str(uuid.uuid4())}
    message=http.post(ai+f'/internal/conversations/{a_id}/messages',headers=internal,json={'user_id':1,'original_question':'年假？','content':'年假？','authorized_kb_ids':[str(uuid.uuid4())]})
    assert message.status_code==200,message.text
    messages=http.get(base+f'/api/v1/conversations/{a_id}/messages',headers=admin).json()['items']
    assert len(messages)==1 and len(messages[0]['authorized_kb_ids'])==1
    http.delete(base+f'/api/v1/system/users/{user}',headers=admin)
print('PASS two-user ownership, lists, forbidden reads and authorized_kb_ids snapshot')

worker=Worker(settings,owner='conversation-final-crash')
doc_id=uuid.uuid5(uuid.NAMESPACE_URL,'conversation-final-doc'); version_id=uuid.uuid5(uuid.NAMESPACE_URL,'conversation-final-version'); job_id=uuid.uuid5(uuid.NAMESPACE_URL,'conversation-final-job')
try:
    with Session(engine) as session:
        session.add(Document(id=doc_id,kb_id=doc_id,object_key='conversation/final',filename='final.md',mime_type='text/markdown'))
        content=b'# Final-attempt fixture\n'
        session.add(DocumentVersion(id=version_id,document_id=doc_id,version=1,object_key='conversation/final',filename='final.md',mime_type='text/markdown',content_hash=hashlib.sha256(content).hexdigest(),size_bytes=len(content),parser='markdown',embedding_model=settings.embedding_model,chunker_version='v1'))
        session.add(IngestJob(id=job_id,document_version_id=version_id,status='running',attempts=1,max_attempts=1,lease_owner='dead',lease_expires_at=datetime.now(UTC)-timedelta(seconds=1)))
        session.commit()
    assert worker.claim() is None
    with Session(engine) as session:
        job=session.get(IngestJob,job_id); document=session.get(Document,doc_id)
        assert job.status=='failed' and document.status=='failed' and '最后一次尝试' in document.failure_reason
    print('PASS final-attempt expired running task reaches failed')
finally:
    worker.close()
    with Session(engine) as session:
        for cid in conversations:
            item=session.get(Conversation,uuid.UUID(cid))
            if item: session.delete(item)
        document=session.get(Document,doc_id)
        if document: session.delete(document)
        session.commit()
    engine.dispose()
PY
echo "CONVERSATION_AUTHORIZATION ACCEPTANCE PASSED"
