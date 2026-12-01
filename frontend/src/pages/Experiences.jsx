import { useEffect, useMemo, useRef, useState } from "react";
import {
  Search,
  CheckCircle2,
  Calendar,
  GraduationCap,
  Mic,
  MicOff,
  Send,
  Clock,
  ShieldAlert,
  RefreshCw,
  Volume2,
} from "lucide-react";
import { getDriveOptions, getExperiences, submitExperience } from "../api";

function Experiences({ user, dataVersion, onRefreshUser, onDataUpdated }) {
  const [experiences, setExperiences] = useState([]);
  const [driveOptions, setDriveOptions] = useState([]);
  const [search, setSearch] = useState("");
  const [companyFilter, setCompanyFilter] = useState("ALL");
  const [yearFilter, setYearFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Voice & Testimony Form state
  const [selectedCompany, setSelectedCompany] = useState("");
  const [selectedDriveId, setSelectedDriveId] = useState("");
  const [roundName, setRoundName] = useState("");
  const [testimonyText, setTestimonyText] = useState("");
  const [interimText, setInterimText] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [speechSupported, setSpeechSupported] = useState(true);
  const [speechNotice, setSpeechNotice] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState("");
  const [submitError, setSubmitError] = useState("");

  const recognitionRef = useRef(null);

  const loadData = () => {
    setLoading(true);
    setError("");
    Promise.all([getExperiences(), getDriveOptions()])
      .then(([exps, drives]) => {
        setExperiences(exps);
        setDriveOptions(drives);
      })
      .catch((err) => setError(err.message || "Unable to load student experiences."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, [dataVersion, user?.account_status]);

  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setSpeechSupported(false);
    }
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // ignore
        }
      }
    };
  }, []);

  const driveCompanies = useMemo(() => {
    return Array.from(new Set(driveOptions.map((d) => d.company_name))).sort();
  }, [driveOptions]);

  const filteredDrivesForForm = useMemo(() => {
    if (!selectedCompany) return driveOptions;
    return driveOptions.filter((d) => d.company_name === selectedCompany);
  }, [driveOptions, selectedCompany]);

  const filterCompanies = useMemo(
    () => ["ALL", ...Array.from(new Set(experiences.map((e) => e.company_name))).sort()],
    [experiences]
  );

  const filterYears = useMemo(
    () => ["ALL", ...Array.from(new Set(experiences.map((e) => String(e.year)))).sort((a, b) => b - a)],
    [experiences]
  );

  const filtered = experiences.filter((exp) => {
    const matchesSearch = [
      exp.company_name,
      exp.round_name,
      exp.student_name,
      exp.student_branch,
      exp.experience_text,
      exp.role,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase());
    const matchesCompany = companyFilter === "ALL" || exp.company_name === companyFilter;
    const matchesYear = yearFilter === "ALL" || String(exp.year) === yearFilter;
    return matchesSearch && matchesCompany && matchesYear;
  });

  const toggleRecording = () => {
    setSpeechNotice("");
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setSpeechSupported(false);
      setSpeechNotice("Browser speech recognition is unavailable here. Please type your testimony directly below.");
      return;
    }

    if (isRecording && recognitionRef.current) {
      recognitionRef.current.stop();
      setIsRecording(false);
      setInterimText("");
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-IN";

    recognition.onresult = (event) => {
      let finalChunk = "";
      let interimChunk = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalChunk += transcript + " ";
        } else {
          interimChunk += transcript;
        }
      }
      if (finalChunk) {
        setTestimonyText((prev) => {
          const base = prev.trimEnd();
          return base ? `${base} ${finalChunk.trim()}` : finalChunk.trim();
        });
      }
      setInterimText(interimChunk);
    };

    recognition.onerror = (event) => {
      setIsRecording(false);
      setInterimText("");
      if (event.error === "not-allowed") {
        setSpeechNotice("Microphone permission was denied. Allow mic access or type your testimony manually.");
      } else {
        setSpeechNotice(`Speech recognition stopped (${event.error}). You can edit or type in the box below.`);
      }
    };

    recognition.onend = () => {
      setIsRecording(false);
      setInterimText("");
    };

    recognitionRef.current = recognition;
    recognition.start();
    setIsRecording(true);
  };

  const handleSubmitTestimony = async (e) => {
    e.preventDefault();
    setSubmitError("");
    setSubmitSuccess("");

    if (isRecording && recognitionRef.current) {
      recognitionRef.current.stop();
      setIsRecording(false);
    }

    if (!selectedDriveId) {
      setSubmitError("Please select the company and placement drive.");
      return;
    }
    if (testimonyText.trim().length < 15) {
      setSubmitError("Please provide at least 15 characters describing your experience.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await submitExperience({
        drive_id: Number(selectedDriveId),
        round_name: roundName.trim() || "Overall Recruitment Experience",
        experience_text: testimonyText.trim(),
      });
      setSubmitSuccess(res.message || "Testimony submitted and pending administrator approval.");
      setRoundName("");
      setTestimonyText("");
      setInterimText("");
      loadData();
      onDataUpdated?.();
    } catch (err) {
      setSubmitError(err.message || "Failed to submit testimony.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="page-content">
      <div className="welcome-row">
        <div>
          <h2>Student &amp; Alumni Experiences</h2>
        </div>
        <span className="count-pill">{filtered.length} Testimonies</span>
      </div>

      {/* Alumni Voice Testimony Studio */}
      {user?.is_alumni && !user?.is_approved_alumni && (
        <div className="panel approval-pending-banner">
          <div className="approval-pending-info">
            <ShieldAlert size={22} />
            <div>
              <strong>Alumni Account Pending Administrator Approval</strong>
              <p className="muted">
                You can read approved placement experiences below. Voice &amp; text testimony submission will unlock
                once an Administrator activates your alumni status.
              </p>
            </div>
          </div>
          <button type="button" className="secondary-btn" onClick={onRefreshUser}>
            <RefreshCw size={14} /> Check Approval Status
          </button>
        </div>
      )}

      {user?.is_approved_alumni && (
        <div className="panel voice-studio-panel">
          <div className="panel-heading">
            <div>
              <h3>Share Your Interview Testimony</h3>
            </div>
            <Volume2 size={20} className="icon-subtle" />
          </div>

          {submitError && <div className="alert-banner error">{submitError}</div>}
          {submitSuccess && <div className="alert-banner success">{submitSuccess}</div>}
          {speechNotice && <div className="alert-banner warning">{speechNotice}</div>}

          {driveOptions.length === 0 ? (
            <div className="empty-state">
              No placement drives exist in the database yet. Once an Administrator uploads placement data, you can
              attach your testimony to a company drive.
            </div>
          ) : (
            <form onSubmit={handleSubmitTestimony} className="voice-form">
              <div className="voice-form-grid">
                <label className="form-field">
                  <span>Company (Filter Drives)</span>
                  <select
                    value={selectedCompany}
                    onChange={(e) => {
                      const comp = e.target.value;
                      setSelectedCompany(comp);
                      setSelectedDriveId("");
                    }}
                  >
                    <option value="">All Companies</option>
                    {driveCompanies.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="form-field">
                  <span>Placement Drive *</span>
                  <select
                    required
                    value={selectedDriveId}
                    onChange={(e) => setSelectedDriveId(e.target.value)}
                  >
                    <option value="">Select company drive...</option>
                    {filteredDrivesForForm.map((d) => (
                      <option key={d.drive_id} value={d.drive_id}>
                        {d.company_name} — {d.role} ({d.year})
                      </option>
                    ))}
                  </select>
                </label>

                <label className="form-field">
                  <span>Round / Stage</span>
                  <input
                    className="plain-input"
                    type="text"
                    placeholder="e.g., Technical Round 1, OA + HR"
                    value={roundName}
                    onChange={(e) => setRoundName(e.target.value)}
                  />
                </label>
              </div>

              <div className="voice-controls-bar">
                <button
                  type="button"
                  className={`mic-button ${isRecording ? "recording" : ""}`}
                  onClick={toggleRecording}
                  disabled={!speechSupported}
                >
                  {isRecording ? <MicOff size={17} /> : <Mic size={17} />}
                  <span>
                    {isRecording
                      ? "Stop Voice Recording"
                      : speechSupported
                      ? "Speak Testimony (Microphone)"
                      : "Speech Recognition Unavailable"}
                  </span>
                </button>

                {isRecording && (
                  <span className="recording-indicator">
                    <span className="pulse-dot" /> Listening... speak clearly into your microphone
                  </span>
                )}
              </div>

              {interimText && (
                <div className="interim-preview">
                  <strong>Live speech preview:</strong> {interimText}
                </div>
              )}

              <label className="form-field">
                <span>Editable Transcription / Testimony *</span>
                <textarea
                  rows={4}
                  required
                  placeholder="Click the microphone button to dictate your interview experience, or type/edit your testimony here..."
                  value={testimonyText}
                  onChange={(e) => setTestimonyText(e.target.value)}
                />
              </label>

              <div className="voice-submit-row">
                <span className="muted">
                  Posting as <strong>{user.name}</strong> ({user.branch || "RVCE"} · Class of{" "}
                  {user.graduation_year || 2025})
                </span>
                <button type="submit" className="primary-button" disabled={submitting}>
                  <Send size={15} />
                  {submitting ? "Submitting..." : "Submit Testimony"}
                </button>
              </div>
            </form>
          )}
        </div>
      )}

      {/* Search & Filter */}
      <div className="filter-bar">
        <label className="search-box">
          <Search size={18} />
          <input
            placeholder="Search company, round, topic, alumni..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>

        <div className="filter-controls-row">
          <select
            className="filter-select"
            value={companyFilter}
            onChange={(e) => setCompanyFilter(e.target.value)}
          >
            {filterCompanies.map((c) => (
              <option key={c} value={c}>
                {c === "ALL" ? "All Companies" : c}
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={yearFilter}
            onChange={(e) => setYearFilter(e.target.value)}
          >
            {filterYears.map((y) => (
              <option key={y} value={y}>
                {y === "ALL" ? "All Years" : `Year ${y}`}
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading && <p className="empty-state">Loading testimonies...</p>}
      {error && <p className="error-state">{error}</p>}

      {!loading && !error && (
        <div className="experience-list">
          {filtered.map((exp) => {
            const statusLower = String(exp.submission_status || "APPROVED").toLowerCase();
            return (
              <article className="experience-card" key={exp.experience_id}>
                <div className="experience-top">
                  <div className="experience-company-block">
                    <div className="company-logo">{exp.company_name.charAt(0)}</div>
                    <div>
                      <h3>{exp.company_name}</h3>
                      <span className="experience-role">
                        {exp.role} · Drive Year {exp.year}
                      </span>
                    </div>
                  </div>

                  <div className="experience-verification">
                    {exp.submission_status === "APPROVED" ? (
                      <span className="verify-badge verified">
                        <CheckCircle2 size={13} /> Approved
                      </span>
                    ) : (
                      <span className={`verify-badge ${statusLower}`}>
                        <Clock size={13} /> {exp.submission_status} {exp.is_mine ? "(Your Submission)" : ""}
                      </span>
                    )}
                  </div>
                </div>

                <div className="experience-round-tag">
                  <strong>Round:</strong> {exp.round_name || "General Recruitment Round"}
                </div>

                <div className="experience-body">
                  <p>{exp.experience_text}</p>
                </div>

                <div className="experience-footer">
                  <div className="experience-author">
                    <GraduationCap size={15} />
                    <span>
                      Contributed by {exp.student_name || "Campus Alumni"} (
                      {exp.student_branch || "RVCE"} · Class of {exp.graduation_year || 2025})
                    </span>
                  </div>

                  {exp.experience_date && (
                    <div className="experience-date">
                      <Calendar size={14} />
                      <span>{exp.experience_date}</span>
                    </div>
                  )}
                </div>
              </article>
            );
          })}

          {filtered.length === 0 && (
            <div className="panel empty-state" style={{ textAlign: "center" }}>
              No approved student or alumni testimonies found yet.
            </div>
          )}
        </div>
      )}
    </section>
  );
}

export default Experiences;
