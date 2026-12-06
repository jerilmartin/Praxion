import { useEffect, useState } from "react";
import { api } from "../services/api";

const TABS = [
  { id: "infra", label: "Infrastructure Inventory" },
  { id: "findings", label: "Security Findings" },
  { id: "graph", label: "Dependency & Attack Paths" },
  { id: "agents", label: "Agent Governance" },
];

const LAYER_X = {
  network: 110,
  compute: 320,
  iam: 530,
  storage: 760,
  database: 760,
  container: 530,
  other: 530,
};

function TopologyGraph({ nodes, edges }) {
  if (!nodes.length) {
    return (
      <p style={{ color: "var(--muted)" }}>
        Run discovery first to generate the NetworkX infrastructure dependency graph.
      </p>
    );
  }

  const byLayer = {};
  const positioned = nodes.map((node) => {
    const layer = node.resource_type || "other";
    const idx = byLayer[layer] || 0;
    byLayer[layer] = idx + 1;
    const x = LAYER_X[layer] || 440;
    const y = layer === "database" ? 210 + idx * 65 : 70 + idx * 85;
    return { ...node, x, y };
  });
  const byId = Object.fromEntries(positioned.map((n) => [n.id, n]));

  return (
    <svg viewBox="0 0 900 300" className="graph-svg">
      <defs>
        <marker
          id="arrowhead"
          markerWidth="8"
          markerHeight="6"
          refX="8"
          refY="3"
          orient="auto"
        >
          <polygon points="0 0, 8 3, 0 6" fill="#64748b" />
        </marker>
      </defs>

      {edges.map((edge, idx) => {
        const src = byId[edge.source];
        const dst = byId[edge.target];
        if (!src || !dst) return null;
        const midX = (src.x + dst.x) / 2;
        const midY = (src.y + dst.y) / 2 - 8;
        return (
          <g key={`${edge.source}-${edge.target}-${idx}`}>
            <line
              x1={src.x + 65}
              y1={src.y}
              x2={dst.x - 65}
              y2={dst.y}
              stroke="#64748b"
              strokeWidth="2"
              markerEnd="url(#arrowhead)"
            />
            <text x={midX} y={midY} fill="#93a3c7" fontSize="11" textAnchor="middle">
              {edge.relation}
            </text>
          </g>
        );
      })}

      {positioned.map((node) => (
        <g key={node.id} transform={`translate(${node.x}, ${node.y})`}>
          <rect
            x="-65"
            y="-22"
            width="130"
            height="44"
            rx="8"
            fill="#131a2e"
            stroke={node.public ? "#ef4444" : "#4f8cff"}
            strokeWidth="2"
          />
          <text x="0" y="-3" fill="#e6ecf8" fontSize="12" fontWeight="600" textAnchor="middle">
            {node.name}
          </text>
          <text x="0" y="13" fill="#93a3c7" fontSize="10" textAnchor="middle">
            {node.resource_type}
            {node.public ? " • PUBLIC" : ""}
          </text>
        </g>
      ))}
    </svg>
  );
}

export default function Dashboard() {
  const [activeTab, setActiveTab] = useState("infra");
  const [health, setHealth] = useState({ status: "checking" });
  const [resources, setResources] = useState([]);
  const [resourceTotal, setResourceTotal] = useState(0);
  const [findings, setFindings] = useState([]);
  const [scanMode, setScanMode] = useState("");
  const [graphData, setGraphData] = useState({ nodes: [], edges: [] });
  const [attackPaths, setAttackPaths] = useState([]);
  const [agents, setAgents] = useState([]);
  const [logs, setLogs] = useState([]);

  const [typeFilter, setTypeFilter] = useState("");
  const [publicOnly, setPublicOnly] = useState(false);
  const [selectedResource, setSelectedResource] = useState(null);
  const [showUpload, setShowUpload] = useState(false);
  const [stateJsonText, setStateJsonText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refreshAll(nextType = typeFilter, nextPublic = publicOnly) {
    setError("");
    try {
      const h = await api.health();
      setHealth(h);
    } catch {
      setHealth({ status: "offline" });
    }

    try {
      const [infraResp, findingsResp, graphResp, pathsResp, agentsResp, logsResp] =
        await Promise.all([
          api.listInfrastructure({
            limit: 50,
            offset: 0,
            resource_type: nextType || undefined,
            is_public: nextPublic ? true : undefined,
          }),
          api.listFindings({ limit: 50, offset: 0 }),
          api.getGraph(),
          api.getAttackPaths(),
          api.listAgents(),
          api.listLogs(),
        ]);

      setResources(infraResp.items || []);
      setResourceTotal(infraResp.total || 0);
      setFindings(findingsResp.items || []);
      setGraphData(graphResp || { nodes: [], edges: [] });
      setAttackPaths(pathsResp.paths || []);
      setAgents(agentsResp || []);
      setLogs(logsResp || []);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    refreshAll();
  }, []);

  async function handleRunPipeline() {
    setBusy(true);
    setError("");
    try {
      await api.triggerDiscovery({ persist: true });
      const scanResp = await api.triggerScan();
      setScanMode(scanResp.scanner_mode || "");
      await refreshAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDiscover(customState = null) {
    setBusy(true);
    setError("");
    try {
      await api.triggerDiscovery(
        customState ? { state_json: customState, persist: true } : { persist: true }
      );
      setShowUpload(false);
      await refreshAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleScan() {
    setBusy(true);
    setError("");
    try {
      const scanResp = await api.triggerScan();
      setScanMode(scanResp.scanner_mode || "");
      await refreshAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function handleUploadSubmit() {
    try {
      const parsed = JSON.parse(stateJsonText);
      handleDiscover(parsed);
    } catch {
      setError("Invalid JSON in Terraform state payload.");
    }
  }

  const isHealthy = health.status === "ok";
  const criticalOrHigh = findings.filter(
    (f) => f.severity === "critical" || f.severity === "high"
  ).length;

  return (
    <main className="layout">
      <header className="header">
        <div className="title">
          <h1>Praxion</h1>
          <p>Autonomous Cloud Infrastructure Security, Agent Governance & Remediation</p>
        </div>
        <div className="header-actions">
          <div className="badge">
            <span className={`dot ${isHealthy ? "ok" : "error"}`} />
            <span>Backend: {health.status}</span>
          </div>
          <button className="primary" onClick={handleRunPipeline} disabled={busy}>
            {busy ? "Running Pipeline..." : "Run Discovery + Security Scan"}
          </button>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <section className="grid">
        <div className="card">
          <div className="card-label">Discovered Resources</div>
          <div className="card-value">{resourceTotal}</div>
          <div className="card-sub">Terraform Simulated / Uploaded</div>
        </div>
        <div className="card">
          <div className="card-label">Security Findings</div>
          <div className="card-value">{findings.length}</div>
          <div className="card-sub">{criticalOrHigh} Critical / High</div>
        </div>
        <div className="card">
          <div className="card-label">Attack Paths</div>
          <div className="card-value">{attackPaths.length}</div>
          <div className="card-sub">NetworkX Traversal</div>
        </div>
        <div className="card">
          <div className="card-label">Governed Agents</div>
          <div className="card-value">{agents.length}</div>
          <div className="card-sub">Fail-Closed OPA Gate</div>
        </div>
      </section>

      <nav className="tabs">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            className={`tab-btn ${activeTab === tab.id ? "active" : ""}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {activeTab === "infra" && (
        <section className="card">
          <div className="toolbar">
            <div className="filters">
              <select
                value={typeFilter}
                onChange={(e) => {
                  const val = e.target.value;
                  setTypeFilter(val);
                  refreshAll(val, publicOnly);
                }}
              >
                <option value="">All Resource Types</option>
                <option value="compute">compute</option>
                <option value="storage">storage</option>
                <option value="database">database</option>
                <option value="network">network</option>
                <option value="iam">iam</option>
              </select>
              <label style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", fontSize: "0.88rem" }}>
                <input
                  type="checkbox"
                  checked={publicOnly}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setPublicOnly(checked);
                    refreshAll(typeFilter, checked);
                  }}
                />
                Public Only
              </label>
            </div>
            <div className="filters">
              <button className="secondary" onClick={() => setShowUpload((v) => !v)}>
                {showUpload ? "Close State Upload" : "Upload Terraform JSON"}
              </button>
              <button className="primary" onClick={() => handleDiscover(null)} disabled={busy}>
                Run Discovery
              </button>
            </div>
          </div>

          {showUpload && (
            <div style={{ marginBottom: "1rem" }}>
              <textarea
                placeholder='Paste Terraform `terraform show -json` payload here...'
                value={stateJsonText}
                onChange={(e) => setStateJsonText(e.target.value)}
              />
              <div style={{ marginTop: "0.5rem" }}>
                <button className="primary" onClick={handleUploadSubmit} disabled={busy || !stateJsonText.trim()}>
                  Ingest State JSON
                </button>
              </div>
            </div>
          )}

          {resources.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>
              No resources match the current filter. Click <strong>Run Discovery</strong> to ingest
              the simulated Terraform environment.
            </p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Provider</th>
                  <th>Region</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {resources.map((item) => (
                  <tr
                    key={item.id}
                    className="clickable"
                    onClick={() => setSelectedResource(selectedResource?.id === item.id ? null : item)}
                  >
                    <td>{item.name}</td>
                    <td>
                      <span className="pill">{item.resource_type}</span>
                    </td>
                    <td>{item.provider}</td>
                    <td>{item.region || "—"}</td>
                    <td>{item.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {selectedResource && (
            <pre className="code-box">
              {JSON.stringify(
                {
                  id: selectedResource.id,
                  name: selectedResource.name,
                  configuration: selectedResource.configuration,
                  tags: selectedResource.tags,
                },
                null,
                2
              )}
            </pre>
          )}
        </section>
      )}

      {activeTab === "findings" && (
        <section className="card">
          <div className="toolbar">
            <div>
              <h2 style={{ margin: 0, fontSize: "1.1rem" }}>Security Scan Findings</h2>
              {scanMode && (
                <span style={{ fontSize: "0.8rem", color: "var(--muted)" }}>
                  Scanner mode: {scanMode}
                </span>
              )}
            </div>
            <button className="primary" onClick={handleScan} disabled={busy}>
              {busy ? "Scanning..." : "Run Security Scan"}
            </button>
          </div>

          {findings.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>
              No findings recorded yet. Click <strong>Run Security Scan</strong> to evaluate
              discovered infrastructure.
            </p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Severity</th>
                  <th>Check ID</th>
                  <th>Scanner</th>
                  <th>Title & Remediation</th>
                  <th>Risk</th>
                </tr>
              </thead>
              <tbody>
                {findings.map((f) => (
                  <tr key={f.id}>
                    <td>
                      <span className={`pill sev-${f.severity}`}>{f.severity.toUpperCase()}</span>
                    </td>
                    <td>{f.check_id}</td>
                    <td>{f.scanner}</td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{f.title}</div>
                      <div style={{ color: "var(--muted)", fontSize: "0.84rem", marginTop: "0.2rem" }}>
                        {f.description}
                      </div>
                      {f.details?.remediation && (
                        <div style={{ color: "#93c5fd", fontSize: "0.82rem", marginTop: "0.25rem" }}>
                          Fix: {f.details.remediation}
                        </div>
                      )}
                    </td>
                    <td>{f.risk_score ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {activeTab === "graph" && (
        <section className="card">
          <div className="toolbar">
            <h2 style={{ margin: 0, fontSize: "1.1rem" }}>
              Infrastructure Dependency Graph & Attack Paths
            </h2>
          </div>

          <TopologyGraph nodes={graphData.nodes || []} edges={graphData.edges || []} />

          <h3 style={{ margin: "0.5rem 0 0.75rem", fontSize: "1rem" }}>
            Detected Attack Paths ({attackPaths.length})
          </h3>
          {attackPaths.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>
              No attack paths found yet. Run discovery to populate the topology graph.
            </p>
          ) : (
            attackPaths.map((p, idx) => (
              <div key={idx} className="attack-path">
                {p.nodes.map((name, nIdx) => (
                  <span key={`${name}-${nIdx}`} style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem" }}>
                    <span className="pill">{name}</span>
                    {nIdx < p.nodes.length - 1 && <span className="arrow">→</span>}
                  </span>
                ))}
              </div>
            ))
          )}
        </section>
      )}

      {activeTab === "agents" && (
        <section className="card">
          <h2 style={{ margin: "0 0 0.75rem", fontSize: "1.1rem" }}>Registered AI Agents</h2>
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Role</th>
                <th>Status</th>
                <th>Allowed Operations</th>
              </tr>
            </thead>
            <tbody>
              {agents.map((a) => (
                <tr key={a.id}>
                  <td>{a.name}</td>
                  <td>
                    <span className="pill">{a.role}</span>
                  </td>
                  <td>{a.status}</td>
                  <td style={{ color: "var(--muted)", fontSize: "0.84rem" }}>
                    {(a.permissions?.allowed_operations || []).join(", ") || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3 style={{ margin: "1.5rem 0 0.75rem", fontSize: "1rem" }}>
            Recent Agent Activity Logs ({logs.length})
          </h3>
          {logs.length === 0 ? (
            <p style={{ color: "var(--muted)" }}>
              No agent execution logs recorded yet. Autonomous agent runs log authorization
              outcomes and timings here.
            </p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Agent</th>
                  <th>Action</th>
                  <th>Authorized</th>
                  <th>Duration</th>
                  <th>Error</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td>{log.agent_id}</td>
                    <td>{log.action}</td>
                    <td>{log.authorized ? "Allowed" : "Denied"}</td>
                    <td>{log.execution_time_ms ? `${log.execution_time_ms.toFixed(1)} ms` : "—"}</td>
                    <td>{log.error || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
    </main>
  );
}
