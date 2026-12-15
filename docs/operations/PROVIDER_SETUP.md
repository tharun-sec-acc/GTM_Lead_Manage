# Provider verification

Use an isolated workspace, test account and approved nonproduction credentials. Save through the integration vault and inspect GET /api/tenant-integrations/marketplace. POST /api/tenant-integrations/{provider}/test may contact the provider for WhatsApp or Vonage. The remaining supported configuration checks establish field presence only.

Record provider account identity, scopes, verification timestamp and allowed operation. Test webhooks with provider-signed fixtures including wrong-account and duplicate cases. Follow the [external matrix](../testing/EXTERNAL_VERIFICATION_MATRIX.md). Obtain explicit authorization before any paid call, send, advertising mutation or live payment.
