/**
 * Zustand stores — auth, active repo, active job.
 */
import { create } from "zustand";
import { persist } from "zustand/middleware";

// ─── Auth store ────────────────────────────────────────────────────────────

interface AuthStore {
  orgId: string | null;
  setOrgId: (id: string | null) => void;
}

export const useAuthStore = create<AuthStore>()(
  persist(
    (set) => ({
      orgId: null,
      setOrgId: (id) => set({ orgId: id }),
    }),
    { name: "cl_auth" }
  )
);

// ─── Active repository store ──────────────────────────────────────────────

interface RepoStore {
  repoId: string | null;
  repoName: string | null;
  setRepo: (id: string, name: string) => void;
  clearRepo: () => void;
}

export const useRepoStore = create<RepoStore>()((set) => ({
  repoId: null,
  repoName: null,
  setRepo: (id, name) => set({ repoId: id, repoName: name }),
  clearRepo: () => set({ repoId: null, repoName: null }),
}));

// ─── Active job store ──────────────────────────────────────────────────────

interface JobProgress {
  jobId: string;
  status: string;
  progress: number;
  message?: string;
}

interface JobStore {
  jobs: Record<string, JobProgress>;
  upsertJob: (job: JobProgress) => void;
  removeJob: (id: string) => void;
}

export const useJobStore = create<JobStore>()((set) => ({
  jobs: {},
  upsertJob: (job) =>
    set((state) => ({ jobs: { ...state.jobs, [job.jobId]: job } })),
  removeJob: (id) =>
    set((state) => {
      const j = { ...state.jobs };
      delete j[id];
      return { jobs: j };
    }),
}));
