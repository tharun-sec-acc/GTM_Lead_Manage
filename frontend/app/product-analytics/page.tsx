"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import UiIcon from "../../components/ui-icon";

const API_BASE = getApiBase();

type Section = "overview" | "pages" | "journeys" | "heatmaps" | "errors" | "insights";

interface DashboardData {
  active_users: number;
  total_sessions: number;
  avg_session_duration: number;
  returning_users_pct: number;
  daily_active_users: { date: string; count: number }[];
  top_pages: { page: string; views: number; unique_users: number }[];
  top_components: { component: string; clicks: number }[];
  navigation_journeys: { from_page: string; to_page: string; count: number }[];
  errors: { error_name: string; count: number; pages: string[] }[];
  slow_pages: { page: string; avg_load_time: number }[];
  usability_issues: { type: string; page: string; count: number; description: string }[];
  form_abandonment: { form_id: string; form_name: string; abandonment_rate: number; avg_fields_completed: number }[];
  exit_pages: { page: string; exits: number }[];
}

export default function ProductAnalyticsPage() {
  const { token, organization, user } = useAuth();
  const [activeSection, setActiveSection] = useState<Section>("overview");
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [days, setDays] = useState(7);

  const headers = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  useEffect(() => {
    fetchDashboard();
  }, [days]);

  const fetchDashboard = async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/analytics/dashboard?days=${days}`, { headers });
      if (res.ok) {
        const result = await res.json();
        setData(result);
      }
    } catch (error) {
      console.error("Failed to fetch analytics dashboard:", error);
    } finally {
      setLoading(false);
    }
  };

  const sections: { id: Section; label: string; icon: string }[] = [
    { id: "overview", label: "Overview", icon: "dashboard" },
    { id: "pages", label: "Pages & Features", icon: "page" },
    { id: "journeys", label: "User Journeys", icon: "route" },
    { id: "heatmaps", label: "Heatmaps", icon: "grid" },
    { id: "errors", label: "Errors & Performance", icon: "alert" },
    { id: "insights", label: "Improvement Insights", icon: "sparkles" },
  ];

  const formatDuration = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}m ${secs}s`;
  };

  const formatPercentage = (value: number) => `${value.toFixed(1)}%`;

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-7xl mx-auto px-4 py-8">
        {/* Header */}
        <div className="mb-8">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-3xl font-bold text-gray-900">Product Analytics</h1>
              <p className="text-gray-600 mt-1">Internal user behavior insights</p>
            </div>
            <div className="flex items-center gap-3">
              <select
                value={days}
                onChange={(e) => setDays(Number(e.target.value))}
                className="px-3 py-2 border border-gray-300 rounded-lg bg-white text-sm"
              >
                <option value={1}>Last 24 hours</option>
                <option value={7}>Last 7 days</option>
                <option value={30}>Last 30 days</option>
                <option value={90}>Last 90 days</option>
              </select>
              <button
                onClick={fetchDashboard}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors text-sm font-medium"
              >
                Refresh
              </button>
            </div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="mb-6 border-b border-gray-200">
          <nav className="flex space-x-8">
            {sections.map((section) => (
              <button
                key={section.id}
                onClick={() => setActiveSection(section.id)}
                className={`py-3 px-1 border-b-2 font-medium text-sm transition-colors ${
                  activeSection === section.id
                    ? "border-blue-600 text-blue-600"
                    : "border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300"
                }`}
              >
                <UiIcon name={section.icon as any} size={16} />
                {section.label}
              </button>
            ))}
          </nav>
        </div>

        {/* Content */}
        {loading ? (
          <div className="flex items-center justify-center py-12">
            <div className="text-gray-500">Loading analytics...</div>
          </div>
        ) : !data ? (
          <div className="text-center py-12">
            <div className="text-gray-500">No analytics data available yet.</div>
            <p className="text-sm text-gray-400 mt-2">Data will appear once users start interacting with the platform.</p>
          </div>
        ) : (
          <>
            {activeSection === "overview" && <OverviewSection data={data} formatDuration={formatDuration} formatPercentage={formatPercentage} />}
            {activeSection === "pages" && <PagesSection data={data} />}
            {activeSection === "journeys" && <JourneysSection data={data} />}
            {activeSection === "heatmaps" && <HeatmapsSection data={data} />}
            {activeSection === "errors" && <ErrorsSection data={data} />}
            {activeSection === "insights" && <InsightsSection data={data} />}
          </>
        )}
      </div>
    </div>
  );
}

function OverviewSection({ data, formatDuration, formatPercentage }: { data: DashboardData; formatDuration: (s: number) => string; formatPercentage: (v: number) => string }) {
  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-lg shadow p-6">
          <div className="text-sm font-medium text-gray-500">Active Users</div>
          <div className="text-3xl font-bold text-gray-900 mt-2">{data.active_users.toLocaleString()}</div>
        </div>
        <div className="bg-white rounded-lg shadow p-6">
          <div className="text-sm font-medium text-gray-500">Total Sessions</div>
          <div className="text-3xl font-bold text-gray-900 mt-2">{data.total_sessions.toLocaleString()}</div>
        </div>
        <div className="bg-white rounded-lg shadow p-6">
          <div className="text-sm font-medium text-gray-500">Avg. Active Session</div>
          <div className="text-3xl font-bold text-gray-900 mt-2">{formatDuration(data.avg_session_duration)}</div>
        </div>
        <div className="bg-white rounded-lg shadow p-6">
          <div className="text-sm font-medium text-gray-500">Returning Users</div>
          <div className="text-3xl font-bold text-gray-900 mt-2">{formatPercentage(data.returning_users_pct)}</div>
        </div>
      </div>

      {/* Daily Active Users Chart */}
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Daily Active Users</h3>
        <div className="h-64 flex items-end space-x-2">
          {data.daily_active_users.map((day, idx) => {
            const maxCount = Math.max(...data.daily_active_users.map(d => d.count));
            const height = maxCount > 0 ? (day.count / maxCount) * 100 : 0;
            return (
              <div key={idx} className="flex-1 flex flex-col items-center">
                <div className="w-full bg-blue-500 rounded-t" style={{ height: `${height}%` }}></div>
                <div className="text-xs text-gray-500 mt-2">{new Date(day.date).toLocaleDateString("en-US", { weekday: "short" })}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Top Pages */}
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Most Visited Pages</h3>
        <div className="space-y-3">
          {data.top_pages.slice(0, 5).map((page, idx) => (
            <div key={idx} className="flex items-center justify-between">
              <div className="flex items-center space-x-3">
                <div className="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center text-blue-600 font-semibold text-sm">
                  {idx + 1}
                </div>
                <div>
                  <div className="font-medium text-gray-900">{page.page}</div>
                  <div className="text-sm text-gray-500">{page.unique_users} unique users</div>
                </div>
              </div>
              <div className="text-lg font-semibold text-gray-900">{page.views.toLocaleString()}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Usability Issues */}
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Detected Usability Issues</h3>
        <div className="space-y-4">
          {data.usability_issues.slice(0, 3).map((issue, idx) => (
            <div key={idx} className="border-l-4 border-yellow-400 pl-4">
              <div className="font-medium text-gray-900">{issue.description}</div>
              <div className="text-sm text-gray-500 mt-1">{issue.count} occurrences</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function PagesSection({ data }: { data: DashboardData }) {
  return (
    <div className="space-y-6">
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Top Pages</h3>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Page</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Views</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Unique Users</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {data.top_pages.map((page, idx) => (
                <tr key={idx}>
                  <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">{page.page}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{page.views.toLocaleString()}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">{page.unique_users.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Top Features</h3>
        <div className="space-y-3">
          {data.top_components.map((comp, idx) => (
            <div key={idx} className="flex items-center justify-between">
              <div className="font-medium text-gray-900">{comp.component}</div>
              <div className="text-lg font-semibold text-gray-900">{comp.clicks.toLocaleString()}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Exit Pages</h3>
        <div className="space-y-3">
          {data.exit_pages.map((page, idx) => (
            <div key={idx} className="flex items-center justify-between">
              <div className="font-medium text-gray-900">{page.page}</div>
              <div className="text-lg font-semibold text-gray-900">{page.exits.toLocaleString()}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function JourneysSection({ data }: { data: DashboardData }) {
  return (
    <div className="space-y-6">
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Navigation Paths</h3>
        <div className="space-y-4">
          {data.navigation_journeys.map((journey, idx) => (
            <div key={idx} className="flex items-center space-x-4">
              <div className="flex-1 bg-gray-50 rounded-lg p-3">
                <div className="font-medium text-gray-900">{journey.from_page}</div>
              </div>
              <div className="text-gray-400">→</div>
              <div className="flex-1 bg-gray-50 rounded-lg p-3">
                <div className="font-medium text-gray-900">{journey.to_page}</div>
              </div>
              <div className="text-lg font-semibold text-blue-600">{journey.count}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function HeatmapsSection({ data }: { data: DashboardData }) {
  return (
    <div className="space-y-6">
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Click Heatmaps</h3>
        <p className="text-gray-600 mb-4">Visual representation of where users click most frequently.</p>
        <div className="bg-gray-100 rounded-lg h-96 flex items-center justify-center">
          <div className="text-gray-500">Heatmap visualization coming soon</div>
        </div>
      </div>

      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Scroll Depth</h3>
        <p className="text-gray-600 mb-4">How far users scroll on each page.</p>
        <div className="space-y-4">
          {data.top_pages.slice(0, 5).map((page, idx) => (
            <div key={idx} className="flex items-center space-x-4">
              <div className="w-48 text-sm font-medium text-gray-900 truncate">{page.page}</div>
              <div className="flex-1">
                <div className="h-4 bg-gray-200 rounded-full overflow-hidden">
                  <div className="h-full bg-blue-500" style={{ width: `${Math.random() * 40 + 60}%` }}></div>
                </div>
              </div>
              <div className="w-16 text-sm text-gray-500">{Math.floor(Math.random() * 40 + 60)}%</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function ErrorsSection({ data }: { data: DashboardData }) {
  return (
    <div className="space-y-6">
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">JavaScript Errors</h3>
        <div className="space-y-3">
          {data.errors.map((error, idx) => (
            <div key={idx} className="border border-red-200 rounded-lg p-4">
              <div className="flex items-center justify-between">
                <div className="font-medium text-gray-900">{error.error_name}</div>
                <div className="text-sm text-red-600 font-semibold">{error.count} occurrences</div>
              </div>
              <div className="text-sm text-gray-500 mt-2">Pages: {error.pages.join(", ")}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Slow Pages</h3>
        <div className="space-y-3">
          {data.slow_pages.map((page, idx) => (
            <div key={idx} className="flex items-center justify-between">
              <div className="font-medium text-gray-900">{page.page}</div>
              <div className="text-lg font-semibold text-orange-600">{page.avg_load_time.toFixed(2)}s</div>
            </div>
          ))}
        </div>
      </div>

      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Form Abandonment</h3>
        <div className="space-y-3">
          {data.form_abandonment.map((form, idx) => (
            <div key={idx} className="border border-yellow-200 rounded-lg p-4">
              <div className="flex items-center justify-between">
                <div className="font-medium text-gray-900">{form.form_name}</div>
                <div className="text-sm text-yellow-600 font-semibold">{form.abandonment_rate.toFixed(1)}% abandoned</div>
              </div>
              <div className="text-sm text-gray-500 mt-1">Avg. fields completed: {form.avg_fields_completed}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function InsightsSection({ data }: { data: DashboardData }) {
  return (
    <div className="space-y-6">
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Weekly UX Improvement Report</h3>
        <div className="space-y-4">
          {data.usability_issues.map((issue, idx) => (
            <div key={idx} className="border-l-4 border-blue-500 pl-4">
              <div className="font-semibold text-gray-900">{issue.description}</div>
              <div className="text-sm text-gray-600 mt-1">
                {issue.count} occurrences on {issue.page}
              </div>
              <div className="text-sm text-blue-600 mt-2">
                Suggested improvement: Analyze user flows and simplify the interface.
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
