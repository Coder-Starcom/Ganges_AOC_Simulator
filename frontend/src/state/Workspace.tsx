import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, type RunRequest } from "../api";
import type {
  Experiment,
  RunSummary,
  ScenarioSummary,
  TwinPayload,
} from "../types";
import type { TwinLayers, TwinSelection } from "../components/TwinViewport";

interface WorkspaceValue {
  health: boolean | null;
  scenarios: ScenarioSummary[];
  experiments: Experiment[];
  runs: RunSummary[];
  bootError: string | null;
  booting: boolean;
  selectedRunId: string | null;
  selectedRun: RunSummary | null;
  twin: TwinPayload | null;
  twinLoading: boolean;
  twinError: string | null;
  minute: number;
  playing: boolean;
  speed: number;
  clockRef: React.MutableRefObject<number>;
  setMinute: (value: number) => void;
  setPlaying: (value: boolean) => void;
  setSpeed: (value: number) => void;
  layers: TwinLayers;
  toggleLayer: (key: keyof TwinLayers) => void;
  aggregation: number;
  setAggregation: (value: number) => void;
  selection: TwinSelection;
  setSelection: (value: TwinSelection) => void;
  roofVisible: boolean;
  setRoofVisible: (value: boolean) => void;
  focusId: string | null;
  focusToken: number;
  focusFacility: (id: string | null) => void;
  resetToken: number;
  resetView: () => void;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  selectRun: (id: string) => void;
  refreshRuns: () => Promise<RunSummary[]>;
  createRun: (payload: RunRequest) => Promise<RunSummary>;
  lastCompletedExperiment: Experiment | null;
}

const WorkspaceContext = createContext<WorkspaceValue | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<boolean | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [booting, setBooting] = useState(true);
  const [bootError, setBootError] = useState<string | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [twin, setTwin] = useState<TwinPayload | null>(null);
  const [twinLoading, setTwinLoading] = useState(false);
  const [twinError, setTwinError] = useState<string | null>(null);
  const [minute, setMinuteState] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [layers, setLayers] = useState<TwinLayers>({
    routes: false,
    queues: true,
    utilisation: false,
    congestion: false,
    flights: true,
  });
  const [aggregation, setAggregation] = useState(5);
  const [selection, setSelection] = useState<TwinSelection>(null);
  const [roofVisible, setRoofVisible] = useState(false);
  const [focusId, setFocusId] = useState<string | null>(null);
  const [focusToken, setFocusToken] = useState(0);
  const [resetToken, setResetToken] = useState(0);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const clockRef = useRef(0);
  const playingRef = useRef(false);
  const speedRef = useRef(1);
  const twinRef = useRef<TwinPayload | null>(null);

  twinRef.current = twin;

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const results = await Promise.allSettled([
        api.health(),
        api.scenarios(),
        api.runs(),
        api.experiments(),
      ]);
      if (cancelled) return;
      const [healthResult, scenarioResult, runResult, experimentResult] = results;
      if (healthResult.status === "fulfilled") setHealth(true);
      else setHealth(false);
      if (scenarioResult.status === "fulfilled") {
        setScenarios(scenarioResult.value);
      } else {
        setBootError(
          scenarioResult.reason instanceof Error
            ? scenarioResult.reason.message
            : "Could not load scenarios",
        );
      }
      if (runResult.status === "fulfilled") {
        setRuns(runResult.value);
        if (runResult.value.length) {
          setSelectedRunId((current) => current ?? runResult.value[0].id);
        }
      } else if (scenarioResult.status === "fulfilled") {
        setBootError(
          runResult.reason instanceof Error
            ? runResult.reason.message
            : "Could not load runs",
        );
      }
      if (experimentResult.status === "fulfilled") {
        setExperiments(experimentResult.value);
      }
      setBooting(false);
    };
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!selectedRunId) {
      setTwin(null);
      return;
    }
    let cancelled = false;
    setTwinLoading(true);
    setTwinError(null);
    api
      .twin(selectedRunId)
      .then((payload) => {
        if (cancelled) return;
        setTwin(payload);
        const start = payload.meta.duration_minutes * 0.34;
        clockRef.current = start;
        setMinuteState(start);
        setPlaying(false);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setTwinError(
          error instanceof Error ? error.message : "Could not load run payload",
        );
      })
      .finally(() => {
        if (!cancelled) setTwinLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedRunId]);

  useEffect(() => {
    playingRef.current = playing;
  }, [playing]);

  useEffect(() => {
    speedRef.current = speed;
  }, [speed]);

  useEffect(() => {
    let frame = 0;
    let last = performance.now();
    let lastUi = 0;
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      const dt = Math.min(0.25, (now - last) / 1000);
      last = now;
      const active = twinRef.current;
      if (!active) return;
      if (playingRef.current) {
        clockRef.current = Math.min(
          active.meta.duration_minutes,
          clockRef.current + dt * speedRef.current * 2,
        );
        if (now - lastUi > 240) {
          lastUi = now;
          setMinuteState(clockRef.current);
        }
        if (clockRef.current >= active.meta.duration_minutes) {
          setPlaying(false);
        }
      }
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, []);

  const setMinute = useCallback((value: number) => {
    const max = twinRef.current?.meta.duration_minutes ?? 0;
    const next = Math.max(0, Math.min(max, value));
    clockRef.current = next;
    setMinuteState(next);
  }, []);

  const selectRun = useCallback((id: string) => {
    setSelectedRunId(id);
    setSelection(null);
  }, []);

  const refreshRuns = useCallback(async () => {
    const next = await api.runs();
    setRuns(next);
    return next;
  }, []);

  const createRun = useCallback(
    async (payload: RunRequest) => {
      const created = await api.createRun(payload);
      await refreshRuns();
      setSelectedRunId(created.id);
      setSelection(null);
      return created;
    },
    [refreshRuns],
  );

  const toggleLayer = useCallback((key: keyof TwinLayers) => {
    setLayers((current) => ({ ...current, [key]: !current[key] }));
  }, []);

  const focusFacility = useCallback((id: string | null) => {
    setFocusId(id);
    setFocusToken((value) => value + 1);
  }, []);

  const resetView = useCallback(() => {
    setFocusId(null);
    setResetToken((value) => value + 1);
  }, []);

  const selectedRun = useMemo(
    () => runs.find((row) => row.id === selectedRunId) ?? null,
    [runs, selectedRunId],
  );
  const lastCompletedExperiment = useMemo(
    () =>
      experiments.find((row) => row.status === "completed") ??
      experiments[0] ??
      null,
    [experiments],
  );

  const value: WorkspaceValue = {
    health,
    scenarios,
    experiments,
    runs,
    bootError,
    booting,
    selectedRunId,
    selectedRun,
    twin,
    twinLoading,
    twinError,
    minute,
    playing,
    speed,
    clockRef,
    setMinute,
    setPlaying,
    setSpeed,
    layers,
    toggleLayer,
    aggregation,
    setAggregation,
    selection,
    setSelection,
    roofVisible,
    setRoofVisible,
    focusId,
    focusToken,
    focusFacility,
    resetToken,
    resetView,
    sidebarCollapsed,
    toggleSidebar: () => setSidebarCollapsed((value) => !value),
    selectRun,
    refreshRuns,
    createRun,
    lastCompletedExperiment,
  };

  return (
    <WorkspaceContext.Provider value={value}>
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceValue {
  const context = useContext(WorkspaceContext);
  if (!context) {
    throw new Error("useWorkspace must be used inside WorkspaceProvider");
  }
  return context;
}
