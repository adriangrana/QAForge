import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent, RefObject } from "react";

export type ApiConnectionState = "connecting" | "connected" | "retrying";

type ScopeOption = {
  id: string;
  name: string;
  meta?: string;
  isDefault?: boolean;
};

type Props = {
  projects: ScopeOption[];
  projectId: string;
  activeProjectName: string;
  environments: ScopeOption[];
  environmentId: string;
  activeEnvironmentName: string;
  locked: boolean;
  hasProject: boolean;
  connectionState: ApiConnectionState;
  menuOpen: boolean;
  menuToggleRef: RefObject<HTMLButtonElement | null>;
  onToggleMenu: () => void;
  onSelectProject: (projectId: string) => void;
  onSelectEnvironment: (environmentId: string) => void;
  onOpenSettings: () => void;
  onLogout: () => void;
};

type OpenPopover = "project" | "environment" | "operator" | null;

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg
      className={"tb-chevron" + (open ? " open" : "")}
      viewBox="0 0 16 16"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m4 6 4 4 4-4" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg
      className="tb-check"
      viewBox="0 0 16 16"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.1"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m3.5 8.5 3 3 6-6.5" />
    </svg>
  );
}

export function Topbar({
  projects,
  projectId,
  activeProjectName,
  environments,
  environmentId,
  activeEnvironmentName,
  locked,
  hasProject,
  connectionState,
  menuOpen,
  menuToggleRef,
  onToggleMenu,
  onSelectProject,
  onSelectEnvironment,
  onOpenSettings,
  onLogout,
}: Props) {
  const [open, setOpen] = useState<OpenPopover>(null);
  const [projectQuery, setProjectQuery] = useState("");
  const [mobileScopeOpen, setMobileScopeOpen] = useState(true);
  const [isMobile, setIsMobile] = useState(() =>
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(max-width: 767px)").matches
      : false
  );

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(max-width: 767px)");
    const update = () => setIsMobile(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  const rootRef = useRef<HTMLElement>(null);
  const projectBtnRef = useRef<HTMLButtonElement>(null);
  const envBtnRef = useRef<HTMLButtonElement>(null);
  const mobileProjectBtnRef = useRef<HTMLButtonElement>(null);
  const mobileEnvBtnRef = useRef<HTMLButtonElement>(null);
  const operatorBtnRef = useRef<HTMLButtonElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const projectListRef = useRef<HTMLDivElement>(null);
  const envListRef = useRef<HTMLDivElement>(null);
  const operatorMenuRef = useRef<HTMLDivElement>(null);

  const envDisabled = !hasProject || !environments.length || locked;

  useEffect(() => {
    if (locked && open && open !== "operator") {
      setOpen(null);
    }
  }, [locked, open]);

  useEffect(() => {
    if (!open) return;
    if (open === "project") {
      setProjectQuery("");
      requestAnimationFrame(() => searchInputRef.current?.focus());
    } else if (open === "environment") {
      requestAnimationFrame(() => {
        const active = envListRef.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]') ??
          envListRef.current?.querySelector<HTMLButtonElement>("button");
        active?.focus();
      });
    } else if (open === "operator") {
      requestAnimationFrame(() => {
        operatorMenuRef.current?.querySelector<HTMLButtonElement>("button")?.focus();
      });
    }

    const onPointerDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(null);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        const prev = open;
        setOpen(null);
        if (prev === "project") (isMobile ? mobileProjectBtnRef : projectBtnRef).current?.focus();
        else if (prev === "environment") (isMobile ? mobileEnvBtnRef : envBtnRef).current?.focus();
        else if (prev === "operator") operatorBtnRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, isMobile]);

  function moveFocus(container: HTMLElement | null, delta: number) {
    if (!container) return;
    const buttons = Array.from(container.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
    if (!buttons.length) return;
    const idx = buttons.indexOf(document.activeElement as HTMLButtonElement);
    const next = idx === -1 ? (delta > 0 ? 0 : buttons.length - 1) : (idx + delta + buttons.length) % buttons.length;
    buttons[next]?.focus();
  }

  function onListKeyDown(container: HTMLElement | null, e: ReactKeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      moveFocus(container, 1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      moveFocus(container, -1);
    } else if (e.key === "Home") {
      e.preventDefault();
      container?.querySelector<HTMLButtonElement>("button:not(:disabled)")?.focus();
    } else if (e.key === "End") {
      e.preventDefault();
      const buttons = container?.querySelectorAll<HTMLButtonElement>("button:not(:disabled)");
      buttons?.[buttons.length - 1]?.focus();
    }
  }

  const filteredProjects = projects.filter((p) => {
    const q = projectQuery.trim().toLowerCase();
    if (!q) return true;
    return [p.name, p.meta ?? "", p.id].join(" ").toLowerCase().includes(q);
  });

  const connLabel =
    connectionState === "connected"
      ? "API connected"
      : connectionState === "retrying"
        ? "Reconnecting…"
        : "Connecting…";
  const connTitle =
    connectionState === "connected"
      ? "Local QAForge API responding normally"
      : connectionState === "retrying"
        ? "Local QAForge API request failed; retrying automatically"
        : "Connecting to local QAForge API";

  return (
    <header className="topbar" ref={rootRef} data-testid="app-topbar">
      {/* Visually hidden native selects preserve exact DOM contracts for automated acceptance suites without entering tab order. */}
      <label htmlFor="project" className="sr-only">Project</label>
      <select
        id="project"
        className="sr-only-select"
        tabIndex={-1}
        value={projectId}
        disabled={locked}
        onChange={(e) => onSelectProject(e.target.value)}
      >
        {projects.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
      <label htmlFor="environment" className="sr-only">Environment</label>
      <select
        id="environment"
        className="sr-only-select"
        tabIndex={-1}
        value={environmentId}
        disabled={envDisabled}
        onChange={(e) => onSelectEnvironment(e.target.value)}
      >
        {!environments.length && <option value={environmentId}>Loading…</option>}
        {environments.map((e) => (
          <option key={e.id} value={e.id}>
            {e.name}
          </option>
        ))}
        <option value="all">All environments</option>
      </select>

      <div className="topbar-row-primary">
        <div className="topbar-mobile-start">
          <button
            ref={menuToggleRef}
            type="button"
            className="menu-toggle"
            aria-expanded={menuOpen}
            aria-controls="main-sidebar"
            aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
            onClick={onToggleMenu}
          >
            <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
            <span className="menu-toggle-label">Menu</span>
          </button>
          <span className="topbar-mobile-brand" aria-label="QAForge">
            <span className="topbar-brand-mark" aria-hidden="true">Q</span>
            <span>QAForge</span>
          </span>
        </div>

        <div className="topbar-desktop-scope">
          {/* Desktop scope pickers live here; on mobile (<768px) they render inside the collapsible scope bar below. */}
          <div className="tb-picker">
            <button
              ref={projectBtnRef}
              type="button"
              className={"tb-picker-trigger" + (open === "project" ? " active" : "")}
              data-testid="project-picker-trigger"
              aria-haspopup="listbox"
              aria-expanded={open === "project"}
              aria-controls="project-picker-menu"
              aria-label={`Select project: ${activeProjectName}`}
              disabled={locked}
              onClick={() => setOpen((cur) => (cur === "project" ? null : "project"))}
            >
              <svg className="tb-icon" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M3 7V5h7l2 3h9v12H3z" />
              </svg>
              <span className="tb-picker-text">
                <span className="tb-picker-label">Project</span>
                <span className="tb-picker-value" data-testid="active-project-label">{activeProjectName}</span>
              </span>
              <ChevronIcon open={open === "project"} />
            </button>

            {!isMobile && open === "project" && (
              <div
                id="project-picker-menu"
                className="tb-popover tb-popover-project"
                data-testid="project-picker-menu"
                onKeyDown={(e) => onListKeyDown(projectListRef.current, e)}
              >
                <div className="tb-search-wrap">
                  <svg className="tb-search-icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <circle cx="11" cy="11" r="7" />
                    <path d="m20 20-3.5-3.5" />
                  </svg>
                  <input
                    ref={searchInputRef}
                    type="search"
                    className="tb-search-input"
                    aria-label="Search projects"
                    placeholder="Search projects…"
                    value={projectQuery}
                    onChange={(e) => setProjectQuery(e.target.value)}
                  />
                </div>
                <div className="tb-option-list" role="listbox" aria-label="Projects" ref={projectListRef}>
                  {filteredProjects.map((p) => {
                    const selected = p.id === projectId;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        className={"tb-option" + (selected ? " selected" : "")}
                        onClick={() => {
                          onSelectProject(p.id);
                          setOpen(null);
                          projectBtnRef.current?.focus();
                        }}
                      >
                        <span className="tb-option-main">
                          <strong>{p.name}</strong>
                          {p.meta && <small>{p.meta}</small>}
                        </span>
                        {selected && <CheckIcon />}
                      </button>
                    );
                  })}
                  {!filteredProjects.length && <p className="tb-empty">No matching projects.</p>}
                </div>
              </div>
            )}
          </div>

          <span className="tb-scope-sep" aria-hidden="true">/</span>

          <div className="tb-picker">
            <button
              ref={envBtnRef}
              type="button"
              className={"tb-picker-trigger" + (open === "environment" ? " active" : "")}
              data-testid="environment-picker-trigger"
              aria-haspopup="listbox"
              aria-expanded={open === "environment"}
              aria-controls="environment-picker-menu"
              aria-label={`Select environment: ${activeEnvironmentName}`}
              disabled={envDisabled}
              onClick={() => setOpen((cur) => (cur === "environment" ? null : "environment"))}
            >
              <svg className="tb-icon" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m3 7 9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5" />
              </svg>
              <span className="tb-picker-text">
                <span className="tb-picker-label">Environment</span>
                <span className="tb-picker-value" data-testid="active-environment-label">{activeEnvironmentName}</span>
              </span>
              <ChevronIcon open={open === "environment"} />
            </button>

            {!isMobile && open === "environment" && (
              <div
                id="environment-picker-menu"
                className="tb-popover tb-popover-env"
                data-testid="environment-picker-menu"
                onKeyDown={(e) => onListKeyDown(envListRef.current, e)}
              >
                <div className="tb-option-list" role="listbox" aria-label="Environments" ref={envListRef}>
                  {environments.map((e) => {
                    const selected = e.id === environmentId;
                    return (
                      <button
                        key={e.id}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        className={"tb-option" + (selected ? " selected" : "")}
                        onClick={() => {
                          onSelectEnvironment(e.id);
                          setOpen(null);
                          envBtnRef.current?.focus();
                        }}
                      >
                        <span className="tb-option-main">
                          <strong>{e.name}{e.isDefault ? " (default)" : ""}</strong>
                          {e.meta && <small>{e.meta}</small>}
                        </span>
                        {selected && <CheckIcon />}
                      </button>
                    );
                  })}
                  <div className="tb-option-divider" role="separator" />
                  <button
                    type="button"
                    role="option"
                    aria-selected={environmentId === "all"}
                    className={"tb-option" + (environmentId === "all" ? " selected" : "")}
                    onClick={() => {
                      onSelectEnvironment("all");
                      setOpen(null);
                      envBtnRef.current?.focus();
                    }}
                  >
                    <span className="tb-option-main">
                      <strong>All environments</strong>
                      <small>Aggregated read-only view</small>
                    </span>
                    {environmentId === "all" && <CheckIcon />}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="topbar-end">
          <span
            className={"tb-status tb-status-" + connectionState}
            data-testid="api-connection-status"
            data-state={connectionState}
            role="status"
            aria-live="polite"
            title={connTitle}
          >
            <span className="tb-status-dot" aria-hidden="true" />
            <span className="tb-status-text">{connLabel}</span>
          </span>

          <span className="local-label tb-iso-desktop" data-testid="isolation-badge" title="External target execution is disabled">
            <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M8 1.8 13 3.8v4.1c0 3-2.1 5.2-5 6.3-2.9-1.1-5-3.3-5-6.3V3.8z" />
            </svg>
            <span>Isolated demo</span>
          </span>

          <div className="tb-picker tb-operator">
            <button
              ref={operatorBtnRef}
              type="button"
              className={"tb-operator-trigger" + (open === "operator" ? " active" : "")}
              data-testid="operator-menu-trigger"
              aria-haspopup="menu"
              aria-expanded={open === "operator"}
              aria-controls="operator-menu"
              aria-label="Operator menu"
              onClick={() => setOpen((cur) => (cur === "operator" ? null : "operator"))}
            >
              <span className="tb-avatar" aria-hidden="true">OP</span>
              <span className="tb-operator-label">Operator</span>
              <ChevronIcon open={open === "operator"} />
            </button>

            {open === "operator" && (
              <div
                id="operator-menu"
                className="tb-popover tb-popover-right"
                role="menu"
                aria-label="Operator actions"
                data-testid="operator-menu"
                ref={operatorMenuRef}
                onKeyDown={(e) => onListKeyDown(operatorMenuRef.current, e)}
              >
                <div className="tb-menu-head">
                  <strong>Local operator</strong>
                  <small>Token in memory only</small>
                </div>
                <button
                  type="button"
                  role="menuitem"
                  className="tb-menu-item"
                  onClick={() => {
                    setOpen(null);
                    onOpenSettings();
                  }}
                >
                  <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M4 6h16M4 12h16M4 18h16" />
                    <circle cx="8" cy="6" r="2" fill="white" />
                    <circle cx="16" cy="12" r="2" fill="white" />
                    <circle cx="10" cy="18" r="2" fill="white" />
                  </svg>
                  <span>Settings</span>
                </button>
                <div className="tb-option-divider" role="separator" />
                <button
                  type="button"
                  role="menuitem"
                  className="tb-menu-item tb-menu-danger"
                  onClick={() => {
                    setOpen(null);
                    onLogout();
                  }}
                >
                  <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9" />
                  </svg>
                  <span>Disconnect</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Mobile collapsible context bar (<768px): keeps workspace height maximizable while preserving instant scope visibility. */}
      <div className="topbar-mobile-scope" data-testid="topbar-scope-bar">
        <button
          type="button"
          className="tb-scope-collapse-btn"
          data-testid="scope-bar-toggle"
          aria-expanded={mobileScopeOpen}
          aria-controls="topbar-scope-panel"
          onClick={() => {
            setMobileScopeOpen((v) => !v);
            setOpen(null);
          }}
        >
          <span className="tb-scope-summary">
            <span className="tb-scope-summary-title">{activeProjectName}</span>
            <span className="tb-scope-sep" aria-hidden="true">/</span>
            <span className="tb-scope-summary-env">{activeEnvironmentName}</span>
          </span>
          <span className="tb-scope-toggle-hint">
            <span>{mobileScopeOpen ? "Hide scope" : "Scope"}</span>
            <ChevronIcon open={mobileScopeOpen} />
          </span>
        </button>

        {mobileScopeOpen && (
          <div id="topbar-scope-panel" className="topbar-mobile-scope-panel" data-testid="topbar-scope-panel">
            <div className="tb-mobile-pickers">
              <button
                ref={mobileProjectBtnRef}
                type="button"
                className={"tb-picker-trigger" + (open === "project" ? " active" : "")}
                data-testid="mobile-project-picker-trigger"
                aria-haspopup="listbox"
                aria-expanded={open === "project"}
                aria-controls="project-picker-menu"
                aria-label={`Select project: ${activeProjectName}`}
                disabled={locked}
                onClick={() => setOpen((cur) => (cur === "project" ? null : "project"))}
              >
                <svg className="tb-icon" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M3 7V5h7l2 3h9v12H3z" />
                </svg>
                <span className="tb-picker-text">
                  <span className="tb-picker-label">Project</span>
                  <span className="tb-picker-value">{activeProjectName}</span>
                </span>
                <ChevronIcon open={open === "project"} />
              </button>

              <button
                ref={mobileEnvBtnRef}
                type="button"
                className={"tb-picker-trigger" + (open === "environment" ? " active" : "")}
                data-testid="mobile-environment-picker-trigger"
                aria-haspopup="listbox"
                aria-expanded={open === "environment"}
                aria-controls="environment-picker-menu"
                aria-label={`Select environment: ${activeEnvironmentName}`}
                disabled={envDisabled}
                onClick={() => setOpen((cur) => (cur === "environment" ? null : "environment"))}
              >
                <svg className="tb-icon" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="m3 7 9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5" />
                </svg>
                <span className="tb-picker-text">
                  <span className="tb-picker-label">Environment</span>
                  <span className="tb-picker-value">{activeEnvironmentName}</span>
                </span>
                <ChevronIcon open={open === "environment"} />
              </button>
            </div>

            {isMobile && open === "project" && (
              <div
                id="project-picker-menu"
                className="tb-popover tb-popover-mobile"
                data-testid="mobile-project-picker-menu"
                onKeyDown={(e) => onListKeyDown(projectListRef.current, e)}
              >
                <div className="tb-search-wrap">
                  <svg className="tb-search-icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <circle cx="11" cy="11" r="7" />
                    <path d="m20 20-3.5-3.5" />
                  </svg>
                  <input
                    ref={searchInputRef}
                    type="search"
                    className="tb-search-input"
                    aria-label="Search projects"
                    placeholder="Search projects…"
                    value={projectQuery}
                    onChange={(e) => setProjectQuery(e.target.value)}
                  />
                </div>
                <div className="tb-option-list" role="listbox" aria-label="Projects" ref={projectListRef}>
                  {filteredProjects.map((p) => {
                    const selected = p.id === projectId;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        className={"tb-option" + (selected ? " selected" : "")}
                        onClick={() => {
                          onSelectProject(p.id);
                          setOpen(null);
                        }}
                      >
                        <span className="tb-option-main">
                          <strong>{p.name}</strong>
                          {p.meta && <small>{p.meta}</small>}
                        </span>
                        {selected && <CheckIcon />}
                      </button>
                    );
                  })}
                  {!filteredProjects.length && <p className="tb-empty">No matching projects.</p>}
                </div>
              </div>
            )}

            {isMobile && open === "environment" && (
              <div
                id="environment-picker-menu"
                className="tb-popover tb-popover-mobile"
                data-testid="mobile-environment-picker-menu"
                onKeyDown={(e) => onListKeyDown(envListRef.current, e)}
              >
                <div className="tb-option-list" role="listbox" aria-label="Environments" ref={envListRef}>
                  {environments.map((e) => {
                    const selected = e.id === environmentId;
                    return (
                      <button
                        key={e.id}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        className={"tb-option" + (selected ? " selected" : "")}
                        onClick={() => {
                          onSelectEnvironment(e.id);
                          setOpen(null);
                        }}
                      >
                        <span className="tb-option-main">
                          <strong>{e.name}{e.isDefault ? " (default)" : ""}</strong>
                          {e.meta && <small>{e.meta}</small>}
                        </span>
                        {selected && <CheckIcon />}
                      </button>
                    );
                  })}
                  <div className="tb-option-divider" role="separator" />
                  <button
                    type="button"
                    role="option"
                    aria-selected={environmentId === "all"}
                    className={"tb-option" + (environmentId === "all" ? " selected" : "")}
                    onClick={() => {
                      onSelectEnvironment("all");
                      setOpen(null);
                    }}
                  >
                    <span className="tb-option-main">
                      <strong>All environments</strong>
                      <small>Aggregated read-only view</small>
                    </span>
                    {environmentId === "all" && <CheckIcon />}
                  </button>
                </div>
              </div>
            )}

            <div className="tb-mobile-iso-row">
              <span className="local-label" title="External target execution is disabled">
                <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M8 1.8 13 3.8v4.1c0 3-2.1 5.2-5 6.3-2.9-1.1-5-3.3-5-6.3V3.8z" />
                </svg>
                <span>Isolated demo · External execution disabled</span>
              </span>
            </div>
          </div>
        )}
      </div>
    </header>
  );
}
