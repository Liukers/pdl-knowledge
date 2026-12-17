#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
set -a; . "$ROOT_DIR/deploy/.env"; set +a
cd "$ROOT_DIR/ai"
.venv/bin/python - <<'PY'
import hashlib
import os
import uuid
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models import Document, DocumentChunk, DocumentVersion
from app.providers.openai_embedding import OpenAICompatibleEmbeddingProvider
from app.retrieval import retrieve

settings=get_settings(); engine=create_engine(settings.pg_dsn); provider=OpenAICompatibleEmbeddingProvider(settings)
kb_a=uuid.uuid5(uuid.NAMESPACE_URL,'retrieval-a'); kb_b=uuid.uuid5(uuid.NAMESPACE_URL,'retrieval-b')
docs={name:uuid.uuid5(uuid.NAMESPACE_URL,'retrieval-'+name) for name in ('a','b','disabled','old')}
versions={name:uuid.uuid5(uuid.NAMESPACE_URL,'retrieval-v-'+name) for name in ('a','b','disabled','old1','old2')}
try:
    vector=provider.embed(['员工年假十五天制度'])[0]
    with Session(engine) as session:
        for name,kb in [('a',kb_a),('b',kb_b),('disabled',kb_b),('old',kb_a)]:
            current=2 if name=='old' else 1
            session.add(Document(id=docs[name],kb_id=kb,object_key=f'retrieval/{name}',filename=f'{name}.md',mime_type='text/markdown',status='ready',enabled=name!='disabled',current_version=current))
        for name,doc,version in [('a','a',1),('b','b',1),('disabled','disabled',1),('old1','old',1),('old2','old',2)]:
            content=f'# {doc}\n'.encode()
            session.add(DocumentVersion(id=versions[name],document_id=docs[doc],version=version,object_key=f'retrieval/{doc}',filename=f'{doc}.md',mime_type='text/markdown',content_hash=hashlib.sha256(content).hexdigest(),size_bytes=len(content),parser='markdown',embedding_model=settings.embedding_model,chunker_version='v1',status='ready'))
        session.flush()
        for index in range(25):
            session.add(DocumentChunk(id=uuid.uuid5(uuid.NAMESPACE_URL,f'retrieval-a-{index}'),document_version_id=versions['a'],kb_id=kb_a,chunk_index=index,heading_path=['section',str(index)],content=f'员工年假十五天制度 {index}',content_hash=f'a{index}',token_count=10,embedding=vector))
        for name,kb in [('b',kb_b),('disabled',kb_b),('old1',kb_a),('old2',kb_a)]:
            session.add(DocumentChunk(id=uuid.uuid5(uuid.NAMESPACE_URL,'retrieval-chunk-'+name),document_version_id=versions[name],kb_id=kb,chunk_index=0,heading_path=[],content='B知识库蜜罐或旧版本',content_hash=name,token_count=10,embedding=vector))
        session.commit()
        only_a=retrieve(session,[kb_a],vector)
        assert len(only_a)==8 and all(candidate.chunk.kb_id==kb_a for candidate in only_a)
        assert all(candidate.chunk.document_version_id not in (versions['b'],versions['disabled'],versions['old1']) for candidate in only_a[:5])
        first=[candidate.chunk.id for candidate in only_a[:5]]
        second=[candidate.chunk.id for candidate in retrieve(session,[kb_a],vector)[:5]]
        assert first==second
        mixed=retrieve(session,[kb_a,kb_b],vector)
        assert all(candidate.chunk.kb_id in (kb_a,kb_b) for candidate in mixed)
        assert retrieve(session,[],vector)==[]
        old=retrieve(session,[kb_a],vector,candidate_limit=100,top_k=100)
        assert all(candidate.chunk.document_version_id!=versions['old1'] for candidate in old)
        assert not any(candidate.chunk.document_version_id==versions['disabled'] for candidate in old)
    print(f'PASS candidate 20, Top 8, deterministic Top 5, B honeypot isolation, disabled/current filters; usage={provider.last_usage}')
finally:
    provider.close()
    with Session(engine) as session:
        for document_id in docs.values():
            document=session.get(Document,document_id)
            if document: session.delete(document)
        session.commit()
    engine.dispose()
print('AUTHORIZED_RETRIEVAL ACCEPTANCE PASSED')
PY
