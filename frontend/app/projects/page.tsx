"use client";

import React, { useEffect, useState } from "react";
import { useAuth } from "../../lib/auth-context";
import { getApiBase } from "../../lib/api-config";
import AICoBuilderModal from "../../components/ai-co-builder";
import UiIcon from "../../components/ui-icon";

const API_BASE = getApiBase();

interface TaskComment {
 id: string;
 task_id: string;
 author_id?: string;
 author_name: string;
 content: string;
 attachments?: any[];
 created_at: string;
}

interface Task {
 id: string;
 title: string;
 description?: string | null;
 status: string; // "todo" | "in_progress" | "review" | "done"
 priority: string; // "low" | "medium" | "high" | "urgent"
 assigned_to_id?: string | null;
 assigned_to_name?: string | null;
 due_date?: string | null;
 milestone_id?: string | null;
}

interface Milestone {
 id: string;
 title: string;
 description?: string | null;
 status: string; // "pending" | "in_progress" | "achieved"
 due_date?: string | null;
 sequence_order?: number;
}

interface Project {
 id: string;
 name: string;
 description?: string | null;
 client_name: string;
 client_email: string | null;
 status: string;
 budget: number;
 currency: string;
 start_date?: string | null;
 target_end_date?: string | null;
 milestones: Milestone[];
 tasks: Task[];
}

export default function ProjectsPage() {
 const { token, organization, user } = useAuth();
 const [projects, setProjects] = useState<Project[]>([]);
 const [loading, setLoading] = useState<boolean>(true);
 const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);

  // View state: ClickUp-style views
 const [viewMode, setViewMode] = useState<"board" | "list" | "waterfall">("board");

  // Modals state
 const [newProjectModal, setNewProjectModal] = useState(false);
 const [newMilestoneModal, setNewMilestoneModal] = useState(false);
 const [newTaskModal, setNewTaskModal] = useState(false);
 const [showAiModal, setShowAiModal] = useState(false);

 const handleApplyAiProject = async (res: any) => {
 try {
 const payload = {
 name: res.generated_content?.name || res.name,
 description: res.generated_content?.description || res.explanation,
 client_name: res.generated_content?.client_name || "Enterprise Strategic Client",
 budget: res.generated_content?.budget || 50000,
 currency: res.generated_content?.currency || "USD",
 initial_milestones: res.generated_content?.initial_milestones || [],
 initial_tasks: res.generated_content?.initial_tasks || [],
 };
 const response = await fetch(`${API_BASE}/projects`, {
 method: "POST",
 headers,
 body: JSON.stringify(payload),
 });
 if (!response.ok) {
 const err = await response.json().catch(() => ({}));
 throw new Error(err.detail || "Failed to create project plan.");
 }
 const newProj = await response.json();
 setSelectedProjectId(newProj.id);
 await loadProjects();
 } catch (err: any) {
 alert(err.message || "Failed to apply AI project.");
 }
 };

  // Task Drawer & Chat state
 const [selectedTask, setSelectedTask] = useState<Task | null>(null);
 const [taskComments, setTaskComments] = useState<TaskComment[]>([]);
 const [loadingComments, setLoadingComments] = useState(false);
 const [commentInput, setCommentInput] = useState("");
 const [sendingComment, setSendingComment] = useState(false);

  // New Project Form
 const [projectName, setProjectName] = useState("");
 const [clientName, setClientName] = useState("");
 const [clientEmail, setClientEmail] = useState("");
 const [budget, setBudget] = useState(25000);
 const [currency, setCurrency] = useState("USD");

  // New Task Form
 const [taskTitle, setTaskTitle] = useState("");
 const [taskPriority, setTaskPriority] = useState("medium");
 const [taskMilestoneId, setTaskMilestoneId] = useState("");
 const [taskColumnStatus, setTaskColumnStatus] = useState("todo");

  // New Milestone Form
 const [milestoneTitle, setMilestoneTitle] = useState("");
 const [milestoneDueDate, setMilestoneDueDate] = useState("");

 const headers = {
    "Content-Type": "application/json",
 ...(token ? { Authorization: `Bearer ${token}` } : {}),
 };

 const loadProjects = async () => {
 setLoading(true);
 try {
 const res = await fetch(`${API_BASE}/projects`, { headers, credentials: "include" });
 if (res.ok) {
 const data: Project[] = await res.json();
 setProjects(data);
 if (data.length > 0) {
 if (!selectedProjectId || !data.some((p) => p.id === selectedProjectId)) {
 setSelectedProjectId(data[0].id);
 }
 }
 }
 } catch {
      // quiet fallback
 } finally {
 setLoading(false);
 }
 };

 useEffect(() => {
 loadProjects();
 }, [organization?.id, token]);

 const activeProject = projects.find((p) => p.id === selectedProjectId);

  // Load comments whenever a task is selected in drawer
 useEffect(() => {
 if (!selectedTask) return;
 loadTaskComments(selectedTask.id);
 }, [selectedTask?.id]);

 const loadTaskComments = async (taskId: string) => {
 setLoadingComments(true);
 try {
 const res = await fetch(`${API_BASE}/projects/tasks/${taskId}/comments`, { headers, credentials: "include" });
 if (res.ok) {
 const data = await res.json();
 setTaskComments(data);
 }
 } catch {
      // quiet fallback
 } finally {
 setLoadingComments(false);
 }
 };

 const handlePostComment = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!selectedTask || !commentInput.trim()) return;
 setSendingComment(true);
 try {
 const res = await fetch(`${API_BASE}/projects/tasks/${selectedTask.id}/comments`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({ content: commentInput.trim(), attachments: [] }),
 });
 if (res.ok) {
 setCommentInput("");
 await loadTaskComments(selectedTask.id);
 }
 } catch {
 alert("Failed to post comment.");
 } finally {
 setSendingComment(false);
 }
 };

 const handleUpdateTaskStatus = async (taskId: string, newStatus: string) => {
 try {
 const res = await fetch(`${API_BASE}/projects/tasks/${taskId}/status`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({ status: newStatus }),
 });
 if (res.ok) {
 if (selectedTask && selectedTask.id === taskId) {
 setSelectedTask({ ...selectedTask, status: newStatus });
 }
 await loadProjects();
 }
 } catch {
 alert("Failed to update task status.");
 }
 };

 const handleUpdateTaskPriority = async (taskId: string, newPriority: string) => {
 try {
 const res = await fetch(`${API_BASE}/projects/tasks/${taskId}/status`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({ priority: newPriority }),
 });
 if (res.ok) {
 if (selectedTask && selectedTask.id === taskId) {
 setSelectedTask({ ...selectedTask, priority: newPriority });
 }
 await loadProjects();
 }
 } catch {
 alert("Failed to update task priority.");
 }
 };

 const handleCreateProject = async (e: React.FormEvent) => {
 e.preventDefault();
 try {
 const res = await fetch(`${API_BASE}/projects`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 name: projectName,
 client_name: clientName,
 client_email: clientEmail || undefined,
 budget: Number(budget),
 currency,
 }),
 });
 if (res.ok) {
 const created = await res.json();
 setNewProjectModal(false);
 setProjectName("");
 setClientName("");
 setClientEmail("");
 await loadProjects();
 setSelectedProjectId(created.id);
 }
 } catch {
 alert("Failed to create project");
 }
 };

 const handleCreateTask = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!selectedProjectId || !taskTitle.trim()) return;
 try {
 const res = await fetch(`${API_BASE}/projects/${selectedProjectId}/tasks`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 title: taskTitle.trim(),
 priority: taskPriority,
 milestone_id: taskMilestoneId || undefined,
 }),
 });
 if (res.ok) {
 const createdTask = await res.json();
 if (taskColumnStatus !== "todo") {
 await handleUpdateTaskStatus(createdTask.id, taskColumnStatus);
 }
 setNewTaskModal(false);
 setTaskTitle("");
 setTaskPriority("medium");
 await loadProjects();
 }
 } catch {
 alert("Failed to add task");
 }
 };

 const handleCreateMilestone = async (e: React.FormEvent) => {
 e.preventDefault();
 if (!selectedProjectId || !milestoneTitle.trim()) return;
 try {
 const seq = (activeProject?.milestones.length || 0) + 1;
 const res = await fetch(`${API_BASE}/projects/${selectedProjectId}/milestones`, {
 method: "POST",
 headers,
 credentials: "include",
 body: JSON.stringify({
 title: milestoneTitle.trim(),
 sequence_order: seq,
 due_date: milestoneDueDate || undefined,
 }),
 });
 if (res.ok) {
 setNewMilestoneModal(false);
 setMilestoneTitle("");
 setMilestoneDueDate("");
 await loadProjects();
 }
 } catch {
 alert("Failed to add milestone");
 }
 };

 const getPriorityBadge = (priority: string) => {
 switch (priority?.toLowerCase()) {
 case "urgent":
 return { label: "URGENT", bg: "#fef2f2", color: "var(--ip-error)", border: "var(--ip-error-soft)" };
 case "high":
 return { label: "HIGH", bg: "#fff7ed", color: "#c2410c", border: "#fed7aa" };
 case "medium":
 return { label: "MEDIUM", bg: "#f0fdf4", color: "var(--ip-success)", border: "var(--ip-success-soft)" };
 case "low":
 default:
 return { label: "LOW", bg: "#f8fafc", color: "var(--ip-muted)", border: "var(--ip-line)" };
 }
 };

 const kanbanColumns = [
 { key: "todo", title: "To Do", bg: "#f8fafc", border: "var(--ip-line)", dot: "#94a3b8" },
 { key: "in_progress", title: "In Progress", bg: "#eff6ff", border: "#bfdbfe", dot: "#3b82f6" },
 { key: "review", title: "Review & QA", bg: "#fefce8", border: "#fef08a", dot: "#eab308" },
 { key: "done", title: "Completed", bg: "#f0fdf4", border: "var(--ip-success-soft)", dot: "#22c55e" },
 ];

 return (
    <div style={{ padding: "24px 32px", maxWidth: 1440, margin: "0 auto" }}>
 {/* Top Banner & Project Selector */}
      <div style={{
 background: "#183C49",
 borderRadius: 16,
 padding: "24px 28px",
 color: "#ffffff",
 marginBottom: 24,
 boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.2)",
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 20,
 }}>
        <div>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 6, background: "rgba(99, 102, 241, 0.25)", padding: "3px 10px", borderRadius: 20, fontSize: 11, fontWeight: 700, color: "#c7d2fe", marginBottom: 6, border: "1px solid rgba(165, 180, 252, 0.3)" }}>
            <span><UiIcon name="bolt" size={16} /></span> ClickUp-Grade Delivery Management
          </div>
          <h1 style={{ fontSize: 24, fontWeight: 800, margin: "0 0 6px 0", color: "#ffffff" }}>
 Agile Sprints, Waterfall Milestones &amp; Team Chat
          </h1>
          <p style={{ margin: 0, fontSize: 13, color: "#cbd5e1" }}>
 Won deal execution, delivery task collaboration, real-time comment threads, and client milestones.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
 {/* Project Dropdown Selector */}
          <select
 value={selectedProjectId || ""}
 onChange={(e) => setSelectedProjectId(e.target.value)}
 style={{
 padding: "10px 14px",
 borderRadius: 8,
 border: "1px solid rgba(255,255,255,0.2)",
 background: "rgba(255,255,255,0.1)",
 color: "#ffffff",
 fontSize: 13,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 {projects.map((p) => (
              <option key={p.id} value={p.id} style={{ color: "var(--ip-ink)" }}>
 {p.name} ({p.client_name})
              </option>
 ))}
          </select>

          <button
 type="button"
 onClick={() => setNewProjectModal(true)}
 style={{
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 padding: "10px 18px",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 boxShadow: "0 4px 12px rgba(79, 70, 229, 0.3)",
 }}
 >
 + New Project
          </button>
          <button
 type="button"
 onClick={() => setShowAiModal(true)}
 style={{
 background: "linear-gradient(135deg, #059669 0%, #0d9488 100%)",
 color: "#ffffff",
 border: "none",
 padding: "10px 18px",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 boxShadow: "0 4px 12px rgba(5, 150, 105, 0.3)",
 display: "inline-flex",
 alignItems: "center",
 gap: 6,
 }}
 >
            <span><UiIcon name="spark" size={16} /></span>
            <span>Ask AI to Plan Project</span>
          </button>
        </div>
      </div>

 {activeProject ? (
        <div>
 {/* Project Details Ribbon */}
          <div style={{
 background: "var(--ip-surface)",
 border: "1px solid var(--ip-line)",
 borderRadius: 14,
 padding: "18px 24px",
 marginBottom: 20,
 display: "flex",
 justifyContent: "space-between",
 alignItems: "center",
 flexWrap: "wrap",
 gap: 16,
 }}>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
                <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>
 {activeProject.name}
                </h2>
                <span style={{
 padding: "3px 9px",
 borderRadius: 12,
 fontSize: 11,
 fontWeight: 800,
 background: activeProject.status === "completed" ? "#dcfce7" : "#e0e7ff",
 color: activeProject.status === "completed" ? "#166534" : "#4338ca",
 }}>
 {activeProject.status.toUpperCase()}
                </span>
              </div>
              <div style={{ fontSize: 13, color: "var(--ip-muted)" }}>
 Client: <strong style={{ color: "var(--ip-ink)" }}>{activeProject.client_name}</strong>
 {activeProject.client_email && ` • ${activeProject.client_email}`}
 {" • "}Budget: <strong style={{ color: "var(--ip-success)" }}>${activeProject.budget.toLocaleString("en-US")} {activeProject.currency}</strong>
              </div>
            </div>

 {/* View Mode Switcher */}
            <div style={{ display: "flex", alignItems: "center", gap: 8, background: "var(--ip-surface-2)", padding: "4px 6px", borderRadius: 10 }}>
              <button
 type="button"
 onClick={() => setViewMode("board")}
 style={{
 padding: "7px 14px",
 borderRadius: 7,
 border: "none",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 background: viewMode === "board" ? "#ffffff" : "transparent",
 color: viewMode === "board" ? "#0f172a" : "#64748b",
 boxShadow: viewMode === "board" ? "0 1px 3px rgba(0,0,0,0.1)" : "none",
 }}
 >
 Kanban Board
              </button>
              <button
 type="button"
 onClick={() => setViewMode("list")}
 style={{
 padding: "7px 14px",
 borderRadius: 7,
 border: "none",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 background: viewMode === "list" ? "#ffffff" : "transparent",
 color: viewMode === "list" ? "#0f172a" : "#64748b",
 boxShadow: viewMode === "list" ? "0 1px 3px rgba(0,0,0,0.1)" : "none",
 }}
 >
 List View
              </button>
              <button
 type="button"
 onClick={() => setViewMode("waterfall")}
 style={{
 padding: "7px 14px",
 borderRadius: 7,
 border: "none",
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 background: viewMode === "waterfall" ? "#ffffff" : "transparent",
 color: viewMode === "waterfall" ? "#0f172a" : "#64748b",
 boxShadow: viewMode === "waterfall" ? "0 1px 3px rgba(0,0,0,0.1)" : "none",
 }}
 >
 <UiIcon name="timer" size={12} /> Waterfall Gantt
              </button>
            </div>

 {/* Action Buttons */}
            <div style={{ display: "flex", gap: 8 }}>
              <button
 type="button"
 onClick={() => setNewMilestoneModal(true)}
 style={{
 padding: "8px 14px",
 background: "var(--ip-surface)",
 color: "var(--ip-ink)",
 border: "1px solid var(--ip-line-strong)",
 borderRadius: 8,
 fontSize: 12.5,
 fontWeight: 600,
 cursor: "pointer",
 }}
 >
 + Milestone
              </button>
              <button
 type="button"
 onClick={() => {
 setTaskColumnStatus("todo");
 setNewTaskModal(true);
 }}
 style={{
 padding: "8px 16px",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 8,
 fontSize: 12.5,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 + Add Task
              </button>
            </div>
          </div>

 {/* =========================================================
 VIEW 1: CLICKUP-STYLE KANBAN BOARD (AGILE)
 ========================================================= */}
 {viewMode === "board" && (
            <div style={{
 display: "grid",
 gridTemplateColumns: "repeat(4, minmax(280px, 1fr))",
 gap: 16,
 alignItems: "flex-start",
 }}>
 {kanbanColumns.map((col) => {
 const colTasks = activeProject.tasks.filter((t) => {
 if (col.key === "todo") return t.status === "todo" || !t.status;
 if (col.key === "in_progress") return t.status === "in_progress";
 if (col.key === "review") return t.status === "review";
 if (col.key === "done") return t.status === "done";
 return false;
 });

 return (
                  <div
 key={col.key}
 style={{
 background: "var(--ip-paper)",
 borderRadius: 12,
 border: `1px solid ${col.border}`,
 padding: 14,
 display: "flex",
 flexDirection: "column",
 gap: 12,
 minHeight: 500,
 }}
 >
 {/* Column Header */}
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <span style={{ width: 8, height: 8, borderRadius: "50%", background: col.dot }} />
                        <span style={{ fontSize: 13, fontWeight: 800, color: "var(--ip-ink)" }}>
 {col.title}
                        </span>
                        <span style={{ fontSize: 11, fontWeight: 700, color: "var(--ip-muted)", background: "#e2e8f0", padding: "1px 6px", borderRadius: 10 }}>
 {colTasks.length}
                        </span>
                      </div>
                      <button
 type="button"
 onClick={() => {
 setTaskColumnStatus(col.key);
 setNewTaskModal(true);
 }}
 style={{ background: "transparent", border: "none", fontSize: 16, cursor: "pointer", color: "var(--ip-muted)" }}
 >
 +
                      </button>
                    </div>

 {/* Task Cards */}
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
 {colTasks.length === 0 ? (
                        <div style={{ padding: "24px 12px", textAlign: "center", color: "var(--ip-faint)", fontSize: 12, border: "1px dashed var(--ip-line-strong)", borderRadius: 8 }}>
 No tasks in {col.title}
                        </div>
 ) : (
 colTasks.map((t) => {
 const pBadge = getPriorityBadge(t.priority);
 const isSelected = selectedTask?.id === t.id;

 return (
                            <div
 key={t.id}
 onClick={() => setSelectedTask(t)}
 style={{
 background: "var(--ip-surface)",
 border: isSelected ? "2px solid #4f46e5" : "1px solid #e2e8f0",
 borderRadius: 10,
 padding: 14,
 cursor: "pointer",
 boxShadow: "0 1px 3px rgba(0,0,0,0.04)",
 transition: "all 0.15s ease",
 }}
 >
                              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 8 }}>
                                <span style={{
 fontSize: 10,
 fontWeight: 800,
 padding: "2px 6px",
 borderRadius: 4,
 background: pBadge.bg,
 color: pBadge.color,
 border: `1px solid ${pBadge.border}`,
 }}>
 {pBadge.label}
                                </span>
                                <div style={{ fontSize: 11, color: "var(--ip-faint)" }}>
 Chat
                                </div>
                              </div>

                              <div style={{ fontSize: 13.5, fontWeight: 600, color: "var(--ip-ink)", marginBottom: 10, lineHeight: 1.4 }}>
 {t.title}
                              </div>

 {/* Task Card Footer */}
                              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: 8, borderTop: "1px solid #f1f5f9" }}>
                                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                                  <div style={{ width: 22, height: 22, borderRadius: "50%", background: "var(--ip-primary-soft)", color: "var(--ip-primary)", fontSize: 10, fontWeight: 800, display: "flex", alignItems: "center", justifyContent: "center" }}>
 {user?.full_name ? user.full_name[0] : "T"}
                                  </div>
                                  <span style={{ fontSize: 11, color: "var(--ip-muted)" }}>
 {t.assigned_to_name || "Assigned"}
                                  </span>
                                </div>

 {/* Quick Move Select */}
                                <select
 value={t.status || "todo"}
 onClick={(e) => e.stopPropagation()}
 onChange={(e) => handleUpdateTaskStatus(t.id, e.target.value)}
 style={{
 fontSize: 11,
 padding: "2px 6px",
 borderRadius: 4,
 border: "1px solid var(--ip-line-strong)",
 background: "var(--ip-surface)",
 color: "var(--ip-muted)",
 cursor: "pointer",
 }}
 >
                                  <option value="todo">To Do</option>
                                  <option value="in_progress">In Progress</option>
                                  <option value="review">Review</option>
                                  <option value="done">Done</option>
                                </select>
                              </div>
                            </div>
 );
 })
 )}
                    </div>
                  </div>
 );
 })}
            </div>
 )}

 {/* =========================================================
 VIEW 2: CLICKUP-STYLE LIST VIEW
 ========================================================= */}
 {viewMode === "list" && (
            <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 12, overflow: "hidden" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr style={{ background: "var(--ip-paper)", borderBottom: "1px solid var(--ip-line)", textAlign: "left", color: "var(--ip-muted)", fontSize: 12, fontWeight: 700 }}>
                    <th style={{ padding: "12px 16px", width: 50 }}>Status</th>
                    <th style={{ padding: "12px 16px" }}>Task Title</th>
                    <th style={{ padding: "12px 16px", width: 140 }}>Priority</th>
                    <th style={{ padding: "12px 16px", width: 160 }}>Stage</th>
                    <th style={{ padding: "12px 16px", width: 160 }}>Assignee</th>
                    <th style={{ padding: "12px 16px", width: 100 }}>Chat Thread</th>
                  </tr>
                </thead>
                <tbody>
 {activeProject.tasks.map((t) => {
 const pBadge = getPriorityBadge(t.priority);
 return (
                      <tr
 key={t.id}
 onClick={() => setSelectedTask(t)}
 style={{ borderBottom: "1px solid #f1f5f9", cursor: "pointer", background: selectedTask?.id === t.id ? "#eff6ff" : "transparent" }}
 >
                        <td style={{ padding: "12px 16px" }}>
                          <input
 type="checkbox"
 checked={t.status === "done"}
 onClick={(e) => e.stopPropagation()}
 onChange={() => handleUpdateTaskStatus(t.id, t.status === "done" ? "todo" : "done")}
 style={{ cursor: "pointer", width: 16, height: 16 }}
                          />
                        </td>
                        <td style={{ padding: "12px 16px", fontWeight: 600, color: t.status === "done" ? "#94a3b8" : "#0f172a", textDecoration: t.status === "done" ? "line-through" : "none" }}>
 {t.title}
                        </td>
                        <td style={{ padding: "12px 16px" }}>
                          <span style={{ fontSize: 11, fontWeight: 800, padding: "2px 6px", borderRadius: 4, background: pBadge.bg, color: pBadge.color, border: `1px solid ${pBadge.border}` }}>
 {pBadge.label}
                          </span>
                        </td>
                        <td style={{ padding: "12px 16px" }}>
                          <select
 value={t.status || "todo"}
 onClick={(e) => e.stopPropagation()}
 onChange={(e) => handleUpdateTaskStatus(t.id, e.target.value)}
 style={{ fontSize: 12, padding: "3px 8px", borderRadius: 4, border: "1px solid var(--ip-line-strong)" }}
 >
                            <option value="todo">To Do</option>
                            <option value="in_progress">In Progress</option>
                            <option value="review">Review</option>
                            <option value="done">Done</option>
                          </select>
                        </td>
                        <td style={{ padding: "12px 16px", color: "var(--ip-muted)" }}>
 {t.assigned_to_name || "Team Member"}
                        </td>
                        <td style={{ padding: "12px 16px" }}>
                          <button
 type="button"
 onClick={(e) => {
 e.stopPropagation();
 setSelectedTask(t);
 }}
 style={{ padding: "4px 8px", background: "var(--ip-primary-soft)", color: "var(--ip-primary)", border: "none", borderRadius: 4, fontSize: 11, fontWeight: 700, cursor: "pointer" }}
 >
 Open Chat
                          </button>
                        </td>
                      </tr>
 );
 })}
                </tbody>
              </table>
            </div>
 )}

 {/* =========================================================
 VIEW 3: WATERFALL MILESTONES & GANTT STAGE-GATES
 ========================================================= */}
 {viewMode === "waterfall" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div style={{ background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 14, padding: 24 }}>
                <h3 style={{ margin: "0 0 16px 0", fontSize: 16, fontWeight: 800, color: "var(--ip-ink)" }}>
 Traditional Waterfall Delivery Sequence &amp; Phase Gates
                </h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
 {activeProject.milestones.map((m, idx) => {
 const isAchieved = m.status === "achieved";
 const isInProgress = m.status === "in_progress";
 const milestoneTasks = activeProject.tasks.filter((t) => t.milestone_id === m.id);
 const completedTasks = milestoneTasks.filter((t) => t.status === "done");
 const pct = milestoneTasks.length > 0 ? Math.round((completedTasks.length / milestoneTasks.length) * 100) : isAchieved ? 100 : 0;

 return (
                      <div
 key={m.id}
 style={{
 border: isInProgress ? "2px solid #6366f1" : "1px solid #e2e8f0",
 borderRadius: 12,
 padding: 18,
 background: isAchieved ? "#f0fdf4" : isInProgress ? "#faf5ff" : "#ffffff",
 }}
 >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                            <span style={{
 width: 28,
 height: 28,
 borderRadius: "50%",
 background: isAchieved ? "#16a34a" : isInProgress ? "#6366f1" : "#94a3b8",
 color: "#ffffff",
 fontSize: 12,
 fontWeight: 800,
 display: "flex",
 alignItems: "center",
 justifyContent: "center",
 }}>
 {idx + 1}
                            </span>
                            <div>
                              <h4 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: "var(--ip-ink)" }}>
 {m.title}
                              </h4>
                              <span style={{ fontSize: 12, color: "var(--ip-muted)" }}>
 Phase Gate {idx + 1} {m.due_date && `• Target: ${m.due_date}`}
                              </span>
                            </div>
                          </div>

                          <span style={{
 padding: "4px 10px",
 borderRadius: 6,
 fontSize: 11,
 fontWeight: 800,
 background: isAchieved ? "#dcfce7" : isInProgress ? "#e0e7ff" : "#f1f5f9",
 color: isAchieved ? "#166534" : isInProgress ? "#4338ca" : "#64748b",
 }}>
 {m.status.toUpperCase()}
                          </span>
                        </div>

 {/* Progress Bar */}
                        <div style={{ marginBottom: 12 }}>
                          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--ip-muted)", marginBottom: 4 }}>
                            <span>Deliverable Completion</span>
                            <span>{pct}%</span>
                          </div>
                          <div style={{ width: "100%", height: 8, background: "#e2e8f0", borderRadius: 4, overflow: "hidden" }}>
                            <div style={{ width: `${pct}%`, height: "100%", background: "#4f46e5", borderRadius: 4, transition: "width 0.4s ease" }} />
                          </div>
                        </div>

 {/* Child Tasks under milestone */}
 {milestoneTasks.length > 0 && (
                          <div style={{ display: "flex", flexDirection: "column", gap: 6, paddingLeft: 38 }}>
 {milestoneTasks.map((t) => (
                              <div
 key={t.id}
 onClick={() => setSelectedTask(t)}
 style={{
 display: "flex",
 alignItems: "center",
 gap: 8,
 fontSize: 12.5,
 color: t.status === "done" ? "#94a3b8" : "#334155",
 cursor: "pointer",
 }}
 >
                                <span style={{ width: 7, height: 7, borderRadius: "50%", background: t.status === "done" ? "#22c55e" : "#94a3b8", flexShrink: 0 }} />
                                <span style={{ textDecoration: t.status === "done" ? "line-through" : "none" }}>{t.title}</span>
                              </div>
 ))}
                          </div>
 )}
                      </div>
 );
 })}
                </div>
              </div>
            </div>
 )}

 {/* =========================================================
 CLICKUP-GRADE TASK COLLABORATION & CHAT DRAWER
 ========================================================= */}
 {selectedTask && (
            <div style={{
 position: "fixed",
 top: 0,
 right: 0,
 bottom: 0,
 width: 500,
 background: "var(--ip-surface)",
 borderLeft: "1px solid var(--ip-line-strong)",
 boxShadow: "-10px 0 30px rgba(0,0,0,0.15)",
 zIndex: 999,
 display: "flex",
 flexDirection: "column",
 }}>
 {/* Drawer Header */}
              <div style={{ padding: "20px 24px", borderBottom: "1px solid var(--ip-line)", display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                <div>
                  <div style={{ display: "flex", gap: 8, marginBottom: 8 }}>
                    <select
 value={selectedTask.status || "todo"}
 onChange={(e) => handleUpdateTaskStatus(selectedTask.id, e.target.value)}
 style={{ padding: "4px 10px", borderRadius: 6, fontSize: 12, fontWeight: 700, border: "1px solid var(--ip-line-strong)" }}
 >
                      <option value="todo"> To Do</option>
                      <option value="in_progress"> In Progress</option>
                      <option value="review"> Review & QA</option>
                      <option value="done"> Done</option>
                    </select>

                    <select
 value={selectedTask.priority || "medium"}
 onChange={(e) => handleUpdateTaskPriority(selectedTask.id, e.target.value)}
 style={{ padding: "4px 10px", borderRadius: 6, fontSize: 12, fontWeight: 700, border: "1px solid var(--ip-line-strong)" }}
 >
                      <option value="low">Low Priority</option>
                      <option value="medium">Medium Priority</option>
                      <option value="high">High Priority</option>
                      <option value="urgent">Urgent</option>
                    </select>
                  </div>
                  <h3 style={{ margin: 0, fontSize: 17, fontWeight: 800, color: "var(--ip-ink)" }}>
 {selectedTask.title}
                  </h3>
                </div>

                <button
 type="button"
 onClick={() => setSelectedTask(null)}
 style={{ background: "transparent", border: "none", fontSize: 20, cursor: "pointer", color: "var(--ip-muted)" }}
 >
 ✕
                </button>
              </div>

 {/* Task Meta details */}
              <div style={{ padding: "16px 24px", background: "var(--ip-paper)", borderBottom: "1px solid var(--ip-line)", fontSize: 12.5, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div>
                  <span style={{ color: "var(--ip-muted)" }}>Project:</span> <strong style={{ color: "var(--ip-ink)" }}>{activeProject.name}</strong>
                </div>
                <div>
                  <span style={{ color: "var(--ip-muted)" }}>Client:</span> <strong style={{ color: "var(--ip-ink)" }}>{activeProject.client_name}</strong>
                </div>
                <div>
                  <span style={{ color: "var(--ip-muted)" }}>Assignee:</span> <strong style={{ color: "var(--ip-ink)" }}>{selectedTask.assigned_to_name || "Lead Engineer"}</strong>
                </div>
                <div>
                  <span style={{ color: "var(--ip-muted)" }}>Methodology:</span> <strong style={{ color: "var(--ip-primary)" }}>Agile Sprint 1</strong>
                </div>
              </div>

 {/* Live Chat / Activity Thread */}
              <div style={{ flex: 1, overflowY: "auto", padding: "20px 24px", display: "flex", flexDirection: "column", gap: 14 }}>
                <div style={{ fontSize: 11, fontWeight: 800, color: "var(--ip-muted)", textTransform: "uppercase", letterSpacing: "0.05em", borderBottom: "1px solid #f1f5f9", paddingBottom: 6 }}>
 Task Chat &amp; Collaboration Stream ({taskComments.length})
                </div>

 {loadingComments ? (
                  <div style={{ textAlign: "center", color: "var(--ip-faint)", fontSize: 13, padding: 20 }}>
 Loading conversation...
                  </div>
 ) : taskComments.length === 0 ? (
                  <div style={{ textAlign: "center", color: "var(--ip-faint)", fontSize: 13, padding: 30, background: "var(--ip-paper)", borderRadius: 8 }}>
 No comments yet. Start the team discussion or tag colleagues with @name!
                  </div>
 ) : (
 taskComments.map((c) => (
                    <div key={c.id} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                      <div style={{ width: 32, height: 32, borderRadius: "50%", background: "var(--ip-primary-soft)", color: "var(--ip-primary)", fontSize: 12, fontWeight: 800, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
 {c.author_name ? c.author_name[0] : "U"}
                      </div>
                      <div style={{ flex: 1, background: "var(--ip-paper)", border: "1px solid var(--ip-line)", borderRadius: 10, padding: "10px 14px" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                          <strong style={{ fontSize: 12.5, color: "var(--ip-ink)" }}>{c.author_name}</strong>
                          <span style={{ fontSize: 11, color: "var(--ip-faint)" }}>{new Date(c.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                        </div>
                        <div style={{ fontSize: 13, color: "var(--ip-ink)", lineHeight: 1.45, whiteSpace: "pre-wrap" }}>
 {c.content}
                        </div>
                      </div>
                    </div>
 ))
 )}
              </div>

 {/* Chat Input Box */}
              <div style={{ padding: "16px 20px", borderTop: "1px solid var(--ip-line)", background: "var(--ip-surface)" }}>
                <form onSubmit={handlePostComment} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <div style={{ display: "flex", gap: 6, fontSize: 11, color: "var(--ip-muted)" }}>
                    <span>Tip: Type <strong>@Tharun</strong> or <strong>@SDR</strong> to mention teammates.</span>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <input
 type="text"
 value={commentInput}
 onChange={(e) => setCommentInput(e.target.value)}
 placeholder="Write an update, ask a question, or reply..."
 style={{
 flex: 1,
 padding: "10px 14px",
 borderRadius: 8,
 border: "1px solid var(--ip-line-strong)",
 fontSize: 13,
 outline: "none",
 }}
                    />
                    <button
 type="submit"
 disabled={sendingComment || !commentInput.trim()}
 style={{
 padding: "10px 18px",
 background: "var(--ip-primary)",
 color: "var(--ip-on-primary)",
 border: "none",
 borderRadius: 8,
 fontSize: 13,
 fontWeight: 700,
 cursor: "pointer",
 }}
 >
 {sendingComment ? "..." : "Send"}
                    </button>
                  </div>
                </form>
              </div>
            </div>
 )}
        </div>
 ) : (
        <div style={{ padding: 60, textAlign: "center", background: "var(--ip-surface)", border: "1px solid var(--ip-line)", borderRadius: 16 }}>
          <h3 style={{ fontSize: 18, color: "var(--ip-ink)" }}>No Delivery Projects Created Yet</h3>
          <p style={{ color: "var(--ip-muted)", fontSize: 13, marginBottom: 20 }}>
 Create a project or win an opportunity in the CRM pipeline to automatically spin off delivery tasks and milestone tracking.
          </p>
          <button
 type="button"
 onClick={() => setNewProjectModal(true)}
 style={{ padding: "10px 20px", background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", borderRadius: 8, fontWeight: 700, cursor: "pointer" }}
 >
 + Create First Project
          </button>
        </div>
 )}

 {/* New Project Modal */}
 {newProjectModal && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15, 23, 42, 0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, padding: 20 }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 16, maxWidth: 480, width: "100%", padding: 28, boxShadow: "0 20px 25px -5px rgba(0,0,0,0.2)" }}>
            <h3 style={{ margin: "0 0 4px 0", fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>New Delivery Project</h3>
            <p style={{ margin: "0 0 18px 0", fontSize: 13, color: "var(--ip-muted)" }}>Track client milestones, agile sprints, and task chats.</p>
            <form onSubmit={handleCreateProject}>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Project Name</label>
                <input required value={projectName} onChange={(e) => setProjectName(e.target.value)} placeholder="e.g. Enterprise CRM AI Rollout" style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }} />
              </div>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Client Organization</label>
                <input required value={clientName} onChange={(e) => setClientName(e.target.value)} placeholder="e.g. VRL Logistics Ltd" style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }} />
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 20 }}>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Budget</label>
                  <input type="number" required value={budget} onChange={(e) => setBudget(Number(e.target.value))} style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }} />
                </div>
                <div>
                  <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Currency</label>
                  <select value={currency} onChange={(e) => setCurrency(e.target.value)} style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}>
                    <option value="USD">USD ($)</option>
                    <option value="INR">INR (₹)</option>
                    <option value="EUR">EUR (€)</option>
                    <option value="GBP">GBP (£)</option>
                  </select>
                </div>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                <button type="button" onClick={() => setNewProjectModal(false)} style={{ padding: "8px 16px", background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", borderRadius: 6, cursor: "pointer", fontSize: 13 }}>Cancel</button>
                <button type="submit" style={{ padding: "8px 18px", background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", borderRadius: 6, fontWeight: 700, cursor: "pointer", fontSize: 13 }}>Create Project</button>
              </div>
            </form>
          </div>
        </div>
 )}

 {/* New Task Modal */}
 {newTaskModal && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15, 23, 42, 0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, padding: 20 }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 16, maxWidth: 460, width: "100%", padding: 28 }}>
            <h3 style={{ margin: "0 0 16px 0", fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>
 Add Task to {kanbanColumns.find((c) => c.key === taskColumnStatus)?.title || "Project"}
            </h3>
            <form onSubmit={handleCreateTask}>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Task Deliverable Title</label>
                <input required value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} placeholder="e.g. Implement Webhook Auth Verification" style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }} />
              </div>
              <div style={{ marginBottom: 16 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Priority</label>
                <select value={taskPriority} onChange={(e) => setTaskPriority(e.target.value)} style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }}>
                  <option value="low">Low Priority</option>
                  <option value="medium">Medium Priority</option>
                  <option value="high">High Priority</option>
                  <option value="urgent">Urgent</option>
                </select>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                <button type="button" onClick={() => setNewTaskModal(false)} style={{ padding: "8px 16px", background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", borderRadius: 6, cursor: "pointer", fontSize: 13 }}>Cancel</button>
                <button type="submit" style={{ padding: "8px 18px", background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", borderRadius: 6, fontWeight: 700, cursor: "pointer", fontSize: 13 }}>Add Task</button>
              </div>
            </form>
          </div>
        </div>
 )}

 {/* New Milestone Modal */}
 {newMilestoneModal && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(15, 23, 42, 0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, padding: 20 }}>
          <div style={{ background: "var(--ip-surface)", borderRadius: 16, maxWidth: 460, width: "100%", padding: 28 }}>
            <h3 style={{ margin: "0 0 16px 0", fontSize: 18, fontWeight: 800, color: "var(--ip-ink)" }}>Add Delivery Milestone</h3>
            <form onSubmit={handleCreateMilestone}>
              <div style={{ marginBottom: 12 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Milestone Title</label>
                <input required value={milestoneTitle} onChange={(e) => setMilestoneTitle(e.target.value)} placeholder="e.g. UAT Signoff & Pilot Launch" style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }} />
              </div>
              <div style={{ marginBottom: 16 }}>
                <label style={{ display: "block", fontSize: 12, fontWeight: 700, color: "var(--ip-ink)", marginBottom: 4 }}>Target Due Date</label>
                <input type="date" value={milestoneDueDate} onChange={(e) => setMilestoneDueDate(e.target.value)} style={{ width: "100%", padding: "9px 12px", border: "1px solid var(--ip-line-strong)", borderRadius: 6, fontSize: 13 }} />
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
                <button type="button" onClick={() => setNewMilestoneModal(false)} style={{ padding: "8px 16px", background: "var(--ip-surface)", border: "1px solid var(--ip-line-strong)", borderRadius: 6, cursor: "pointer", fontSize: 13 }}>Cancel</button>
                <button type="submit" style={{ padding: "8px 18px", background: "var(--ip-primary)", color: "var(--ip-on-primary)", border: "none", borderRadius: 6, fontWeight: 700, cursor: "pointer", fontSize: 13 }}>Add Milestone</button>
              </div>
            </form>
          </div>
        </div>
 )}

 {/* AI Agile Project Co-Builder Modal */}
      <AICoBuilderModal
 isOpen={showAiModal}
 onClose={() => setShowAiModal(false)}
 targetType="project_sprint"
 initialPrompt="Client Onboarding & Telematics IoT Deployment Sprint with Milestones and Kanban tasks"
 industryDefault="Automotive & Fleet Logistics"
 onApply={handleApplyAiProject}
      />
    </div>
 );
}
