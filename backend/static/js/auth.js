(function () {
  function showBox(id, message) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = message;
    el.classList.remove("hidden");
  }

  function hideBox(id) {
    const el = document.getElementById(id);
    if (el) el.classList.add("hidden");
  }

  async function parseApiError(res, fallback) {
    try {
      const data = await res.json();
      if (typeof data.detail === "string") return data.detail;
      if (Array.isArray(data.detail) && data.detail.length > 0) {
        return data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
      }
      return data.message || fallback;
    } catch {
      return `${fallback} (HTTP ${res.status})`;
    }
  }

  // Toggle password visibility
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = document.getElementById(btn.dataset.togglePassword);
      if (!target) return;
      const isPwd = target.type === "password";
      target.type = isPwd ? "text" : "password";
      btn.setAttribute("aria-label", isPwd ? "Hide password" : "Show password");
    });
  });

  // Live password strength meter on signup
  const pwdInput = document.getElementById("signupPassword");
  const fill = document.getElementById("strengthFill");
  const label = document.getElementById("strengthLabel");
  if (pwdInput && fill && label) {
    pwdInput.addEventListener("input", () => {
      const v = pwdInput.value;
      let score = 0;
      if (v.length >= 6) score++;
      if (v.length >= 10) score++;
      if (/[0-9]/.test(v)) score++;
      if (/[^a-zA-Z0-9]/.test(v) || (/[a-z]/.test(v) && /[A-Z]/.test(v))) score++;

      const widths = ["0%", "25%", "50%", "75%", "100%"];
      const colors = ["transparent", "#f43f5e", "#f59e0b", "#22d3ee", "#10b981"];
      const texts = [
        "Use 6+ characters with letters and numbers.",
        "Weak — add more characters or numbers.",
        "Fair — try adding uppercase or symbols.",
        "Good password strength.",
        "Strong password!",
      ];
      fill.style.width = widths[score];
      fill.style.background = colors[score];
      label.textContent = texts[score];
    });
  }

  // Login form handler
  const loginForm = document.getElementById("loginForm");
  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      hideBox("authError");
      hideBox("authSuccess");

      const username = document.getElementById("loginUsername").value.trim();
      const password = document.getElementById("loginPassword").value;
      const submitBtn = document.getElementById("loginSubmit");

      if (!username || !password) {
        showBox("authError", "Please enter both your username/email and password.");
        return;
      }

      submitBtn.disabled = true;
      submitBtn.textContent = "Signing in...";

      try {
        const res = await fetch("/api/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ username, password }),
        });

        if (!res.ok) {
          showBox("authError", await parseApiError(res, "Unable to sign in"));
          return;
        }

        showBox("authSuccess", "Signed in successfully! Redirecting to dashboard...");
        const nextUrl = loginForm.dataset.next || "/dashboard";
        window.location.href = nextUrl.startsWith("/") ? nextUrl : "/dashboard";
      } catch {
        showBox("authError", "Network error: could not reach the SafeDriveVisionAI server.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Sign In to Dashboard";
      }
    });
  }

  // Signup form handler
  const signupForm = document.getElementById("signupForm");
  if (signupForm) {
    signupForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      hideBox("authError");
      hideBox("authSuccess");

      const fullName = document.getElementById("signupFullName").value.trim();
      const username = document.getElementById("signupUsername").value.trim();
      const email = document.getElementById("signupEmail").value.trim();
      const password = document.getElementById("signupPassword").value;
      const confirm = document.getElementById("signupConfirm").value;
      const agree = document.getElementById("agreePrivacy").checked;
      const submitBtn = document.getElementById("signupSubmit");

      if (username.length < 3) {
        showBox("authError", "Username must be at least 3 characters long.");
        return;
      }
      if (password.length < 6) {
        showBox("authError", "Password must be at least 6 characters long.");
        return;
      }
      if (password !== confirm) {
        showBox("authError", "Passwords do not match. Please check and try again.");
        return;
      }
      if (!agree) {
        showBox("authError", "Please accept the Privacy Policy to create an account.");
        return;
      }

      submitBtn.disabled = true;
      submitBtn.textContent = "Creating account...";

      try {
        const res = await fetch("/api/signup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({
            username,
            password,
            email: email || null,
            full_name: fullName || null,
          }),
        });

        if (!res.ok) {
          showBox("authError", await parseApiError(res, "Signup failed"));
          return;
        }

        showBox("authSuccess", "Account created! Opening your SafeDriveVisionAI dashboard...");
        window.location.href = "/dashboard";
      } catch {
        showBox("authError", "Network error: could not reach the SafeDriveVisionAI server.");
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Create Account & Open Dashboard";
      }
    });
  }
})();
