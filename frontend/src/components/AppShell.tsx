import type { ReactNode } from "react";
import { useWorkspace } from "../state/Workspace";
import { clockSeconds } from "../lib/format";
import { Badge, Segmented } from "./ui";
import type { Route } from "../lib/router";

const NAV: { route: Route; label: string; icon: string }[] = [
  { route: "overview", label: "Overview", icon: "grid" },
  { route: "operations", label: "Digital twin", icon: "cube" },
  { route: "scenarios", label: "Scenarios", icon: "sliders" },
  { route: "experiments", label: "Experiments", icon: "flask" },
  { route: "optimisation", label: "Optimisation", icon: "trend" },
  { route: "results", label: "Results", icon: "bars" },
  { route: "documentation", label: "Documentation", icon: "book" },
];

const TITLES: Record<Route, string> = {
  overview: "Operations overview",
  operations: "Airport digital twin",
  scenarios: "Scenarios and runs",
  experiments: "Research experiments",
  optimisation: "Operational optimisation",
  results: "Results and comparisons",
  documentation: "Research documentation",
};

function Icon({ name }: { name: string }) {
  const paths: Record<string, ReactNode> = {
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1.4" />
        <rect x="14" y="3" width="7" height="7" rx="1.4" />
        <rect x="3" y="14" width="7" height="7" rx="1.4" />
        <rect x="14" y="14" width="7" height="7" rx="1.4" />
      </>
    ),
    cube: (
      <>
        <path d="M12 3 21 8v8l-9 5-9-5V8z" />
        <path d="M3 8l9 5 9-5M12 13v8" />
      </>
    ),
    sliders: (
      <>
        <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
        <circle cx="16" cy="7" r="2" />
        <circle cx="10" cy="17" r="2" />
      </>
    ),
    flask: (
      <>
        <path d="M9 3h6M10 3v6L5 19a1.5 1.5 0 0 0 1.3 2h11.4a1.5 1.5 0 0 0 1.3-2L14 9V3" />
        <path d="M7.5 15h9" />
      </>
    ),
    trend: (
      <>
        <path d="M4 17l5-5 4 3 7-8" />
        <path d="M15 7h5v5" />
      </>
    ),
    bars: (
      <>
        <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />
      </>
    ),
    book: (
      <>
        <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5z" />
        <path d="M4 5.5v16M8 7h8M8 11h6" />
      </>
    ),
    play: <path d="M8 5v14l11-7z" />,
    pause: (
      <>
        <path d="M8 5v14M16 5v14" />
      </>
    ),
    layers: (
      <>
        <path d="M12 3 3 8l9 5 9-5z" />
        <path d="m3 13 9 5 9-5" />
      </>
    ),
  };
  return (
    <svg
      viewBox="0 0 24 24"
      width="18"
      height="18"
      fill={name === "play" || name === "pause" ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
}

function PlaybackBar() {
  const {
    twin,
    minute,
    setMinute,
    playing,
    setPlaying,
    speed,
    setSpeed,
    aggregation,
    setAggregation,
  } = useWorkspace();
  if (!twin) return null;
  const duration = twin.meta.duration_minutes;
  return (
    <div className="playback-bar" aria-label="Historical replay controls">
      <div className="playback-mode">
        <span className="replay-dot" />
        Historical replay
      </div>
      <button
        type="button"
        className="play-button"
        aria-label={playing ? "Pause replay" : "Play replay"}
        onClick={() => {
          if (!playing && minute >= duration) setMinute(0);
          setPlaying(!playing);
        }}
      >
        <Icon name={playing ? "pause" : "play"} />
      </button>
      <div className="playback-clock">
        <strong className="mono">
          {clockSeconds(twin.meta.start_time, minute)}
        </strong>
        <span>
          {Math.floor(minute / 60)}h {String(Math.floor(minute % 60)).padStart(2, "0")}m
          {" / "}
          {Math.floor(duration / 60)}h {String(Math.floor(duration % 60)).padStart(2, "0")}m
        </span>
      </div>
      <input
        className="timeline-range"
        type="range"
        min={0}
        max={duration}
        step={0.5}
        value={Math.min(minute, duration)}
        onChange={(event) => {
          setPlaying(false);
          setMinute(Number(event.target.value));
        }}
        aria-label="Simulation time"
      />
      <div className="playback-speed">
        <span>Speed</span>
        <Segmented
          ariaLabel="Replay speed"
          value={speed}
          onChange={(value) => setSpeed(value)}
          options={[
            { value: 1, label: "1×" },
            { value: 5, label: "5×" },
            { value: 10, label: "10×" },
            { value: 20, label: "20×" },
          ]}
        />
      </div>
      <label className="aggregation-control">
        <span>Agent represents</span>
        <select
          value={aggregation}
          onChange={(event) => setAggregation(Number(event.target.value))}
          aria-label="Passenger aggregation factor"
        >
          <option value={1}>1 passenger</option>
          <option value={2}>2 passengers</option>
          <option value={5}>5 passengers</option>
          <option value={10}>10 passengers</option>
        </select>
      </label>
    </div>
  );
}

export default function AppShell({
  route,
  navigate,
  children,
}: {
  route: Route;
  navigate: (route: Route) => void;
  children: ReactNode;
}) {
  const {
    health,
    twin,
    minute,
    selectedRun,
    lastCompletedExperiment,
    sidebarCollapsed,
    toggleSidebar,
  } = useWorkspace();
  const showPlayback = twin && (route === "overview" || route === "operations");
  return (
    <div className={`app-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <div className="brand-copy">
            <strong>Ganges AOC</strong>
            <small>Operations research</small>
          </div>
          <button
            type="button"
            className="sidebar-toggle"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {sidebarCollapsed ? "»" : "«"}
          </button>
        </div>
        <nav className="nav" aria-label="Workspaces">
          {NAV.map((item) => (
            <button
              key={item.route}
              type="button"
              className={route === item.route ? "nav-item is-active" : "nav-item"}
              onClick={() => navigate(item.route)}
              title={item.label}
            >
              <Icon name={item.icon} />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="sidebar-status">
            <span className={`status-dot ${health ? "is-ok" : "is-off"}`} />
            {health === null ? "Checking API" : health ? "API connected" : "API offline"}
          </div>
          <p>
            Batch simulation replay. Positions are derived from recorded passenger
            states, not live tracking.
          </p>
        </div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="topbar-title">
            <span className="topbar-app">Ganges AOC</span>
            <span className="topbar-separator" />
            <strong>{TITLES[route]}</strong>
          </div>
          <div className="topbar-context">
            <Badge tone={twin ? "accent" : "neutral"}>
              {twin ? "Historical replay" : "No run loaded"}
            </Badge>
            <span className="topbar-scenario">
              {selectedRun ? selectedRun.scenario_name : "Select a run to begin"}
            </span>
            <span className="mono topbar-clock">
              {twin ? clockSeconds(twin.meta.start_time, minute) : "--:--"}
              {selectedRun ? ` · seed ${selectedRun.seed}` : ""}
            </span>
          </div>
          <div className="topbar-actions">
            <div className="last-experiment">
              <span>Last completed experiment</span>
              <strong>{lastCompletedExperiment?.experiment_id ?? "—"}</strong>
            </div>
            <button
              type="button"
              className="button primary"
              onClick={() => navigate("scenarios")}
            >
              New run
            </button>
          </div>
        </header>
        <div className="app-content">{children}</div>
        {showPlayback ? <PlaybackBar /> : null}
      </div>
    </div>
  );
}
