#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; TMP_DIR="$(mktemp -d)"; AI_PID=""; GO_PID=""; CREATED=0
set -a; . "$ROOT_DIR/deploy/.env"; set +a
. "$ROOT_DIR/deploy/scripts/select-chat-profile.sh"
cleanup(){ status=$?; for pid in "$GO_PID" "$AI_PID"; do if [[ -n "$pid" ]]; then kill "$pid" >/dev/null 2>&1||true; wait "$pid" 2>/dev/null||true; fi; done; if [[ "$CREATED" == 1 ]]; then rm -f "$ROOT_DIR/api/setting.yaml"; fi; if [[ "$status" == 0 ]]; then rm -rf "$TMP_DIR"; else echo "DEBUG_LOG_DIR=$TMP_DIR"; fi; }
trap cleanup EXIT
if ! command -v go >/dev/null && [[ -x "$HOME/go/bin/go" ]]; then export PATH="$HOME/go/bin:$PATH"; fi
export ROOT_DIR TMP_DIR
python3 - <<'PY'
import os
from pathlib import Path
r=Path(os.environ['ROOT_DIR']);c=(r/'api/setting.example.yaml').read_text().replace('addr: 8080','addr: 18080',1).replace('signing-key: please-change-me-use-openssl-rand-base64-48',f"signing-key: {os.environ['PDL_JWT_SECRET']}",1).replace('log-mode: info','log-mode: warn',1).replace('director: logs',f"director: {os.environ['TMP_DIR']}/logs",1);(r/'api/setting.yaml').write_text(c);(r/'api/setting.yaml').chmod(0o600)
PY
CREATED=1
(cd "$ROOT_DIR/api" && go run main.go -db) >/dev/null 2>&1
(cd "$ROOT_DIR/ai" && .venv/bin/alembic upgrade head) >/dev/null 2>&1
(cd "$ROOT_DIR/api" && go build -o "$TMP_DIR/server" .)
(cd "$ROOT_DIR/ai" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000 --log-level warning) >"$TMP_DIR/ai.log" 2>&1 & AI_PID=$!
(cd "$ROOT_DIR/api" && GOVUEADMIN_TEST_CAPTCHA=0000 "$TMP_DIR/server") >"$TMP_DIR/go.log" 2>&1 & GO_PID=$!
for _ in $(seq 1 30); do if curl -sf http://127.0.0.1:18080/healthz >/dev/null && curl -sf -H "X-Service-Token: $PDL_SERVICE_TOKEN" http://127.0.0.1:18000/internal/health >/dev/null 2>&1; then break; fi; sleep 1; done
cd "$ROOT_DIR/ai"
.venv/bin/python -m pytest tests/test_chat_faults.py -v
.venv/bin/python - <<'PY'
import hashlib,os,time,uuid,httpx
from sqlalchemy import create_engine,select
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models import Conversation,Document,DocumentChunk,DocumentVersion,Message
from app.providers.openai_embedding import OpenAICompatibleEmbeddingProvider
base='http://127.0.0.1:18080';settings=get_settings();engine=create_engine(settings.pg_dsn);provider=OpenAICompatibleEmbeddingProvider(settings)
doc=uuid.uuid5(uuid.NAMESPACE_URL,'recovery-doc');version=uuid.uuid5(uuid.NAMESPACE_URL,'recovery-version');conversation=None;kb=None
try:
 with httpx.Client(timeout=60) as http:
  cap=http.get(base+'/api/v1/system/captcha').json()['data']['captchaId'];token=http.post(base+'/api/v1/system/login',json={'username':'admin','password':'admin123','captchaId':cap,'captchaCode':'0000'}).json()['data']['token'];headers={'Authorization':'Bearer '+token}
  kb=http.post(base+'/api/v1/knowledge-bases',headers=headers,json={'name':'PROVIDER_RECOVERY取消恢复'}).json()['id'];vector=provider.embed(['正式员工每年带薪年假十五天。'])[0]
  with Session(engine) as s:
   content='正式员工每年带薪年假十五天。'.encode()
   s.add(Document(id=doc,kb_id=uuid.UUID(kb),object_key='recovery/source',filename='手册.md',mime_type='text/markdown',status='ready',enabled=True,current_version=1));s.add(DocumentVersion(id=version,document_id=doc,version=1,object_key='recovery/source',filename='手册.md',mime_type='text/markdown',content_hash=hashlib.sha256(content).hexdigest(),size_bytes=len(content),parser='markdown',embedding_model=settings.embedding_model,chunker_version='v1',status='ready'));s.flush();s.add(DocumentChunk(id=uuid.uuid4(),document_version_id=version,kb_id=uuid.UUID(kb),chunk_index=0,content='正式员工每年带薪年假十五天。',content_hash='recovery',token_count=10,embedding=vector));s.commit()
  conversation=http.post(base+'/api/v1/conversations',headers=headers,json={'title':'取消恢复'}).json()['id']
  with http.stream('POST',base+'/api/v1/chat/completions',headers=headers,json={'conversation_id':conversation,'question':'请详细解释正式员工年假制度并分段说明。','kb_ids':[kb]}) as response:
   for line in response.iter_lines():
    if line.startswith('data:') and 'text' in line: break
  cancelled=False
  for _ in range(50):
   with Session(engine) as s:
    item=s.scalar(select(Message).where(Message.conversation_id==uuid.UUID(conversation),Message.outcome=='cancelled'))
    if item: cancelled=True;break
   time.sleep(.1)
  with Session(engine) as s:
   outcomes=[(item.role,item.outcome,len(item.content or '')) for item in s.scalars(select(Message).where(Message.conversation_id==uuid.UUID(conversation))).all()]
  assert cancelled,f'取消后未持久化 cancelled: {outcomes}'
  events=[]
  with http.stream('POST',base+'/api/v1/chat/completions',headers=headers,json={'conversation_id':conversation,'question':'正式员工年假多少天？','kb_ids':[kb]}) as response:
   for line in response.iter_lines():
    if line.startswith('event:'):events.append(line[6:].strip())
  assert events[-1]=='done' and 'token' in events
  http.delete(base+f'/api/v1/knowledge-bases/{kb}',headers=headers);kb=None
 print('PASS real first-token disconnect persists cancelled and subsequent question succeeds without replay')
finally:
 provider.close()
 with Session(engine) as s:
  if conversation:
   item=s.get(Conversation,uuid.UUID(conversation))
   if item:s.delete(item)
  item=s.get(Document,doc)
  if item:s.delete(item)
  s.commit()
 engine.dispose()
PY
echo "PROVIDER_RECOVERY ACCEPTANCE PASSED"
