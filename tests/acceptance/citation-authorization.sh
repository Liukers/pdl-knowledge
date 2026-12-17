#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)";TMP_DIR="$(mktemp -d)";AI_PID="";GO_PID="";CREATED=0
set -a;. "$ROOT_DIR/deploy/.env";set +a
cleanup(){ for pid in "$GO_PID" "$AI_PID";do if [[ -n "$pid" ]];then kill "$pid" >/dev/null 2>&1||true;wait "$pid" 2>/dev/null||true;fi;done;if [[ "$CREATED" == 1 ]];then rm -f "$ROOT_DIR/api/setting.yaml";fi;rm -rf "$TMP_DIR";}
trap cleanup EXIT
if ! command -v go >/dev/null&&[[ -x "$HOME/go/bin/go" ]];then export PATH="$HOME/go/bin:$PATH";fi
export ROOT_DIR TMP_DIR
python3 - <<'PY'
import os
from pathlib import Path
r=Path(os.environ['ROOT_DIR']);c=(r/'api/setting.example.yaml').read_text().replace('addr: 8080','addr: 18080',1).replace('signing-key: please-change-me-use-openssl-rand-base64-48',f"signing-key: {os.environ['PDL_JWT_SECRET']}",1).replace('log-mode: info','log-mode: warn',1).replace('director: logs',f"director: {os.environ['TMP_DIR']}/logs",1);(r/'api/setting.yaml').write_text(c);(r/'api/setting.yaml').chmod(0o600)
PY
CREATED=1
(cd "$ROOT_DIR/api"&&go run main.go -db)>/dev/null 2>&1
(cd "$ROOT_DIR/ai"&&.venv/bin/alembic upgrade head)>/dev/null 2>&1
(cd "$ROOT_DIR/api"&&go build -o "$TMP_DIR/server" .)
(cd "$ROOT_DIR/ai"&&.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000 --log-level warning)>"$TMP_DIR/ai.log" 2>&1&AI_PID=$!
(cd "$ROOT_DIR/api"&&GOVUEADMIN_TEST_CAPTCHA=0000 "$TMP_DIR/server")>"$TMP_DIR/go.log" 2>&1&GO_PID=$!
for _ in $(seq 1 30);do if curl -sf http://127.0.0.1:18080/healthz >/dev/null&&curl -sf -H "X-Service-Token: $PDL_SERVICE_TOKEN" http://127.0.0.1:18000/internal/health >/dev/null 2>&1;then break;fi;sleep 1;done
cd "$ROOT_DIR/ai"
.venv/bin/python -m pytest tests/test_citations.py -v
.venv/bin/python - <<'PY'
import hashlib,uuid,httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models import Citation,Conversation,Document,DocumentChunk,DocumentVersion,Message
base='http://127.0.0.1:18080';settings=get_settings();engine=create_engine(settings.pg_dsn)
doc=uuid.uuid5(uuid.NAMESPACE_URL,'citation-doc');version=uuid.uuid5(uuid.NAMESPACE_URL,'citation-version');chunk=uuid.uuid5(uuid.NAMESPACE_URL,'citation-chunk');conversation=uuid.uuid5(uuid.NAMESPACE_URL,'citation-conv');citation=uuid.uuid5(uuid.NAMESPACE_URL,'citation-citation');reader_id=guest_id=kb=None
try:
 with httpx.Client(timeout=30) as http:
  def login(name,pw):
   cap=http.get(base+'/api/v1/system/captcha').json()['data']['captchaId'];return http.post(base+'/api/v1/system/login',json={'username':name,'password':pw,'captchaId':cap,'captchaCode':'0000'}).json()['data']['token']
  admin_token=login('admin','admin123');admin={'Authorization':'Bearer '+admin_token}
  reader_id=http.post(base+'/api/v1/system/users',headers=admin,json={'username':'citation_reader','password':'Test123!','roleId':2,'status':1}).json()['data'];guest_id=http.post(base+'/api/v1/system/users',headers=admin,json={'username':'citation_guest','password':'Test123!','roleId':2,'status':1}).json()['data']
  kb=http.post(base+'/api/v1/knowledge-bases',headers=admin,json={'name':'CITATION_AUTHORIZATION引用重校验'}).json()['id'];http.put(base+f'/api/v1/knowledge-bases/{kb}/members',headers=admin,json={'members':[{'user_id':reader_id,'role':'reader'}]})
  with Session(engine) as s:
   content='真实引用原文'.encode()
   s.add(Document(id=doc,kb_id=uuid.UUID(kb),object_key='citation/source',filename='制度.md',mime_type='text/markdown',status='ready',enabled=True,current_version=1));s.add(DocumentVersion(id=version,document_id=doc,version=1,object_key='citation/source',filename='制度.md',mime_type='text/markdown',content_hash=hashlib.sha256(content).hexdigest(),size_bytes=len(content),parser='markdown',embedding_model=settings.embedding_model,chunker_version='v1',status='ready'));s.flush();s.add(DocumentChunk(id=chunk,document_version_id=version,kb_id=uuid.UUID(kb),chunk_index=0,content='真实引用原文',content_hash='citation',token_count=4,embedding=[0.0]*1024));s.add(Conversation(id=conversation,user_id=reader_id,title='引用'));s.flush();s.add(Message(id=uuid.uuid4(),conversation_id=conversation,role='user',content='问题',authorized_kb_ids=[kb]));assistant=uuid.uuid4();s.add(Message(id=assistant,conversation_id=conversation,role='assistant',content='回答[1]',outcome='answered'));s.flush();s.add(Citation(id=citation,message_id=assistant,chunk_id=chunk,ordinal=1,snippet='真实引用原文'));s.commit()
  reader={'Authorization':'Bearer '+login('citation_reader','Test123!')};guest={'Authorization':'Bearer '+login('citation_guest','Test123!')}
  ok=http.get(base+f'/api/v1/citations/{citation}',headers=reader);assert ok.status_code==200 and ok.json()['accessible'] and ok.json()['content']=='真实引用原文',ok.text
  assert http.get(base+f'/api/v1/citations/{citation}',headers=guest).status_code==403
  http.put(base+f'/api/v1/knowledge-bases/{kb}/members',headers=admin,json={'members':[]});revoked=http.get(base+f'/api/v1/citations/{citation}',headers=reader);assert revoked.json()=={'accessible':False,'reason':'来源已不可访问'}
  http.put(base+f'/api/v1/knowledge-bases/{kb}/members',headers=admin,json={'members':[{'user_id':reader_id,'role':'reader'}]})
  with Session(engine) as s:item=s.get(Document,doc);item.enabled=False;s.commit()
  assert http.get(base+f'/api/v1/citations/{citation}',headers=reader).json()['accessible'] is False
  with Session(engine) as s:item=s.get(Document,doc);s.delete(item);s.commit()
  deleted=http.get(base+f'/api/v1/citations/{citation}',headers=reader);assert deleted.json()['accessible'] is False and 'content' not in deleted.json()
  http.delete(base+f'/api/v1/system/users/{guest_id}',headers=admin);http.delete(base+f'/api/v1/system/users/{reader_id}',headers=admin);http.delete(base+f'/api/v1/knowledge-bases/{kb}',headers=admin);kb=None
 print('PASS real citations, cross-user 403, revoke/disable/delete source rechecks')
finally:
 with Session(engine) as s:
  item=s.get(Conversation,conversation)
  if item:s.delete(item)
  item=s.get(Document,doc)
  if item:s.delete(item)
  s.commit()
 engine.dispose()
PY
echo "CITATION_AUTHORIZATION ACCEPTANCE PASSED"
