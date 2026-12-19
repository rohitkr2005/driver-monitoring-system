(function () {
  // FAQ accordion
  document.querySelectorAll(".faq-q").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = btn.closest(".faq-item");
      const isOpen = item.classList.toggle("open");
      const icon = btn.querySelector("span");
      if (icon) icon.textContent = isOpen ? "−" : "+";
    });
  });

  // Contact form
  const form = document.getElementById("contactForm");
  if (!form) return;

  const errorBox = document.getElementById("contactError");
  const successBox = document.getElementById("contactSuccess");
  const submitBtn = document.getElementById("contactSubmit");

  function show(el, msg) {
    el.textContent = msg;
    el.classList.remove("hidden");
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBox.classList.add("hidden");
    successBox.classList.add("hidden");

    const name = document.getElementById("contactName").value.trim();
    const email = document.getElementById("contactEmail").value.trim();
    const subject = document.getElementById("contactSubject").value.trim();
    const message = document.getElementById("contactMessage").value.trim();

    if (name.length < 2) return show(errorBox, "Please enter your name.");
    if (!email.includes("@")) return show(errorBox, "Please enter a valid email address.");
    if (subject.length < 3) return show(errorBox, "Please enter a short subject.");
    if (message.length < 10) return show(errorBox, "Message must be at least 10 characters long.");

    submitBtn.disabled = true;
    submitBtn.textContent = "Sending...";

    try {
      const res = await fetch("/api/contact", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, email, subject, message }),
      });

      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        show(errorBox, data.detail || "Could not send message. Please try again.");
        return;
      }

      form.reset();
      show(successBox, "Thank you! Your message has been received and saved to our support inbox.");
      if (window.sdvToast) window.sdvToast("Message sent successfully!", "success");
    } catch {
      show(errorBox, "Network error while sending your message. Please try again.");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Send Message";
    }
  });
})();
