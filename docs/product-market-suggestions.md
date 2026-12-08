# Product market suggestions

Open a product’s **Research** page and select **Find market suggestions**. The run starts from that product’s description, value proposition, context, target industries, and attached document text. You can add a public product website and choose a city, region, or country, or leave the geography open for exploration.

The first output is a set of market hypotheses. Each segment explains a use case, markets to explore, buyer roles, events to watch, and questions to validate. Background research then looks for public observations. Review cited companies, locations, professional roles, competitors, relationships, and signals before deciding which companies to add to the product. The list is alphabetical within each segment. The seller decides which companies to pursue.

Selecting **Add company to this product** associates an existing workspace company when its identity matches, or creates a new lead with the available sourced details. The product-specific explanation, buyer roles, and evidence appear in Lead 360. A saved suggestion never enrolls the company in a campaign.

## Set up local inference and public research

1. Install and start Ollama on a trusted private host. Pull the configured model, for example `ollama pull qwen2.5:3b-instruct`.
2. Set `MARKET_SUGGESTIONS_OLLAMA_URL` and `MARKET_SUGGESTIONS_MODEL` in the worker environment. Use the loopback endpoint when the worker and Ollama run directly on the same host. The Compose worker also has a `host.docker.internal` mapping. For that mapping, bind Ollama to an address reachable from the Docker network and keep the endpoint private.
3. For the default Wikimedia search source, set `MARKET_SUGGESTIONS_USER_AGENT` to a deployment-specific identifier with a monitored contact address or URL. To use a self-hosted search index instead, set `MARKET_SUGGESTIONS_SEARXNG_URL` and enable JSON in that instance.
4. Apply `alembic upgrade head` to the application database and run the API, worker, and scheduler. Celery Beat dispatches queued runs. Open the Research page to follow progress, cancel a run, resume from its last completed segment, or export evidence.

The Ollama request uses a JSON schema, and the response is validated before use. Search uses generic buyer-industry terms and geography. Product descriptions and attachments go to the configured local model. Webpage retrieval uses the existing public-network and robots checks. Wikimedia is the default index, and a self-hosted SearXNG instance can search other configured sources. GLEIF adds a separate registry citation when one exact legal-name match is found. Set `MARKET_SUGGESTIONS_VERIFY_REGISTRY=false` to skip registry lookups. [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Wikidata data access and usage guidance](https://www.wikidata.org/wiki/Wikidata:Data_access) · [SearXNG search API](https://docs.searxng.org/dev/search_api.html)

## Coverage of the implementation directive

| Outcome | Implemented behavior | Coverage boundary |
| --- | --- | --- |
| Product understanding and market ideas | Product material drives suggested segments, use cases, places, buyer roles, triggers, and discovery questions. | Suggestions are hypotheses for the seller to validate. |
| Open discovery and provenance | Bounded initial searches, public page retrieval, source URLs, retrieval times, content hashes, and checked verbatim excerpts. | Coverage depends on what the configured index returns. Dedicated local OSM, Overture, Common Crawl, procurement, and bulk registry ingestion pipelines are outside this implementation. |
| Buyer, location, competitor, contact, relationship, and event discovery | A supported observation must name the subject in its source excerpt. A published professional contact requires both name and role in the same excerpt. | A quote verifies the cited observation. Product relevance and sales timing are seller judgments. Estimates of buying intent and inferred contact addresses are excluded. |
| Market sizing and coverage | Shows observed company counts, the unit proposed for sizing, source coverage per segment, and exact published counts when a source states the unit, geography, and period. | Observed counts are lower bounds from the checked sources. Full TAM, SAM, and SOM estimation needs representative datasets and assumptions beyond these sources. |
| Progress and resuming | Results checkpoint after each segment. Cancelled or interrupted work can resume with completed segment results preserved. | Cancellation takes effect at the next checkpoint. Review can continue after the run completes. The current planner uses a bounded set of initial segments rather than recursive source expansion. |
| Existing CRM and product integration | Reuses products, documents, company and lead records, product associations, Lead 360, PostgreSQL, Redis, and Celery. Saving requires user action. | Company matching uses normalized names within the organization. Canonical branch and cross-registry entity resolution are outside this implementation. |
| Ongoing intelligence | Users can revisit and rerun earlier research. The repository’s existing Market Intelligence and Signals modules continue to handle their own monitoring. | This product workflow runs on request and does not subscribe discovered companies to continuous monitoring automatically. |
