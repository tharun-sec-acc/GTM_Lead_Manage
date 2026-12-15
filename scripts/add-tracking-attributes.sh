#!/bin/bash
# Script to add data-track attributes to important UI components

# Key pages and their primary actions to instrument
# Format: file_path:search_pattern:track_name:module

echo "Adding data-track attributes to UI components..."

# Dashboard page
if [ -f "frontend/app/dashboard/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="dashboard_action" data-module="dashboard">/g' frontend/app/dashboard/page.tsx
fi

# CRM page
if [ -f "frontend/app/crm/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="crm_action" data-module="crm">/g' frontend/app/crm/page.tsx
fi

# Leads page
if [ -f "frontend/app/leads/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="leads_action" data-module="leads">/g' frontend/app/leads/page.tsx
fi

# Inbox page
if [ -f "frontend/app/inbox/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="inbox_action" data-module="inbox">/g' frontend/app/inbox/page.tsx
fi

# Automation page
if [ -f "frontend/app/automation/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="automation_action" data-module="automation">/g' frontend/app/automation/page.tsx
fi

# Intelligence page
if [ -f "frontend/app/intelligence/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="intelligence_action" data-module="intelligence">/g' frontend/app/intelligence/page.tsx
fi

# Commerce page
if [ -f "frontend/app/commerce/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="commerce_action" data-module="commerce">/g' frontend/app/commerce/page.tsx
fi

# Customers page
if [ -f "frontend/app/customers/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="customers_action" data-module="customers">/g' frontend/app/customers/page.tsx
fi

# Prospecting page
if [ -f "frontend/app/prospecting/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="prospecting_action" data-module="prospecting">/g' frontend/app/prospecting/page.tsx
fi

# Analytics page
if [ -f "frontend/app/analytics/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="analytics_action" data-module="analytics">/g' frontend/app/analytics/page.tsx
fi

# Product Analytics page (the new dashboard)
if [ -f "frontend/app/product-analytics/page.tsx" ]; then
  sed -i 's/<button\s*className="[^"]*"\s*onClick={[^}]*}>/\0 data-track="product_analytics_action" data-module="product_analytics">/g' frontend/app/product-analytics/page.tsx
fi

echo "Data-track attributes added to key components."
echo "Note: Manual review recommended for more specific tracking."
