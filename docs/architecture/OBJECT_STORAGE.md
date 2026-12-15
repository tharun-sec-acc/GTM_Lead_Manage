# Object storage

New keys use a storage type, SHA-256 workspace namespace and random ID. The database authorizes the owning record. A hash is not an access control. The local adapter rejects malformed keys and symbolic links. Legacy local keys still require the original volume.

ATTACHMENT_S3_BUCKET opts new objects into the S3 adapter. Configure a private bucket, workload identity, narrow GetObject, PutObject and DeleteObject permissions, and a provider supporting AES256 server-side encryption. Set ATTACHMENT_S3_ENDPOINT only for a trusted S3-compatible endpoint. Use the same configuration on API and workers. Verify a synthetic upload, read and deletion before use. Retain bucket access while any s3_ key exists. Automatic migration of old files, antivirus scanning and object recovery tests remain open.
