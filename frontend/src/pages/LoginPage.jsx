import { useState } from "react";
import {
  Lock,
  Mail,
  User,
  Building,
  Calendar,
  ArrowRight,
  LogIn,
  UserPlus,
} from "lucide-react";
import { loginUser, registerUser } from "../api";
import useDemoFlag from "../p2/useDemoFlag";

// Quick-fill chips fill the EMAIL only. Passwords are never written in the code (shared repo): they are in the
// root .env (SEED_ADMIN_PASSWORD, SEED_ALUMNI_PASSWORD, SEED_STUDENT_PASSWORD) and the user types them.
// Development accounts: sql/seed_merged.sql + backend/seed_users.py. Demo accounts: scripts/demo.py (DEMO_USERS).
const DEV_ACCOUNTS = [
  { label: "Admin", email: "admin1@recruittrack.test" },
  { label: "Alumni", email: "alumni1@recruittrack.test" },
  { label: "Student", email: "student1@recruittrack.test" },
];
const DEMO_ACCOUNTS = [
  { label: "Admin", email: "admin@recruittrack.test" },
  { label: "Alumni (Ananya)", email: "ananya@recruittrack.test" },
  { label: "Alumni (Divya)", email: "divya@recruittrack.test" },
  { label: "Student", email: "student@recruittrack.test" },
];

function LoginPage({ onAuthSuccess }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const quickAccounts = useDemoFlag() ? DEMO_ACCOUNTS : DEV_ACCOUNTS;

  const [name, setName] = useState("");
  const [branch, setBranch] = useState("Computer Science and Engineering");
  const [graduationYear, setGraduationYear] = useState("2025");
  const [studentType, setStudentType] = useState("ALUMNI");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleQuickFill = (acc) => {
    setMode("login");
    setError("");
    setEmail(acc.email);
    setPassword(""); // typed by the user
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (mode === "login") {
        const res = await loginUser(email, password);
        onAuthSuccess(res.token, res.user);
      } else {
        const res = await registerUser({
          name,
          email,
          password,
          branch,
          graduation_year: Number(graduationYear),
          student_type: studentType,
        });
        onAuthSuccess(res.token, res.user);
      }
    } catch (err) {
      setError(err.message || "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-viewport">
      <div className="login-container">
        {/* Left: Clean Static High-Res Visual Panel */}
        <div className="login-visual-pane">
          <div className="login-brand-hero">
            <h1 className="login-brand-title">RecruitTrack</h1>
          </div>

          <div className="login-hero-frame">
            <img src="/images/sign.png" alt="RecruitTrack Sign In" />
          </div>
        </div>

        {/* Right: Minimalistic Auth Form */}
        <div className="login-form-pane">
          <div className="login-form-card">
            <div className="login-brand-mini">
              <div className="login-brand-dot" />
              <span>RecruitTrack</span>
            </div>

            <div className="auth-tabs">
              <button
                type="button"
                className={`auth-tab ${mode === "login" ? "active" : ""}`}
                onClick={() => {
                  setMode("login");
                  setError("");
                }}
              >
                <LogIn size={15} /> Sign In
              </button>
              <button
                type="button"
                className={`auth-tab ${mode === "register" ? "active" : ""}`}
                onClick={() => {
                  setMode("register");
                  setError("");
                }}
              >
                <UserPlus size={15} /> Register
              </button>
            </div>

            <h2>{mode === "login" ? "Sign in" : "Create account"}</h2>

            {error && <div className="alert-banner error">{error}</div>}

            <form onSubmit={handleSubmit} className="auth-form">
              {mode === "register" && (
                <>
                  <label className="form-field">
                    <span>Full Name</span>
                    <div className="input-with-icon">
                      <User size={16} />
                      <input
                        type="text"
                        required
                        placeholder="Full name"
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                      />
                    </div>
                  </label>

                  <div className="form-row-2">
                    <label className="form-field">
                      <span>Role</span>
                      <select value={studentType} onChange={(e) => setStudentType(e.target.value)}>
                        <option value="ALUMNI">Alumni</option>
                        <option value="CURRENT">Student</option>
                      </select>
                    </label>
                    <label className="form-field">
                      <span>Batch Year</span>
                      <div className="input-with-icon">
                        <Calendar size={16} />
                        <input
                          type="number"
                          min="2015"
                          max="2030"
                          required
                          value={graduationYear}
                          onChange={(e) => setGraduationYear(e.target.value)}
                        />
                      </div>
                    </label>
                  </div>

                  <label className="form-field">
                    <span>Branch</span>
                    <div className="input-with-icon">
                      <Building size={16} />
                      <input
                        type="text"
                        required
                        value={branch}
                        onChange={(e) => setBranch(e.target.value)}
                      />
                    </div>
                  </label>
                </>
              )}

              <label className="form-field">
                <span>Email</span>
                <div className="input-with-icon">
                  <Mail size={16} />
                  <input
                    type="email"
                    required
                    placeholder="Enter email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
              </label>

              <label className="form-field">
                <span>Password</span>
                <div className="input-with-icon">
                  <Lock size={16} />
                  <input
                    type="password"
                    required
                    minLength={6}
                    placeholder="Enter password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </div>
              </label>

              <button type="submit" className="primary-button auth-submit" disabled={loading}>
                {loading ? "Signing in..." : mode === "login" ? "Sign In" : "Create Account"}
                <ArrowRight size={16} />
              </button>
            </form>

            {mode === "login" && (
              <div className="quick-fill-box">
                <div className="quick-fill-grid">
                  {quickAccounts.map((acc) => (
                    <button
                      type="button"
                      key={acc.email}
                      className={`quick-fill-chip ${email === acc.email ? "selected" : ""}`}
                      onClick={() => handleQuickFill(acc)}
                    >
                      {acc.label}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default LoginPage;
