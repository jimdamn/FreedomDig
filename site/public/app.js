// Form handling and Turnstile widgets. No third-party code besides Cloudflare Turnstile.
"use strict";

const widgets = new Map(); // form element -> Turnstile widget id

window.onTurnstileLoad = async function () {
  let siteKey;
  try {
    siteKey = (await (await fetch("/api/config")).json()).turnstileSiteKey;
  } catch {
    return;
  }
  document.querySelectorAll("form .turnstile").forEach((el) => {
    const id = window.turnstile.render(el, { sitekey: siteKey, action: el.dataset.action });
    widgets.set(el.closest("form"), id);
  });
};

function setStatus(form, msg, ok) {
  const s = form.querySelector(".status");
  s.textContent = msg;
  s.className = "status " + (ok ? "ok" : "err");
}

async function submit(form, url, payload) {
  const button = form.querySelector("button");
  const widgetId = widgets.get(form);
  const token = widgetId !== undefined ? window.turnstile.getResponse(widgetId) : "";
  if (!token) return setStatus(form, "Please complete the verification check.", false);
  button.disabled = true;
  try {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...payload, turnstile: token }),
    });
    const out = await resp.json().catch(() => ({}));
    if (resp.ok) {
      setStatus(form, out.message || "Thanks!", true);
      form.reset();
      return true;
    }
    setStatus(form, out.error || "Something went wrong. Please try again.", false);
  } catch {
    setStatus(form, "Network error. Please try again.", false);
  } finally {
    button.disabled = false;
    if (widgetId !== undefined) window.turnstile.reset(widgetId);
  }
  return false;
}

async function loadCount() {
  const el = document.getElementById("sig-count");
  try {
    const { count } = await (await fetch("/api/petition/count")).json();
    el.textContent = `${Number(count).toLocaleString("en-US")} ${count === 1 ? "signature" : "signatures"} so far.`;
  } catch {
    el.textContent = "";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const sub = document.getElementById("subscribe-form");
  sub.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = sub.elements;
    if (!f.email.checkValidity()) return setStatus(sub, "Enter a valid email address.", false);
    if (!f.consent.checked) return setStatus(sub, "Please confirm you want to receive updates.", false);
    submit(sub, "/api/subscribe", { email: f.email.value, consent: true });
  });

  const sig = document.getElementById("sign-form");
  sig.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = sig.elements;
    if (!sig.checkValidity()) return setStatus(sig, "Please fill in every field.", false);
    const ok = await submit(sig, "/api/sign", {
      email: f.email.value,
      first_initial: f.first_initial.value,
      last_name: f.last_name.value,
      city: f.city.value,
      state: f.state.value,
      updates: f.updates.checked,
    });
    if (ok) loadCount();
  });

  loadCount();
});
