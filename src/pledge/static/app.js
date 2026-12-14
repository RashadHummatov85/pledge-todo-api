// pledge web client. Plain JS, no build step. All user text goes through
// textContent (never innerHTML), and the CSP blocks inline scripts.
"use strict";

const KEY_STORE = "pledge.key";
const NAME_STORE = "pledge.name";
const WEEKS = 7;

const $ = (id) => document.getElementById(id);
const state = { key: localStorage.getItem(KEY_STORE), name: localStorage.getItem(NAME_STORE), tasks: [], filter: "open", due: "" };

const PITCH = {
  welcome: ["keep your word<br>to yourself", "a to-do list that remembers the days you showed up."],
  key: ["one key,<br>only yours", "no passwords. your key is the only way in, so keep it close."],
  home: ["show up,<br>then show up again", "every green square is a day you kept a promise."],
  new: ["small promise,<br>kept daily", "pick something you can actually do. then do it."],
  pledged: ["commit<br>to the change", "said out loud, it is harder to skip."],
  menu: ["your key,<br>your pledges", "nobody else can see or change what you commit to."],
};

// ---------- api ----------

class ApiError extends Error {
  constructor(status, body) {
    super(body?.error?.message || `HTTP ${status}`);
    this.status = status;
    this.code = body?.error?.code;
  }
}

async function api(method, path, body) {
  const headers = { Accept: "application/json" };
  if (state.key) headers["X-API-Key"] = state.key;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(`/v1${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    setSync(false);
    throw new ApiError(0, { error: { message: "can't reach the server" } });
  }
  setSync(true);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && state.key) signOut();
    throw new ApiError(res.status, data);
  }
  return data;
}

async function loadAllTasks() {
  const all = [];
  for (let offset = 0; ; offset += 100) {
    const page = await api("GET", `/tasks?limit=100&offset=${offset}`);
    all.push(...page.items);
    if (all.length >= page.total || page.items.length === 0) return all;
  }
}

// ---------- dates ----------

const DAY = 86400000;
const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const midnight = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const fromIso = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const WEEKDAY = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];
const MONTH = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

function dueFor(choice) {
  const today = midnight(new Date());
  if (choice === "today") return iso(today);
  if (choice === "tomorrow") return iso(new Date(+today + DAY));
  if (choice === "sunday") return iso(new Date(+today + ((7 - today.getDay()) % 7) * DAY));
  return choice || null;
}

function dueLabel(task) {
  if (task.state === "done" && task.completed_at) {
    const d = new Date(task.completed_at);
    return `kept ${WEEKDAY[d.getDay()]} ${d.getDate()} ${MONTH[d.getMonth()]}`;
  }
  if (task.state === "dropped") return "let go — that's honest too";
  const prefix = task.state === "doing" ? "in progress · " : "";
  if (!task.due_date) return `${prefix}someday`;
  const diff = Math.round((fromIso(task.due_date) - midnight(new Date())) / DAY);
  if (diff < 0) return `${prefix}${-diff}d late`;
  if (diff === 0) return `${prefix}today`;
  if (diff === 1) return `${prefix}tomorrow`;
  const d = fromIso(task.due_date);
  if (diff < 7) return `${prefix}by ${WEEKDAY[d.getDay()]}`;
  return `${prefix}by ${d.getDate()} ${MONTH[d.getMonth()]}`;
}

function vowWhen(due) {
  if (!due) return "whenever I can";
  const diff = Math.round((fromIso(due) - midnight(new Date())) / DAY);
  if (diff <= 0) return "today";
  if (diff === 1) return "tomorrow";
  const d = fromIso(due);
  const names = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];
  return diff < 7 ? `by ${names[d.getDay()]}` : `by ${d.getDate()} ${MONTH[d.getMonth()]}`;
}

// ---------- views ----------

let current = null;
function show(view) {
  for (const el of document.querySelectorAll(".view")) el.hidden = el.id !== `view-${view}`;
  if (current !== view) {
    const [title, sub] = PITCH[view];
    const h1 = $("pitch-title");
    h1.classList.add("swap");
    setTimeout(() => { h1.innerHTML = title; $("pitch-sub").textContent = sub; h1.classList.remove("swap"); }, 180);
  }
  current = view;
}

function setSync(ok) {
  $("sync-dot").classList.toggle("on", ok);
  $("sync-label").textContent = ok ? "synced" : "offline";
}

function tickClock() {
  const d = new Date();
  $("clock").textContent = `${d.getHours()}:${pad(d.getMinutes())}`;
}

// ---------- grid ----------

function renderGrid(bump = false) {
  const grid = $("grid");
  grid.replaceChildren();
  const counts = new Map();
  for (const t of state.tasks) {
    if (t.state === "done" && t.completed_at) {
      const k = iso(new Date(t.completed_at));
      counts.set(k, (counts.get(k) || 0) + 1);
    }
  }
  const today = midnight(new Date());
  // Rows are weeks starting on Monday; the last row holds this week.
  const mondayOffset = (today.getDay() + 6) % 7;
  const start = new Date(+today - (mondayOffset + 7 * (WEEKS - 1)) * DAY);
  for (let i = 0; i < WEEKS * 7; i++) {
    const day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
    const cell = document.createElement("div");
    cell.className = "cell";
    cell.style.animationDelay = `${i * 9}ms`;
    const n = counts.get(iso(day)) || 0;
    if (day > today) cell.classList.add("future");
    else if (n) cell.classList.add(n >= 3 ? "l3" : n === 2 ? "l2" : "l1");
    if (+day === +today) {
      cell.classList.add("today");
      if (bump) cell.classList.add("bump");
    }
    cell.title = `${n} kept · ${WEEKDAY[day.getDay()]} ${day.getDate()} ${MONTH[day.getMonth()]}`;
    grid.append(cell);
  }

  const kept = state.tasks.filter((t) => t.state === "done").length;
  const dropped = state.tasks.filter((t) => t.state === "dropped").length;
  const open = state.tasks.length - kept - dropped;
  const ledger = $("ledger");
  ledger.replaceChildren();
  for (const [n, label] of [[open, " open"], [kept, " kept"], [dropped, " let go"]]) {
    if (ledger.childNodes.length) ledger.append(" · ");
    const b = document.createElement("b");
    b.textContent = n;
    ledger.append(b, label);
  }
}

// ---------- tasks ----------

const NEXT = { todo: "doing", doing: "done", done: "todo" };

function renderTasks() {
  const list = $("tasks");
  list.replaceChildren();
  const visible = state.tasks.filter((t) =>
    state.filter === "open" ? t.state === "todo" || t.state === "doing" : t.state === state.filter);
  if (state.filter === "done") visible.sort((a, b) => (b.completed_at || "").localeCompare(a.completed_at || ""));

  const tpl = $("task-row");
  visible.forEach((task, i) => {
    const li = tpl.content.firstElementChild.cloneNode(true);
    li.dataset.state = task.state;
    li.style.animationDelay = `${Math.min(i, 10) * 25}ms`;
    li.querySelector(".task-title").textContent = task.title;
    if (task.notes) li.querySelector(".task-title").title = task.notes;
    const meta = li.querySelector(".task-meta");
    meta.textContent = dueLabel(task);
    meta.classList.toggle("late", task.overdue);

    const tick = li.querySelector(".tick");
    const nextState = NEXT[task.state];
    tick.setAttribute("aria-label", nextState ? `mark ${nextState}` : "let go");
    tick.disabled = !nextState;
    tick.addEventListener("click", () => move(task, nextState));

    li.querySelector('[data-act="drop"]').hidden = !(task.state === "todo" || task.state === "doing");
    li.querySelector('[data-act="reopen"]').hidden = task.state !== "dropped";
    li.querySelector('[data-act="drop"]').addEventListener("click", () => move(task, "dropped"));
    li.querySelector('[data-act="reopen"]').addEventListener("click", () => move(task, "todo"));
    li.querySelector('[data-act="delete"]').addEventListener("click", () => remove(task));
    list.append(li);
  });

  const empty = $("empty");
  empty.hidden = visible.length > 0;
  empty.textContent = {
    open: "nothing promised yet. tap + and commit to one small thing.",
    done: "no kept pledges yet. the first one is the hardest.",
    dropped: "nothing let go. good.",
  }[state.filter];
}

async function refresh() {
  try {
    state.tasks = await loadAllTasks();
    renderGrid();
    renderTasks();
  } catch (err) {
    if (err.status !== 401) $("empty").textContent = err.message;
  }
}

async function move(task, target) {
  try {
    const updated = await api("PATCH", `/tasks/${task.id}`, { state: target });
    state.tasks = state.tasks.map((t) => (t.id === updated.id ? updated : t));
    renderGrid(target === "done");
    renderTasks();
  } catch (err) {
    flash(err.message);
  }
}

async function remove(task) {
  if (!confirm(`Delete "${task.title}" for good?`)) return;
  try {
    await api("DELETE", `/tasks/${task.id}`);
    state.tasks = state.tasks.filter((t) => t.id !== task.id);
    renderGrid();
    renderTasks();
  } catch (err) {
    flash(err.message);
  }
}

function flash(message) {
  const empty = $("empty");
  empty.hidden = false;
  empty.textContent = message;
}

// ---------- auth ----------

function signIn(key, name) {
  state.key = key;
  state.name = name;
  localStorage.setItem(KEY_STORE, key);
  localStorage.setItem(NAME_STORE, name);
}

function signOut() {
  state.key = null;
  state.tasks = [];
  localStorage.removeItem(KEY_STORE);
  localStorage.removeItem(NAME_STORE);
  show("welcome");
}

async function copy(text, hintEl) {
  try {
    await navigator.clipboard.writeText(text);
    hintEl.textContent = "copied ✓";
  } catch {
    hintEl.textContent = "select the key and copy it manually";
  }
}

async function goHome() {
  show("home");
  await refresh();
}

// ---------- wiring ----------

function wire() {
  $("show-login").addEventListener("click", () => {
    $("form-login").hidden = false;
    $("form-register").hidden = true;
    $("show-login").hidden = true;
    $("login-key").focus();
  });

  $("form-register").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("reg-name").value.trim();
    if (!name) return ($("reg-error").textContent = "tell us what to call you");
    const btn = e.submitter; btn.disabled = true;
    try {
      const user = await api("POST", "/users", { name });
      signIn(user.api_key, user.name);
      $("key-reveal").textContent = user.api_key;
      show("key");
    } catch (err) {
      $("reg-error").textContent = err.message;
    } finally { btn.disabled = false; }
  });

  $("form-login").addEventListener("submit", async (e) => {
    e.preventDefault();
    const key = $("login-key").value.trim();
    if (!key) return;
    state.key = key;
    try {
      const me = await api("GET", "/users/me");
      signIn(key, me.name);
      goHome();
    } catch (err) {
      state.key = null;
      $("login-error").textContent = err.status === 401 ? "that key doesn't open anything" : err.message;
    }
  });

  $("key-reveal").addEventListener("click", () => copy(state.key, $("key-hint")));
  $("key-done").addEventListener("click", goHome);

  $("open-new").addEventListener("click", () => {
    $("form-new").reset();
    $("new-error").textContent = "";
    selectDue("");
    show("new");
    $("new-title").focus();
  });
  $("close-new").addEventListener("click", () => show("home"));

  for (const chip of $("due-chips").querySelectorAll("[data-due]")) {
    chip.addEventListener("click", () => selectDue(chip.dataset.due));
  }
  $("new-date").min = iso(midnight(new Date()));
  $("new-date").addEventListener("click", (e) => { try { e.target.showPicker(); } catch { /* older browsers */ } });
  $("new-date").addEventListener("change", (e) => { if (e.target.value) selectDue(e.target.value); });

  $("form-new").addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = $("new-title").value.trim();
    if (!title) return ($("new-error").textContent = "a pledge needs words");
    const body = { title, due_date: dueFor(state.due) };
    const notes = $("new-notes").value.trim();
    if (notes) body.notes = notes;
    const btn = e.submitter; btn.disabled = true;
    try {
      const task = await api("POST", "/tasks", body);
      state.tasks.push(task);
      $("vow-title").textContent = task.title;
      $("vow-when").textContent = vowWhen(task.due_date);
      state.filter = "open";
      syncFilterChips();
      show("pledged");
      clearTimeout(state.vowTimer);
      state.vowTimer = setTimeout(() => current === "pledged" && goHome(), 2600);
    } catch (err) {
      $("new-error").textContent = err.message;
    } finally { btn.disabled = false; }
  });
  $("close-pledged").addEventListener("click", goHome);

  for (const chip of $("filters").querySelectorAll("[data-filter]")) {
    chip.addEventListener("click", () => {
      state.filter = chip.dataset.filter;
      syncFilterChips();
      renderTasks();
    });
  }

  $("open-menu").addEventListener("click", () => {
    $("menu-name").textContent = state.name || "you";
    $("menu-key").textContent = `${state.key.slice(0, 8)}••••••••${state.key.slice(-4)}`;
    $("menu-hint").textContent = "tap to copy · send it as X-API-Key";
    show("menu");
  });
  $("menu-key").addEventListener("click", () => copy(state.key, $("menu-hint")));
  $("close-menu").addEventListener("click", () => show("home"));
  $("sign-out").addEventListener("click", signOut);
}

function selectDue(value) {
  state.due = value;
  const isDate = /^\d{4}-\d{2}-\d{2}$/.test(value);
  for (const chip of $("due-chips").querySelectorAll("[data-due]")) chip.classList.toggle("on", !isDate && chip.dataset.due === value);
  $("date-chip").classList.toggle("on", isDate);
  if (isDate) {
    const d = fromIso(value);
    $("date-chip-label").textContent = `${WEEKDAY[d.getDay()]} ${d.getDate()} ${MONTH[d.getMonth()]}`;
  } else {
    $("date-chip-label").textContent = "pick a day";
  }
}

function syncFilterChips() {
  for (const chip of $("filters").querySelectorAll("[data-filter]")) chip.classList.toggle("on", chip.dataset.filter === state.filter);
}

async function boot() {
  wire();
  tickClock();
  setInterval(tickClock, 15000);
  api("GET", "/health").catch(() => {});
  if (state.key) await goHome();
  else show("welcome");
}

boot();
