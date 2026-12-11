import "./style.css";
import { track } from "./analytics.js";
import * as api from "./api.js";
import { initAuth, signIn, signOut } from "./auth.js";

const STATUSES = ["applied", "interview", "offer", "rejected", "withdrawn"];
const LABEL = {
  applied: "Applied",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
};
const ATS_PASS = 70;
const MAX_CV_BYTES = 5 * 1024 * 1024;

const state = { account: null, apps: [], filter: "all", loading: false };
const root = document.getElementById("app");

// ---------------------------------------------------------------------------
// Tiny DOM helper: h("div", { class: "x", onclick: fn }, child, "text")
// Text is always set as text, never as HTML.
// ---------------------------------------------------------------------------
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === false || value == null) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

function toast(message, kind = "error") {
  const el = h("div", { class: `toast toast-${kind}`, role: "status" }, message);
  document.body.append(el);
  setTimeout(() => el.remove(), 4500);
}

// Today in the user's own time zone as YYYY-MM-DD (toISOString would give the UTC day).
function localToday(now = new Date()) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

function formatDate(iso) {
  if (!iso) return "";
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function cvBadge(cv) {
  if (!cv) return h("span", { class: "badge badge-muted" }, "No CV");
  if (cv.status === "pending") return h("span", { class: "badge badge-pending" }, "Checking…");
  if (cv.status === "rejected") return h("span", { class: "badge badge-bad" }, "Invalid file");
  const good = cv.status === "passed";
  return h(
    "span",
    { class: `badge ${good ? "badge-good" : "badge-warn"}` },
    `ATS ${cv.atsScore}`,
  );
}

// ---------------------------------------------------------------------------
// Screens
// ---------------------------------------------------------------------------
function renderSignIn() {
  root.replaceChildren(
    h(
      "main",
      { class: "signin" },
      h("div", { class: "logo" }, "✓"),
      h("h1", {}, "ApplyTrack"),
      h(
        "p",
        { class: "muted" },
        "Keep track of your internship and job applications, and check whether your CV is ATS-friendly.",
      ),
      h(
        "button",
        {
          class: "btn btn-primary btn-lg",
          onclick: async () => {
            try {
              state.account = await signIn();
              await loadApps();
            } catch (err) {
              if (err?.errorCode !== "user_cancelled") toast(`Sign-in failed: ${err.message}`);
            }
          },
        },
        "Sign in with Microsoft",
      ),
    ),
  );
}

function renderApp() {
  const visible = state.apps.filter((a) => state.filter === "all" || a.status === state.filter);
  const counts = Object.fromEntries(
    STATUSES.map((s) => [s, state.apps.filter((a) => a.status === s).length]),
  );

  const header = h(
    "header",
    { class: "topbar" },
    h("div", { class: "brand" }, h("span", { class: "logo logo-sm" }, "✓"), "ApplyTrack"),
    h(
      "div",
      { class: "user" },
      h("span", { class: "muted" }, state.account?.name || state.account?.username),
      h("button", { class: "btn btn-ghost", onclick: () => signOut() }, "Sign out"),
    ),
  );

  const filterSelect = h(
    "select",
    {
      "aria-label": "Filter by status",
      onchange: (e) => {
        state.filter = e.target.value;
        renderApp();
      },
    },
    h("option", { value: "all" }, `All (${state.apps.length})`),
    STATUSES.map((s) =>
      h("option", { value: s, selected: state.filter === s }, `${LABEL[s]} (${counts[s]})`),
    ),
  );

  const toolbar = h(
    "div",
    { class: "toolbar" },
    h("h2", {}, "My applications"),
    h(
      "div",
      { class: "toolbar-actions" },
      filterSelect,
      h("button", { class: "btn btn-primary", onclick: () => openForm() }, "+ New application"),
    ),
  );

  let body;
  if (state.loading) {
    body = h("p", { class: "empty" }, "Loading…");
  } else if (visible.length === 0) {
    body = h(
      "p",
      { class: "empty" },
      state.apps.length ? "No applications with this status." : "No applications yet. Add your first one.",
    );
  } else {
    body = h(
      "table",
      { class: "apps" },
      h(
        "thead",
        {},
        h("tr", {}, ["Company", "Position", "Status", "Applied", "CV"].map((t) => h("th", {}, t))),
      ),
      h(
        "tbody",
        {},
        visible.map((app) =>
          h(
            "tr",
            { tabindex: 0, onclick: () => openDetail(app.applicationId),
              onkeydown: (e) => e.key === "Enter" && openDetail(app.applicationId) },
            h("td", { class: "strong" }, app.company),
            h("td", {}, app.position),
            h("td", {}, h("span", { class: `pill pill-${app.status}` }, LABEL[app.status])),
            h("td", { class: "muted" }, formatDate(app.appliedDate)),
            h("td", {}, cvBadge(app.cv)),
          ),
        ),
      ),
    );
  }

  root.replaceChildren(header, h("main", { class: "content" }, toolbar, body));
}

async function loadApps() {
  state.loading = true;
  renderApp();
  try {
    state.apps = await api.listApplications();
  } catch (err) {
    toast(`Could not load applications: ${err.message}`);
  } finally {
    state.loading = false;
    renderApp();
  }
}

function replaceApp(updated) {
  const i = state.apps.findIndex((a) => a.applicationId === updated.applicationId);
  if (i >= 0) state.apps[i] = updated;
  else state.apps.unshift(updated);
}

// ---------------------------------------------------------------------------
// Dialogs
// ---------------------------------------------------------------------------
function showDialog(content) {
  document.querySelector("dialog")?.remove();
  const dialog = h("dialog", { class: "dialog" }, content);
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  return dialog;
}

function openForm(app = null) {
  const today = localToday();
  const field = (name, label, input) =>
    h("label", { class: "field" }, h("span", {}, label), input, h("small", { class: "error", "data-for": name }));

  const form = h(
    "form",
    { class: "form", novalidate: true },
    h("h3", {}, app ? "Edit application" : "New application"),
    field("company", "Company", h("input", { name: "company", maxlength: 100, required: true, value: app?.company ?? "" })),
    field("position", "Position", h("input", { name: "position", maxlength: 100, required: true, value: app?.position ?? "" })),
    h(
      "div",
      { class: "row" },
      field(
        "status",
        "Status",
        h("select", { name: "status" },
          STATUSES.map((s) => h("option", { value: s, selected: (app?.status ?? "applied") === s }, LABEL[s]))),
      ),
      field("appliedDate", "Applied on", h("input", { name: "appliedDate", type: "date", required: true, value: app?.appliedDate ?? today })),
    ),
    field("notes", "Notes", h("textarea", { name: "notes", rows: 3, maxlength: 2000 }, app?.notes ?? "")),
    h(
      "div",
      { class: "actions" },
      h("button", { type: "button", class: "btn btn-ghost", onclick: () => dialog.close() }, "Cancel"),
      h("button", { type: "submit", class: "btn btn-primary" }, app ? "Save" : "Add application"),
    ),
  );

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    form.querySelectorAll(".error").forEach((el) => (el.textContent = ""));
    const submit = form.querySelector("[type=submit]");
    submit.disabled = true;
    try {
      const saved = app
        ? await api.updateApplication(app.applicationId, data)
        : await api.createApplication(data);
      if (!app) track("add_application", { status: saved.status });
      replaceApp(saved);
      dialog.close();
      renderApp();
      if (app) openDetail(saved.applicationId);
    } catch (err) {
      for (const [name, msg] of Object.entries(err.fields || {})) {
        const el = form.querySelector(`[data-for="${name}"]`);
        if (el) el.textContent = msg;
      }
      if (!Object.keys(err.fields || {}).length) toast(err.message);
    } finally {
      submit.disabled = false;
    }
  });

  const dialog = showDialog(form);
}

function atsCard(cv) {
  if (!cv) return h("p", { class: "muted" }, "No CV uploaded yet. Upload a PDF to get an ATS check.");
  if (cv.status === "pending") {
    return h("div", { class: "ats ats-pending" }, h("div", { class: "spinner" }), "Checking your CV…");
  }
  if (cv.status === "rejected") {
    return h("div", { class: "ats ats-bad" }, h("strong", {}, "The file was rejected. "), (cv.issues || []).join(" "));
  }
  const good = cv.atsScore >= ATS_PASS;
  return h(
    "div",
    { class: `ats ${good ? "ats-good" : "ats-warn"}` },
    h(
      "div",
      { class: "ats-head" },
      h("div", { class: "score" }, h("span", {}, cv.atsScore), h("small", {}, "/100")),
      h(
        "div",
        {},
        h("strong", {}, good ? "Looks ATS-friendly" : "ATS software may have trouble reading this CV"),
        h("div", { class: "muted small" }, `File: ${cv.originalName || "cv.pdf"}`),
      ),
    ),
    cv.issues?.length
      ? h("ul", { class: "issues" }, cv.issues.map((i) => h("li", {}, i)))
      : h("p", { class: "small" }, "No issues found."),
    h("p", { class: "muted small" }, "Rule-based check, not the result of a real ATS."),
  );
}

async function openDetail(id) {
  const app = state.apps.find((a) => a.applicationId === id);
  if (!app) return;

  const fileInput = h("input", { type: "file", accept: "application/pdf,.pdf", hidden: true });
  const uploadBtn = h(
    "button",
    { class: "btn btn-secondary", onclick: () => fileInput.click() },
    app.cv ? "Replace CV" : "Upload CV (PDF)",
  );

  fileInput.addEventListener("change", async () => {
    const file = fileInput.files[0];
    if (!file) return;
    if (file.size > MAX_CV_BYTES) return toast("The CV must be at most 5 MB.");
    if (file.type && file.type !== "application/pdf") return toast("Please choose a PDF file.");
    uploadBtn.disabled = true;
    uploadBtn.textContent = "Uploading…";
    try {
      const updated = await api.uploadCv(id, file);
      track("upload_cv", { file_size_kb: Math.round(file.size / 1024) });
      replaceApp(updated);
      renderApp();
      openDetail(id);
      pollCv(id);
    } catch (err) {
      toast(err.message);
      uploadBtn.disabled = false;
      uploadBtn.textContent = "Upload CV (PDF)";
    }
  });

  const content = h(
    "div",
    { class: "detail" },
    h(
      "div",
      { class: "detail-head" },
      h("div", {}, h("h3", {}, app.company), h("p", { class: "muted" }, app.position)),
      h("span", { class: `pill pill-${app.status}` }, LABEL[app.status]),
    ),
    h("dl", {}, h("dt", {}, "Applied on"), h("dd", {}, formatDate(app.appliedDate)),
      app.notes ? [h("dt", {}, "Notes"), h("dd", { class: "notes" }, app.notes)] : null),
    h("h4", {}, "CV and ATS check"),
    atsCard(app.cv),
    h(
      "div",
      { class: "actions actions-split" },
      h(
        "div",
        {},
        uploadBtn,
        fileInput,
        app.cv && app.cv.status !== "rejected" && app.cv.status !== "pending"
          ? h("button", { class: "btn btn-ghost", onclick: () => downloadCv(id) }, "Download")
          : null,
      ),
      h(
        "div",
        {},
        h("button", { class: "btn btn-danger-ghost", onclick: () => removeApp(app) }, "Delete"),
        h("button", { class: "btn btn-ghost", onclick: () => openForm(app) }, "Edit"),
        h("button", { class: "btn btn-primary", onclick: () => document.querySelector("dialog")?.close() }, "Close"),
      ),
    ),
  );
  showDialog(content);
}

async function pollCv(id) {
  for (let attempt = 0; attempt < 25; attempt++) {
    await new Promise((r) => setTimeout(r, 1500));
    try {
      const fresh = await api.getApplication(id);
      if (fresh.cv?.status !== "pending") {
        replaceApp(fresh);
        renderApp();
        if (fresh.cv?.atsScore != null) {
          track("ats_result", { ats_score: fresh.cv.atsScore, ats_status: fresh.cv.status });
        }
        if (document.querySelector("dialog .detail")) openDetail(id);
        return;
      }
    } catch {
      /* keep trying */
    }
  }
  toast("The ATS check is taking longer than usual. Refresh in a moment.", "info");
}

async function downloadCv(id) {
  try {
    const { url } = await api.getCvLink(id);
    window.open(url, "_blank", "noopener");
  } catch (err) {
    toast(err.message);
  }
}

async function removeApp(app) {
  if (!confirm(`Delete the application to ${app.company}? Its CV is deleted as well.`)) return;
  try {
    await api.deleteApplication(app.applicationId);
    state.apps = state.apps.filter((a) => a.applicationId !== app.applicationId);
    document.querySelector("dialog")?.close();
    renderApp();
  } catch (err) {
    toast(err.message);
  }
}

// ---------------------------------------------------------------------------
// Start
// ---------------------------------------------------------------------------
(async () => {
  try {
    state.account = await initAuth();
  } catch (err) {
    toast(`Sign-in is not available: ${err.message}`);
  }
  if (state.account) await loadApps();
  else renderSignIn();
})();
