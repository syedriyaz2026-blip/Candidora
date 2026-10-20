import { useState } from "react";
import {
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Target,
  FileText,
  Brain as BrainIcon,
  Shield,
  MapPin,
  DollarSign,
  GraduationCap,
  Briefcase,
} from "lucide-react";
import { aiApi } from "../api";
import {
  Badge,
  Button,
  Modal,
  Panel,
  useAction,
} from "../ui";

interface ResumeAnalysis {
  ats_score: number;
  missing_skills: string[];
  strengths: string[];
  weaknesses: string[];
  improvement_suggestions: string[];
  keyword_density: Record<string, number>;
  readability_score: number;
  section_completeness: Record<string, boolean>;
}

interface JobMatchAnalysis {
  match_percentage: number;
  missing_skills: string[];
  experience_gap: string | null;
  education_gap: string | null;
  salary_fit: string | null;
  location_fit: string | null;
  matched_skills: string[];
  preferred_matched: string[];
  recommendations: string[];
}

function ScoreCircle({ score, size = 80, strokeWidth = 6 }: { score: number; size?: number; strokeWidth?: number }) {
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - score / 100);
  const color = score >= 80 ? "#22c55e" : score >= 60 ? "#eab308" : "#ef4444";

  return (
    <svg width={size} height={size} className="score-circle">
      <circle
        cx={size / 2}
        cy={size / 2}
        r={radius}
        fill="none"
        stroke="var(--border)"
        strokeWidth={strokeWidth}
      />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={radius}
        fill="none"
        stroke={color}
        strokeWidth={strokeWidth}
        strokeDasharray={circumference}
        strokeDashoffset={offset}
        strokeLinecap="round"
        style={{ transform: "rotate(-90deg)", transformOrigin: "center" }}
      />
      <text
        x={size / 2}
        y={size / 2 + 6}
        textAnchor="middle"
        fill="var(--fg)"
        fontSize={size * 0.25}
        fontWeight="bold"
      >
        {Math.round(score)}
      </text>
    </svg>
  );
}

function SkillTag({ skill, matched = true, missing = false }: { skill: string; matched?: boolean; missing?: boolean }) {
  return (
    <span
      className={`skill-tag ${matched ? "matched" : ""} ${missing ? "missing" : ""}`}
      title={missing ? "Missing skill" : "Matched skill"}
    >
      {skill}
      {missing && <XCircle size={10} />}
      {matched && !missing && <CheckCircle2 size={10} />}
    </span>
  );
}

function GapCard({ icon: Icon, title, value }: { icon: React.ElementType; title: string; value: string | null }) {
  if (!value) return null;
  const isPositive = value.includes("Meets") || value.includes("Excellent") || value.includes("Good fit") || value.includes("Match:");
  const isNegative = value.includes("Gap") || value.includes("Below") || value.includes("Mismatch") || value.includes("short");
  
  return (
    <div className="panel gap-card" style={{ borderLeft: `4px solid ${isPositive ? "#22c55e" : isNegative ? "#ef4444" : "#eab308"}` }}>
      <div className="gap-header">
        <Icon size={18} style={{ color: isPositive ? "#22c55e" : isNegative ? "#ef4444" : "#eab308" }} />
        <span className="gap-title">{title}</span>
      </div>
      <p className="gap-value">{value}</p>
    </div>
  );
}

export function AIResumeAnalyzer({ resumeId, onClose }: { resumeId: string; onClose: () => void }) {
  const [analysis, setAnalysis] = useState<ResumeAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { act, busy } = useAction();

  const runAnalysis = async () => {
    try {
      setLoading(true);
      const result = await aiApi.analyzeResume(resumeId);
      setAnalysis(result);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  if (loading && !analysis) {
    return (
      <Modal title="AI Resume Analyzer" onClose={onClose} wide>
        <div className="analysis-loading" style={{ textAlign: "center", padding: "40px" }}>
          <BrainIcon size={48} className="spin" style={{ color: "var(--primary)", marginBottom: "16px" }} />
          <p>Analyzing resume with AI...</p>
          <p className="muted small">Checking ATS compatibility, skills, and structure</p>
        </div>
      </Modal>
    );
  }

  if (error) {
    return (
      <Modal title="AI Resume Analyzer" onClose={onClose} wide>
        <div className="analysis-error" style={{ textAlign: "center", padding: "40px" }}>
          <AlertTriangle size={48} style={{ color: "var(--danger)", marginBottom: "16px" }} />
          <p>Analysis failed: {error}</p>
          <Button onClick={() => act(runAnalysis, "Retrying...")}>Retry</Button>
        </div>
      </Modal>
    );
  }

  if (!analysis) return null;

  return (
    <Modal title="AI Resume Analyzer" onClose={onClose} wide>
      <div className="ai-analysis">
        <div className="analysis-header" style={{ display: "flex", gap: "24px", alignItems: "center", marginBottom: "24px", flexWrap: "wrap" }}>
          <ScoreCircle score={analysis.ats_score} size={100} />
          <div className="score-summary" style={{ flex: 1, minWidth: 200 }}>
            <h3 style={{ margin: "0 0 8px" }}>ATS Compatibility Score</h3>
            <p className="muted" style={{ margin: "0 0 16px" }}>
              {analysis.ats_score >= 80 ? "Excellent" : analysis.ats_score >= 60 ? "Good - needs improvements" : "Needs significant work"}
            </p>
            <div className="score-breakdown" style={{ display: "flex", gap: "16px", flexWrap: "wrap" }}>
              <span><Shield size={14} /> ATS Ready: {analysis.ats_score >= 70 ? "Yes" : "No"}</span>
              <span><FileText size={14} /> Readability: {Math.round(analysis.readability_score)}%</span>
              <span><Target size={14} /> Sections Complete: {Math.round(Object.values(analysis.section_completeness).filter(Boolean).length * 100 / Object.keys(analysis.section_completeness).length)}%</span>
            </div>
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(350px, 1fr))", gap: "16px" }}>
          <Panel title="Strengths" subtitle={`${analysis.strengths.length} identified`}>
            <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
              {analysis.strengths.map((s, i) => (
                <li key={i} style={{ display: "flex", alignItems: "flex-start", gap: "8px", marginBottom: "8px" }}>
                  <CheckCircle2 size={14} className="success" style={{ flexShrink: 0, marginTop: "2px" }} />
                  <span>{s}</span>
                </li>
              ))}
              {analysis.strengths.length === 0 && <li style={{ color: "var(--muted)" }}>No major strengths detected</li>}
            </ul>
          </Panel>

          <Panel title="Weaknesses" subtitle={`${analysis.weaknesses.length} identified`}>
            <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
              {analysis.weaknesses.map((w, i) => (
                <li key={i} style={{ display: "flex", alignItems: "flex-start", gap: "8px", marginBottom: "8px" }}>
                  <XCircle size={14} className="danger" style={{ flexShrink: 0, marginTop: "2px" }} />
                  <span>{w}</span>
                </li>
              ))}
              {analysis.weaknesses.length === 0 && <li style={{ color: "var(--muted)" }}>No major weaknesses detected</li>}
            </ul>
          </Panel>

          <Panel title="Improvement Suggestions" subtitle={`${analysis.improvement_suggestions.length} recommendations`}>
            <ol style={{ paddingLeft: "20px", margin: 0 }}>
              {analysis.improvement_suggestions.map((s, i) => (
                <li key={i} style={{ marginBottom: "8px" }}>{s}</li>
              ))}
            </ol>
          </Panel>

          <Panel title="Section Completeness" subtitle="Resume structure analysis">
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "8px" }}>
              {Object.entries(analysis.section_completeness).map(([section, complete]) => (
                <label key={section} style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "default" }}>
                  <input type="checkbox" checked={complete} disabled />
                  <span style={{ color: complete ? "var(--success)" : "var(--danger)", fontWeight: complete ? 500 : 400 }}>
                    {section.charAt(0).toUpperCase() + section.slice(1)}
                  </span>
                </label>
              ))}
            </div>
          </Panel>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(350px, 1fr))", gap: "16px" }}>
          <Panel title="Missing Skills" subtitle={`${analysis.missing_skills.length} skills not detected`}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
              {analysis.missing_skills.slice(0, 30).map((skill) => (
                <SkillTag key={skill} skill={skill} missing />
              ))}
              {analysis.missing_skills.length === 0 && <p className="muted">All common skills detected!</p>}
            </div>
          </Panel>

          <Panel title="Keyword Density" subtitle="How often skills appear in resume">
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr style={{ borderBottom: "1px solid var(--border)" }}>
                  <th style={{ textAlign: "left", padding: "8px" }}>Skill</th>
                  <th style={{ textAlign: "left", padding: "8px" }}>Mentions</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(analysis.keyword_density)
                  .sort(([, a], [, b]) => b - a)
                  .slice(0, 20)
                  .map(([skill, count]) => (
                    <tr key={skill} style={{ borderBottom: "1px solid var(--border)" }}>
                      <td style={{ padding: "8px" }}>{skill}</td>
                      <td style={{ padding: "8px" }}><Badge>{count}x</Badge></td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </Panel>
        </div>

        <div className="modal-actions" style={{ display: "flex", justifyContent: "flex-end", gap: "8px", marginTop: "16px", paddingTop: "16px", borderTop: "1px solid var(--border)" }}>
          <Button variant="secondary" onClick={onClose}>Close</Button>
          <Button onClick={() => act(runAnalysis, "Resume analysis complete")} busy={busy}>Re-analyze</Button>
        </div>
      </div>
    </Modal>
  );
}

export function AIJobMatchAnalyzer({ jobId, roleId, onClose }: { jobId: string; roleId: string; onClose: () => void }) {
  const [analysis, setAnalysis] = useState<JobMatchAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { act, busy } = useAction();

  const runAnalysis = async () => {
    try {
      setLoading(true);
      const result = await aiApi.analyzeJobMatch(jobId, roleId);
      setAnalysis(result);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  if (loading && !analysis) {
    return (
      <Modal title="AI Job Match Analysis" onClose={onClose} wide>
        <div className="analysis-loading" style={{ textAlign: "center", padding: "40px" }}>
          <Target size={48} className="spin" style={{ color: "var(--primary)", marginBottom: "16px" }} />
          <p>Analyzing job match with AI...</p>
          <p className="muted small">Comparing resume, profile, and job requirements</p>
        </div>
      </Modal>
    );
  }

  if (error) {
    return (
      <Modal title="AI Job Match Analysis" onClose={onClose} wide>
        <div className="analysis-error" style={{ textAlign: "center", padding: "40px" }}>
          <AlertTriangle size={48} style={{ color: "var(--danger)", marginBottom: "16px" }} />
          <p>Analysis failed: {error}</p>
          <Button onClick={() => act(runAnalysis, "Retrying...")}>Retry</Button>
        </div>
      </Modal>
    );
  }

  if (!analysis) return null;

  const matchColor = analysis.match_percentage >= 70 ? "#22c55e" : analysis.match_percentage >= 50 ? "#eab308" : "#ef4444";
  const matchLabel = analysis.match_percentage >= 70 ? "Strong Match" : analysis.match_percentage >= 50 ? "Moderate Match" : "Low Match";

  return (
    <Modal title="AI Job Match Analysis" onClose={onClose} wide>
      <div className="ai-analysis">
        <div className="match-header" style={{ display: "flex", gap: "24px", alignItems: "center", marginBottom: "24px", flexWrap: "wrap" }}>
          <ScoreCircle score={analysis.match_percentage} size={120} strokeWidth={8} />
          <div className="match-summary" style={{ flex: 1, minWidth: 200 }}>
            <h3 style={{ margin: "0 0 8px" }}>Overall Match</h3>
            <p style={{ margin: "0 0 16px", fontWeight: 600, color: matchColor }}>
              {matchLabel}
            </p>
            <div className="match-breakdown" style={{ display: "flex", gap: "16px", flexWrap: "wrap" }}>
              <GapCard icon={Briefcase} title="Experience Gap" value={analysis.experience_gap} />
              <GapCard icon={GraduationCap} title="Education Gap" value={analysis.education_gap} />
              <GapCard icon={DollarSign} title="Salary Fit" value={analysis.salary_fit} />
              <GapCard icon={MapPin} title="Location Fit" value={analysis.location_fit} />
            </div>
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(350px, 1fr))", gap: "16px" }}>
          {analysis.recommendations.length > 0 && (
            <div style={{ gridColumn: "1 / -1" }}>
              <Panel title="AI Recommendations">
                <ol style={{ paddingLeft: "20px", margin: 0 }}>
                  {analysis.recommendations.map((r, i) => (
                    <li key={i} style={{ marginBottom: "8px" }}>{r}</li>
                  ))}
                </ol>
              </Panel>
            </div>
          )}
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(350px, 1fr))", gap: "16px" }}>
          <Panel title="Matched Mandatory Skills" subtitle={`${analysis.matched_skills.length} skills`}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
              {analysis.matched_skills.map((skill) => <SkillTag key={skill} skill={skill} matched />)}
              {analysis.matched_skills.length === 0 && <p className="muted">No mandatory skills matched</p>}
            </div>
          </Panel>

          <Panel title="Matched Preferred Skills" subtitle={`${analysis.preferred_matched.length} skills`}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
              {analysis.preferred_matched.map((skill) => <SkillTag key={skill} skill={skill} matched />)}
              {analysis.preferred_matched.length === 0 && <p className="muted">No preferred skills matched</p>}
            </div>
          </Panel>

          <Panel title="Missing Mandatory Skills" subtitle={`${analysis.missing_skills.length} skills`}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
              {analysis.missing_skills.map((skill) => <SkillTag key={skill} skill={skill} missing />)}
              {analysis.missing_skills.length === 0 && <p className="muted">All mandatory skills present!</p>}
            </div>
          </Panel>
        </div>

        <div className="modal-actions" style={{ display: "flex", justifyContent: "flex-end", gap: "8px", marginTop: "16px", paddingTop: "16px", borderTop: "1px solid var(--border)" }}>
          <Button variant="secondary" onClick={onClose}>Close</Button>
          <Button onClick={() => act(runAnalysis, "Re-analyzed")} busy={busy}>Re-analyze</Button>
        </div>
      </div>
    </Modal>
  );
}