#!/bin/sh
set -eu

mc alias set local http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
mc mb --ignore-existing "local/$PDL_MINIO_BUCKET"
mc anonymous set none "local/$PDL_MINIO_BUCKET"

if mc admin user info local "$PDL_MINIO_ACCESS_KEY" >/dev/null 2>&1; then
  mc admin user enable local "$PDL_MINIO_ACCESS_KEY"
else
  mc admin user add local "$PDL_MINIO_ACCESS_KEY" "$PDL_MINIO_SECRET_KEY"
fi

cat >/tmp/pdl-bucket-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:ListBucket", "s3:GetBucketLocation", "s3:ListBucketMultipartUploads"],
      "Resource": ["arn:aws:s3:::$PDL_MINIO_BUCKET"]
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"],
      "Resource": ["arn:aws:s3:::$PDL_MINIO_BUCKET/*"]
    }
  ]
}
EOF

if ! mc admin policy create local pdl-bucket-rw /tmp/pdl-bucket-policy.json; then
  mc admin policy update local pdl-bucket-rw /tmp/pdl-bucket-policy.json
fi
mc admin policy attach local pdl-bucket-rw --user "$PDL_MINIO_ACCESS_KEY"
