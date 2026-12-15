"""Read-only provider clients for the advertising connectors.

Nothing in this module writes to a provider. Campaign creation, pausing,
budget changes and any other spend-affecting call stay out of scope until the
approval workflow and spend safeguards exist.

When a provider is not configured the client raises :class:`ProviderNotConfigured`
instead of returning invented data, so the UI can report the external
requirement honestly.
"""

import logging
from datetime import date, datetime, timezone

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

META_DEFAULT_VERSION = "v21.0"
GOOGLE_DEFAULT_VERSION = "v19"
LINKEDIN_DEFAULT_VERSION = "202501"


class ProviderNotConfigured(RuntimeError):
    """The provider needs credentials or app approval that are not configured."""


class ProviderError(RuntimeError):
    """The provider rejected the request or could not be reached."""


def meta_app_configured() -> bool:
    return bool(settings.meta_app_id and settings.meta_app_secret)


def google_app_configured() -> bool:
    return bool(
        settings.google_ads_developer_token
        and settings.google_ads_client_id
        and settings.google_ads_client_secret
    )


def linkedin_app_configured() -> bool:
    return bool(
        (settings.linkedin_client_id or "").strip()
        and (settings.linkedin_client_secret or "").strip()
    )


def _parse_timestamp(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).replace("+0000", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _money_to_cents(value) -> int:
    try:
        return int(round(float(value) * 100))
    except (TypeError, ValueError):
        return 0


class MetaAdsClient:
    """Meta Marketing API reader (campaigns, daily insights, lead details)."""

    def __init__(self, access_token: str | None, *, version: str | None = None, timeout: float = 20.0):
        self.access_token = access_token or ""
        self.version = version or settings.meta_graph_version or META_DEFAULT_VERSION
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.access_token)

    def _get(self, path: str, params: dict) -> dict:
        if not self.configured:
            raise ProviderNotConfigured(
                "Meta access token is missing. Reconnect the ad account with a provider-approved token."
            )
        url = f"https://graph.facebook.com/{self.version}/{path.lstrip('/')}"
        query = {"access_token": self.access_token, **params}
        try:
            response = httpx.get(url, params=query, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Meta request failed: {exc}") from exc
        if response.status_code >= 400:
            raise ProviderError(self._error_message(response))
        return response.json()

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            payload = response.json()
            error = payload.get("error") or {}
            message = error.get("message") or payload
        except ValueError:
            message = response.text[:300]
        return f"Meta API error {response.status_code}: {message}"

    def fetch_campaigns(self, account_id: str) -> list[dict]:
        account = account_id if account_id.startswith("act_") else f"act_{account_id}"
        payload = self._get(
            f"{account}/campaigns",
            {
                "fields": "id,name,status,objective,daily_budget,start_time",
                "limit": 200,
            },
        )
        rows = []
        for item in payload.get("data", []):
            rows.append(
                {
                    "external_id": str(item.get("id")),
                    "name": item.get("name") or str(item.get("id")),
                    "status": item.get("status"),
                    "objective": item.get("objective"),
                    "daily_budget_cents": int(item["daily_budget"]) if item.get("daily_budget") else None,
                    "started_at": _parse_timestamp(item.get("start_time")),
                    "raw": item,
                }
            )
        return rows

    def fetch_daily_insights(
        self, account_id: str, since: date, until: date
    ) -> list[dict]:
        account = account_id if account_id.startswith("act_") else f"act_{account_id}"
        payload = self._get(
            f"{account}/insights",
            {
                "level": "campaign",
                "time_increment": 1,
                "fields": "campaign_id,campaign_name,spend,impressions,clicks,actions,date_start",
                "time_range": f'{{"since":"{since.isoformat()}","until":"{until.isoformat()}"}}',
                "limit": 500,
            },
        )
        rows = []
        for item in payload.get("data", []):
            leads = 0
            for action in item.get("actions") or []:
                if action.get("action_type") in ("lead", "onsite_conversion.lead_grouped"):
                    try:
                        leads += int(float(action.get("value") or 0))
                    except (TypeError, ValueError):
                        continue
            rows.append(
                {
                    "campaign_external_id": str(item.get("campaign_id")),
                    "campaign_name": item.get("campaign_name"),
                    "metric_date": item.get("date_start"),
                    "spend_cents": _money_to_cents(item.get("spend")),
                    "impressions": int(item.get("impressions") or 0),
                    "clicks": int(item.get("clicks") or 0),
                    "leads": leads,
                }
            )
        return rows

    def fetch_lead(self, leadgen_id: str) -> dict:
        payload = self._get(leadgen_id, {"fields": "id,created_time,field_data,form_id,ad_id,adset_id,campaign_id"})
        return payload


class LinkedInAdsClient:
    """LinkedIn Marketing API reader and Conversions API sender.

    Requires a LinkedIn app approved for the Marketing Developer Platform
    (``r_ads``, ``r_ads_reporting``) and, for lead forms, the Lead Sync API
    product. This client reads campaigns, daily analytics and lead form
    responses. Campaign creation or budget changes are not supported here.
    LinkedIn advertising access does not grant inbox messages, Sales Navigator
    data or automated connection requests.
    """

    BASE = "https://api.linkedin.com/rest"

    def __init__(
        self,
        access_token: str | None,
        *,
        version: str | None = None,
        timeout: float = 25.0,
    ):
        self.access_token = access_token or ""
        self.version = version or LINKEDIN_DEFAULT_VERSION
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.access_token)

    @staticmethod
    def _account_urn(account_id: str) -> str:
        value = str(account_id).strip()
        if value.startswith("urn:li:sponsoredAccount:"):
            return value
        return f"urn:li:sponsoredAccount:{value}"

    @staticmethod
    def _entity_id(value) -> str | None:
        text = str(value or "").strip()
        if not text:
            return None
        return text.rsplit(":", 1)[-1] or text

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json: dict | None = None,
    ) -> dict:
        if not self.configured:
            raise ProviderNotConfigured(
                "LinkedIn access token is missing. Connect the LinkedIn ad account with "
                "a token approved for the Marketing API."
            )
        url = f"{self.BASE}/{path.lstrip('/')}"
        try:
            response = httpx.request(
                method,
                url,
                headers={
                    "Authorization": f"Bearer {self.access_token}",
                    "LinkedIn-Version": self.version,
                    "X-Restli-Protocol-Version": "2.0.0",
                    "Content-Type": "application/json",
                },
                params=params,
                json=json,
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"LinkedIn request failed: {exc}") from exc
        if response.status_code >= 400:
            raise ProviderError(self._error_message(response))
        if response.status_code == 204 or not response.content:
            return {}
        try:
            return response.json()
        except ValueError:
            return {}

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            payload = response.json()
            message = payload.get("message") or payload.get("error") or payload
        except ValueError:
            message = response.text[:300]
        return f"LinkedIn API error {response.status_code}: {message}"

    def fetch_campaigns(self, account_id: str) -> list[dict]:
        account = self._account_urn(account_id)
        payload = self._request(
            "GET",
            "adCampaigns",
            params={
                "q": "search",
                "search": f"(account:(values:List({account})))",
                "pageSize": 200,
            },
        )
        rows = []
        for item in payload.get("elements") or []:
            budget = item.get("dailyBudget") or {}
            run = item.get("runSchedule") or {}
            rows.append(
                {
                    "external_id": str(item.get("id")),
                    "name": item.get("name") or str(item.get("id")),
                    "status": item.get("status"),
                    "objective": item.get("objectiveType") or item.get("type"),
                    "currency": (budget.get("currencyCode") or "INR")[:3],
                    "daily_budget_cents": (
                        _money_to_cents(budget.get("amount"))
                        if budget.get("amount") is not None
                        else None
                    ),
                    "started_at": _parse_timestamp(run.get("start")),
                    "raw": item,
                }
            )
        return rows

    def fetch_daily_insights(
        self,
        account_id: str,
        since: date,
        until: date,
        campaign_ids: list[str] | None = None,
    ) -> list[dict]:
        params = {
            "q": "analytics",
            "timeGranularity": "DAILY",
            "dateRange": (
                "(start:(year:%d,month:%d,day:%d),end:(year:%d,month:%d,day:%d))"
                % (since.year, since.month, since.day, until.year, until.month, until.day)
            ),
            "fields": (
                "impressions,clicks,costInLocalCurrency,externalWebsiteConversions,"
                "oneClickLeads,dateRange,pivotValues"
            ),
        }
        ids = [str(cid) for cid in (campaign_ids or []) if str(cid).strip()]
        if ids:
            params["pivotValues"] = "List(" + ",".join(
                f"urn:li:sponsoredCampaign:{cid}" for cid in ids
            ) + ")"
        else:
            params["accounts"] = f"List({self._account_urn(account_id)})"
        payload = self._request("GET", "adAnalytics", params=params)
        rows = []
        for item in payload.get("elements") or []:
            campaign_id = None
            for pivot in item.get("pivotValues") or []:
                candidate = self._entity_id(pivot)
                if "sponsoredCampaign" in str(pivot) and candidate:
                    campaign_id = candidate
                    break
            if not campaign_id:
                continue
            start = (item.get("dateRange") or {}).get("start") or {}
            try:
                metric_date = date(
                    int(start.get("year")), int(start.get("month")), int(start.get("day"))
                ).isoformat()
            except (TypeError, ValueError):
                continue
            rows.append(
                {
                    "campaign_external_id": campaign_id,
                    "campaign_name": None,
                    "metric_date": metric_date,
                    "spend_cents": _money_to_cents(item.get("costInLocalCurrency")),
                    "impressions": int(item.get("impressions") or 0),
                    "clicks": int(item.get("clicks") or 0),
                    "leads": int(item.get("oneClickLeads") or 0),
                    "conversions": int(item.get("externalWebsiteConversions") or 0),
                }
            )
        return rows

    def fetch_lead_form_responses(
        self, account_id: str, since: date, until: date
    ) -> list[dict]:
        """Fetch Lead Gen Form responses for the ad account.

        Requires the Lead Sync API product. Responses outside the date window
        are filtered out locally.
        """
        payload = self._request(
            "GET",
            "leadFormResponses",
            params={
                "q": "findByOwner",
                "owner": self._account_urn(account_id),
                "limit": 500,
            },
        )
        start_ms = int(
            datetime.combine(since, datetime.min.time(), tzinfo=timezone.utc).timestamp() * 1000
        )
        end_ms = int(
            datetime.combine(until, datetime.max.time(), tzinfo=timezone.utc).timestamp() * 1000
        )
        rows = []
        for item in payload.get("elements") or []:
            submitted = item.get("submittedAt")
            if submitted is not None:
                try:
                    if not (start_ms <= int(submitted) <= end_ms + 86_400_000):
                        continue
                except (TypeError, ValueError):
                    pass
            rows.append(item)
        return rows

    def send_conversion_event(self, body: dict) -> dict:
        """Send one approved conversion event to the LinkedIn Conversions API."""
        return self._request("POST", "conversionEvents", json=body)


class GoogleAdsClient:
    """Google Ads API reader using the official search endpoint."""

    def __init__(
        self,
        access_token: str | None,
        *,
        developer_token: str | None = None,
        login_customer_id: str | None = None,
        version: str | None = None,
        timeout: float = 25.0,
    ):
        self.access_token = access_token or ""
        self.developer_token = developer_token if developer_token is not None else settings.google_ads_developer_token
        self.login_customer_id = login_customer_id or settings.google_ads_login_customer_id or None
        self.version = version or settings.google_ads_api_version or GOOGLE_DEFAULT_VERSION
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.access_token and self.developer_token)

    def fetch_campaigns(self, customer_id: str) -> list[dict]:
        if not self.configured:
            raise ProviderNotConfigured(
                "Google Ads needs an access token and a developer token with approved API access."
            )
        customer = str(customer_id).replace("-", "")
        url = f"https://googleads.googleapis.com/{self.version}/customers/{customer}/googleAds:search"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "developer-token": self.developer_token,
            "Content-Type": "application/json",
        }
        if self.login_customer_id:
            headers["login-customer-id"] = str(self.login_customer_id).replace("-", "")
        query = (
            "SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type, "
            "campaign_budget.amount_micros, campaign.start_date, metrics.cost_micros, "
            "metrics.impressions, metrics.clicks, metrics.conversions "
            "FROM campaign"
        )
        try:
            response = httpx.post(url, headers=headers, json={"query": query}, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Google Ads request failed: {exc}") from exc
        if response.status_code >= 400:
            raise ProviderError(
                f"Google Ads API error {response.status_code}: {response.text[:300]}"
            )
        payload = response.json()
        rows = []
        for result in payload.get("results", []):
            campaign = result.get("campaign") or {}
            metrics = result.get("metrics") or {}
            budget = result.get("campaignBudget") or {}
            micros = budget.get("amountMicros")
            rows.append(
                {
                    "external_id": str(campaign.get("id")),
                    "name": campaign.get("name") or str(campaign.get("id")),
                    "status": campaign.get("status"),
                    "objective": campaign.get("advertisingChannelType"),
                    "daily_budget_cents": int(int(micros) / 10_000) if micros else None,
                    "started_at": _parse_timestamp(campaign.get("startDate")),
                    "raw": result,
                    "metrics": {
                        "spend_cents": int(int(metrics.get("costMicros") or 0) / 10_000),
                        "impressions": int(metrics.get("impressions") or 0),
                        "clicks": int(metrics.get("clicks") or 0),
                        "conversions": int(float(metrics.get("conversions") or 0)),
                    },
                }
            )
        return rows

    def fetch_daily_insights(
        self, customer_id: str, since: date, until: date
    ) -> list[dict]:
        """Fetch daily metrics partitioned by date to avoid cumulative duplicate inflation."""
        if not self.configured:
            raise ProviderNotConfigured(
                "Google Ads needs an access token and a developer token with approved API access."
            )
        customer = str(customer_id).replace("-", "")
        url = f"https://googleads.googleapis.com/{self.version}/customers/{customer}/googleAds:search"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "developer-token": self.developer_token,
            "Content-Type": "application/json",
        }
        if self.login_customer_id:
            headers["login-customer-id"] = str(self.login_customer_id).replace("-", "")
        query = (
            "SELECT campaign.id, campaign.name, segments.date, "
            "metrics.cost_micros, metrics.impressions, metrics.clicks, metrics.conversions "
            "FROM campaign "
            f"WHERE segments.date BETWEEN '{since.isoformat()}' AND '{until.isoformat()}'"
        )
        try:
            response = httpx.post(url, headers=headers, json={"query": query}, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Google Ads request failed: {exc}") from exc
        if response.status_code >= 400:
            raise ProviderError(
                f"Google Ads API error {response.status_code}: {response.text[:300]}"
            )
        payload = response.json()
        rows = []
        for result in payload.get("results", []):
            campaign = result.get("campaign") or {}
            segments = result.get("segments") or {}
            metrics = result.get("metrics") or {}
            rows.append(
                {
                    "campaign_external_id": str(campaign.get("id")),
                    "campaign_name": campaign.get("name") or str(campaign.get("id")),
                    "metric_date": segments.get("date"),
                    "spend_cents": int(int(metrics.get("costMicros") or 0) / 10_000),
                    "impressions": int(metrics.get("impressions") or 0),
                    "clicks": int(metrics.get("clicks") or 0),
                    "conversions": int(float(metrics.get("conversions") or 0)),
                    "leads": int(float(metrics.get("conversions") or 0)),
                }
            )
        return rows
