# GTMProspecting — End-to-End Test Execution Report

**Date:** 2026-11-25  
**Runner:** Playwright Chromium 1.50+  
**Test Spec:** `frontend/tests/intelligence.spec.ts`  
**Total Scenarios:** 6  
**Passed:** 6 (100%) | **Failed:** 0 | **Duration:** 16.1s

---

## 1. Test Suite Scenarios & Assertions

### Scenario 1: Comprehensive Company Research & Verification
- **Test:** `research uses explicit configuration and renders persisted progress, financial evidence and retry`
- **Pathways Tested:**
  - Navigates to `/intelligence`
  - Fills company name ("Synthetic Company") and official domain ("example.com")
  - Selects comprehensive depth radio
  - Verifies "Start research" is disabled until required verification confirmation is checked
  - Loads AWS inference profiles and selects approved model
  - Polls asynchronous progress bar (reaches 60% -> 100%)
  - Inspects "Verified Findings" tab -> "Financials & scope"
  - Asserts exact formatted cell values (`100 INR · million`, `FY2026`)
  - Validates source citation details link
  - Tests date filtering on news signals
  - Executes failed task retry and verifies report version increments to 2
  - Cancels active research job and asserts "Cancelled" status pill
- **Result:** **PASS (10.4s)**

### Scenario 2: Lead 360 AI Grounding & Selective Fact Injection
- **Test:** `Lead 360 passes only selected research IDs to draft generation without approving mail`
- **Pathways Tested:**
  - Navigates to `/followups`
  - Selects campaign "Synthetic outreach"
  - Expands research intelligence picker (`.outreach-research-picker > summary`)
  - Selects verified finding checkbox (`Business model: Synthetic Company manufactures...`)
  - Clicks "Regenerate with AI"
  - Asserts backend generation payload received exact `research_fact_ids: ["fact-company"]`
  - Verifies generated message status remains safely in `draft` without accidental sending
- **Result:** **PASS (610ms)**

### Scenario 3: Responsive Mobile Navigation & Viewport Containment
- **Test:** `mobile navigation, company search and the Apollo review deep link preserve the existing flow`
- **Pathways Tested:**
  - Viewport set to mobile dimension (390px x 844px)
  - Navigates to `/dashboard`
  - Opens hamburger drawer menu
  - Clicks "Prospecting" navigation link
  - Asserts drawer closes automatically (`aria-expanded="false"`)
  - Fills company searchbox
  - Asserts `document.body.scrollWidth <= window.innerWidth` (no horizontal overflow)
- **Result:** **PASS (736ms)**

### Scenario 4: Contact Enrichment & Non-Blocking Confirmation
- **Test:** `enrichment keeps explicit employer confirmation without a blocking browser popup`
- **Pathways Tested:**
  - Navigates to `/dashboard`
  - Saves enriched contact
  - Asserts notification banner appears without blocking `window.alert` or `window.confirm` modal popups
  - Asserts message text: `"Contact saved. You can now view and edit contacts below."`
- **Result:** **PASS (528ms)**

### Scenario 5: Domain Discovery & Local Pilot Search
- **Test:** `dashboard searches imported domains and saves a domain without calling Apollo`
- **Pathways Tested:**
  - Searches imported company domain registry
  - Edits and saves confirmed official domain
  - Verifies domain persists in local state without unnecessary third-party API consumption
- **Result:** **PASS (1.8s)**

### Scenario 6: Multi-Sheet Spreadsheet Ingestion Flow
- **Test:** `excel upload and mapping continue into domain search in the same dashboard`
- **Pathways Tested:**
  - Simulates multi-sheet Excel file upload
  - Configures column mapping dropdowns
  - Advances to background ingestion queue
  - Seamlessly returns to search and review companies in the same dashboard
- **Result:** **PASS (942ms)**

---

*Verified by SDET & Frontend Testing Lead.*
