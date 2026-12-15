# Backup and restore

Use the [tested script procedure](../architecture-modernization/OPERATIONS.md). Require encryption and keep the secret file separately. Retain independent off-host copies of the dump, sidecar digest and object snapshot.

For each drill record source and target revisions, timestamps, counts by organization and a sample of restored document digests. Check failed decryption, damaged data and low disk conditions. The supplied scripts do not schedule themselves or replicate archives.
