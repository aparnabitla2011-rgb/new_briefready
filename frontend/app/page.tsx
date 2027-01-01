"use client";

import { useEffect, useState } from "react";
import { Activity, ArrowUpRight, CheckCircle2, CircleAlert, FileText, Layers3, RefreshCw } from "lucide-react";

type Dashboard = {
  stats?: { total_projects: number; active_projects: number; draft_projects: number; approved_projects: number; open_blockers: number; library_questions: number };
  projects?: Array<{ id: number; title: string; client_name?: string; status: string; readiness_percent: number; open_questions: number; updated_at: string }>;
};

export default function Home() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  async function refresh() {
    setLoading(true); setError("");
    try {
      const response = await fetch("/api/dashboard", { cache: "no-store" });
      if (!response.ok) throw new Error(`API returned ${response.status}`);
      setData(await response.json());
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to connect to the BriefReady API."); }
    finally { setLoading(false); }
  }
  useEffect(() => { void refresh(); }, []);
  const stats = data?.stats;
  return <main className="min-h-screen">
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
        <div className="flex items-center gap-3"><div className="rounded-xl bg-indigo-600 p-2 text-white"><Layers3 size={22}/></div><div><h1 className="text-xl font-bold tracking-tight">BriefReady</h1><p className="text-xs text-slate-500">From unclear requests to verified briefs</p></div></div>
        <div className="flex items-center gap-3"><button onClick={refresh} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm hover:bg-slate-50"><RefreshCw size={15}/> Refresh</button><a href="/legacy" className="flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700">Open workspace <ArrowUpRight size={16}/></a></div>
      </div>
    </header>
    <section className="mx-auto max-w-7xl px-6 py-8">
      <div className="mb-7"><p className="text-sm font-semibold text-indigo-600">PROJECT OVERVIEW</p><h2 className="mt-1 text-3xl font-bold tracking-tight">Your workspace</h2><p className="mt-2 text-slate-600">Project health and activity at a glance.</p></div>
      {error && <div className="mb-5 flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900"><CircleAlert size={20}/><div><p className="font-semibold">Backend connection needed</p><p className="text-sm">{error}. Start the FastAPI backend on port 8000, then refresh.</p></div></div>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {[["Total projects",stats?.total_projects],["Active projects",stats?.active_projects],["Draft projects",stats?.draft_projects],["Approved projects",stats?.approved_projects],["Open blockers",stats?.open_blockers],["Question library",stats?.library_questions]].map(([label,value])=><div key={String(label)} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-center justify-between text-sm text-slate-500"><span>{label}</span><Activity size={17}/></div><p className="mt-3 text-3xl font-bold">{loading ? "—" : value ?? 0}</p></div>)}
      </div>
      <div className="mt-8 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4"><div><h3 className="font-semibold">Recent projects</h3><p className="text-sm text-slate-500">Live data from your BriefReady database</p></div><FileText className="text-slate-400"/></div>
        {loading ? <p className="p-6 text-sm text-slate-500">Loading projects…</p> : (data?.projects?.length ?? 0) === 0 ? <div className="p-8 text-center"><CheckCircle2 className="mx-auto text-slate-400"/><p className="mt-2 font-medium">No projects yet</p><p className="mt-1 text-sm text-slate-500">Open the workspace to create your first project.</p></div> : <div className="divide-y divide-slate-100">{data?.projects?.map(p=><a href="/legacy" key={p.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 hover:bg-slate-50"><div><p className="font-semibold">{p.title}</p><p className="mt-1 text-xs text-slate-500">{p.client_name || "No client"} · {p.status}</p></div><div className="text-right"><p className="font-semibold">{p.readiness_percent}% ready</p><p className="text-xs text-slate-500">{p.open_questions} open questions</p></div></a>)}</div>}
      </div>
      <div className="mt-6 rounded-xl border border-indigo-100 bg-indigo-50 p-4 text-sm text-indigo-950"><strong>Compatibility note:</strong> The original full-featured workspace remains available through “Open workspace” while the React interface is introduced. All existing API routes, analysis logic, PDF generation, dependency graph assets and workflows are retained in the backend package.</div>
    </section>
  </main>;
}
