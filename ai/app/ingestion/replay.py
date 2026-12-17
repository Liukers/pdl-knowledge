import io
import uuid

from minio import Minio


def replay_key(document_version_id: uuid.UUID) -> str:
    return f"parsed/{document_version_id}/content.txt"


def store_replay(client: Minio, bucket: str, document_version_id: uuid.UUID, text: str) -> str:
    if not text.strip():
        raise ValueError("不能保存空回放文本")
    content = text.encode("utf-8")
    key = replay_key(document_version_id)
    client.put_object(
        bucket, key, io.BytesIO(content), len(content), content_type="text/plain; charset=utf-8"
    )
    return key
