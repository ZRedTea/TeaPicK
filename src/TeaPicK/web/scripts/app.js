import { callApi, onEvent } from "./api.js";
import { CHANGELOG } from "./changelog.js?v=2.4.0";
import { I18N } from "./i18n.js";

const state = {
  lang: localStorage.getItem("teapick.lang") || "zh-CN",
  theme: localStorage.getItem("teapick.theme") || "light",
  courses: [],
  logs: [],
  logFilter: "ALL",
  loggedIn: false,
  sessionValid: null,
  loginRunning: false,
  fetchingCourses: false,
  selectionRunning: false,
  scheduledAt: null,
  summary: { succeeded: 0, failed: 0 },
  about: null,
  lastSeenVersion: "",
  showWhatsNew: false,
  countdownTimer: null,
  editingCourseNo: null,
};

const MIN_INTERVAL = 0.5;
const MAX_INTERVAL = 60;
const INTERVAL_STEP = 0.5;

const $ = (id) => document.getElementById(id);

function sanitizeDecimalText(raw) {
  let cleaned = String(raw ?? "").replace(/[。，]/g, ".").replace(/[^0-9.]/g, "");
  const dotIdx = cleaned.indexOf(".");
  if (dotIdx !== -1) {
    cleaned = cleaned.slice(0, dotIdx + 1) + cleaned.slice(dotIdx + 1).replace(/\./g, "");
  }
  return cleaned;
}

function parseIntervalRaw(raw) {
  const cleaned = sanitizeDecimalText(raw);
  if (!cleaned || cleaned === ".") return null;
  const num = Number.parseFloat(cleaned);
  return Number.isFinite(num) ? num : null;
}

function formatInterval(val) {
  return String(Number(val.toFixed(2)));
}

function updateIntervalButtons() {
  const val = parseIntervalRaw($("intervalInput").value);
  const current = val === null ? MIN_INTERVAL : val;
  $("intervalDecBtn").disabled = current <= MIN_INTERVAL;
  $("intervalIncBtn").disabled = current >= MAX_INTERVAL;
}

function setIntervalValue(val) {
  const clamped = Math.min(MAX_INTERVAL, Math.max(MIN_INTERVAL, val));
  const formatted = formatInterval(clamped);
  $("intervalInput").value = formatted;
  localStorage.setItem("teapick.interval", formatted);
  updateIntervalButtons();
  return clamped;
}

function stepInterval(delta) {
  const cur = parseIntervalRaw($("intervalInput").value) ?? MIN_INTERVAL;
  const next = Math.round((cur + delta) * 100) / 100;
  setIntervalValue(next);
}

function getEffectiveInterval() {
  const parsed = parseIntervalRaw($("intervalInput").value);
  return setIntervalValue(parsed ?? MIN_INTERVAL);
}

function t(key) {
  return (I18N[state.lang] && I18N[state.lang][key]) || I18N["zh-CN"][key] || key;
}

function toast(msg, isError = false) {
  const el = document.createElement("div");
  el.className = `toast${isError ? " error" : ""}`;
  el.textContent = msg;
  $("toastContainer").appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

function applyTheme(theme) {
  state.theme = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", state.theme);
  localStorage.setItem("teapick.theme", state.theme);
  $("themeLightBtn").classList.toggle("active", state.theme === "light");
  $("themeDarkBtn").classList.toggle("active", state.theme === "dark");
  if (window.pywebview?.api?.window_set_theme) {
    callApi("window_set_theme", state.theme);
  }
}

let winAnimTimer = null;

function setWindowAnim(phase) {
  if (winAnimTimer !== null) {
    clearTimeout(winAnimTimer);
    winAnimTimer = null;
  }
  const root = document.documentElement;
  if (!phase || phase === "idle") {
    delete root.dataset.winAnim;
    return;
  }
  if (root.dataset.winAnim === phase) {
    delete root.dataset.winAnim;
    void root.offsetWidth;
  }
  root.dataset.winAnim = phase;
  if (phase === "max-pop" || phase === "restore-pop" || phase === "crt-on") {
    winAnimTimer = setTimeout(() => {
      if (root.dataset.winAnim === phase) {
        delete root.dataset.winAnim;
      }
      winAnimTimer = null;
    }, 260);
  }
}

function syncWindowMaximized(isMax) {
  const maxed = !!isMax;
  document.documentElement.dataset.maximized = String(maxed);
  const btn = $("winMaxBtn");
  if (btn) {
    const label = t(maxed ? "winRestore" : "winMaximize");
    btn.title = label;
    btn.setAttribute("aria-label", label);
  }
}

function switchThemeAnimated(theme, orbEl) {
  const next = theme === "dark" ? "dark" : "light";
  if (state.theme === next) return;

  const rect = orbEl?.getBoundingClientRect();
  const x = rect ? rect.left + rect.width / 2 : window.innerWidth / 2;
  const y = rect ? rect.top + rect.height / 2 : window.innerHeight / 2;
  const r0 = rect ? rect.width / 2 : 11;
  const endRadius = Math.hypot(
    Math.max(x, window.innerWidth - x),
    Math.max(y, window.innerHeight - y)
  );

  const rootStyle = document.documentElement.style;
  rootStyle.setProperty("--vt-x", `${x}px`);
  rootStyle.setProperty("--vt-y", `${y}px`);
  rootStyle.setProperty("--vt-r0", `${r0}px`);
  rootStyle.setProperty("--vt-r", `${endRadius}px`);

  if (typeof document.startViewTransition === "function") {
    document.startViewTransition(() => {
      applyTheme(next);
    });
    return;
  }

  const overlay = document.createElement("div");
  overlay.className = "theme-ripple-fallback";
  overlay.style.background =
    next === "dark"
      ? "linear-gradient(160deg, #0b1524 0%, #0f1c2e 55%, #0c1728 100%)"
      : "linear-gradient(160deg, #eef7fd 0%, #e4f2fc 52%, #edf6fc 100%)";
  document.body.appendChild(overlay);
  const anim = overlay.animate(
    {
      clipPath: [
        `circle(${r0}px at ${x}px ${y}px)`,
        `circle(${endRadius}px at ${x}px ${y}px)`,
      ],
    },
    { duration: 750, easing: "cubic-bezier(0.4, 0, 0.2, 1)" }
  );
  setTimeout(() => applyTheme(next), 320);
  anim.onfinish = () => {
    overlay
      .animate({ opacity: [1, 0] }, { duration: 180, easing: "ease-out" })
      .onfinish = () => overlay.remove();
  };
}

function applyLang(lang) {
  state.lang = lang === "en" ? "en" : "zh-CN";
  document.documentElement.lang = state.lang;
  localStorage.setItem("teapick.lang", state.lang);
  $("langZhBtn").classList.toggle("active", state.lang === "zh-CN");
  $("langEnBtn").classList.toggle("active", state.lang === "en");

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.dataset.i18n;
    el.textContent = t(key);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.dataset.i18nPlaceholder;
    el.placeholder = t(key);
  });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    const key = el.dataset.i18nTitle;
    const text = t(key);
    el.title = text;
    el.setAttribute("aria-label", text);
  });
  renderSessionPill();
  renderCourses();
  renderControls();
  renderDirs();
  renderChangelogList();
  renderWhatsNew();
  syncWindowMaximized(document.documentElement.dataset.maximized === "true");
  requestAnimationFrame(() => {
    syncNavIndicator(false);
    syncModalTabIndicator(false);
  });
}

function syncPillIndicator(indicatorEl, targetBtn, animate = true) {
  if (!indicatorEl || !targetBtn || targetBtn.offsetWidth === 0) return;
  const x = targetBtn.offsetLeft;
  const w = targetBtn.offsetWidth;
  if (!animate) {
    indicatorEl.classList.remove("animated");
    indicatorEl.style.transform = `translateX(${x}px)`;
    indicatorEl.style.width = `${w}px`;
    void indicatorEl.offsetWidth;
    requestAnimationFrame(() => indicatorEl.classList.add("animated"));
    return;
  }
  if (!indicatorEl.classList.contains("animated")) {
    indicatorEl.classList.add("animated");
  }
  indicatorEl.style.transform = `translateX(${x}px)`;
  indicatorEl.style.width = `${w}px`;
}

function syncNavIndicator(animate = true) {
  syncPillIndicator($("navIndicator"), document.querySelector(".nav-btn.active"), animate);
}

function syncModalTabIndicator(animate = true) {
  syncPillIndicator($("modalTabIndicator"), document.querySelector(".modal-tab-btn.active"), animate);
}

function switchPage(page) {
  const isWorkbench = page === "workbench";
  $("navWorkbench").classList.toggle("active", isWorkbench);
  $("navSettings").classList.toggle("active", !isWorkbench);
  $("pageWorkbench").classList.toggle("active", isWorkbench);
  $("pageSettings").classList.toggle("active", !isWorkbench);
  $("pageWorkbench").inert = !isWorkbench;
  $("pageSettings").inert = isWorkbench;
  $("pageWorkbench").setAttribute("aria-hidden", String(!isWorkbench));
  $("pageSettings").setAttribute("aria-hidden", String(isWorkbench));
  syncNavIndicator(true);
}

function renderSessionPill() {
  const pill = $("sessionPill");
  const text = $("sessionText");
  pill.classList.remove("valid", "invalid", "pending");

  if (state.loginRunning) {
    pill.classList.add("pending");
    text.textContent = t("sessionLoggingIn");
  } else if (state.loggedIn && state.sessionValid === false) {
    pill.classList.add("invalid");
    text.textContent = t("sessionInvalid");
  } else if (state.loggedIn) {
    pill.classList.add("valid");
    text.textContent = t("sessionValid");
  } else {
    text.textContent = t("sessionLoggedOut");
  }
}

function renderCourses() {
  const list = $("courseList");
  $("courseCount").textContent = String(state.courses.length);
  list.innerHTML = "";

  if (!state.courses.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = t("emptyCourses");
    list.appendChild(empty);
    return;
  }

  for (const c of state.courses) {
    const card = document.createElement("div");
    card.className = "course-card";
    card.dataset.status = c.status || "idle";
    card.dataset.courseNo = c.courseNo;

    const bar = document.createElement("div");
    bar.className = "status-bar";

    const body = document.createElement("div");
    body.className = "course-body";

    const top = document.createElement("div");
    top.className = "course-top";
    const name = document.createElement("span");
    name.className = "course-name";
    name.textContent = c.courseName || c.courseNo;
    name.title = c.courseName || c.courseNo;
    const idPill = document.createElement("span");
    idPill.className = `course-id-pill${c.courseId ? "" : " pending"}`;
    idPill.textContent = c.courseId ? `#${c.courseId}` : t("pendingId");
    top.append(name, idPill);

    const no = document.createElement("div");
    no.className = "course-no";
    no.textContent = c.courseNo;
    no.title = c.courseNo;

    const meta = document.createElement("div");
    meta.className = "course-meta";

    const leftMeta = document.createElement("div");
    leftMeta.style.display = "flex";
    leftMeta.style.alignItems = "center";
    leftMeta.style.gap = "6px";
    leftMeta.style.minWidth = "0";
    if (c.groupId) {
      const gTag = document.createElement("span");
      gTag.className = "group-tag";
      gTag.textContent = `G:${c.groupId}`;
      leftMeta.appendChild(gTag);
    }
    const detail = document.createElement("span");
    detail.className = "course-detail";
    detail.textContent = c.detail || "";
    detail.title = c.detail || "";
    leftMeta.appendChild(detail);

    const actions = document.createElement("div");
    actions.className = "course-actions";
    const editBtn = document.createElement("button");
    editBtn.className = "btn btn-icon";
    editBtn.type = "button";
    editBtn.textContent = t("editBtn");
    editBtn.addEventListener("click", () => openCourseModal(c));
    const delBtn = document.createElement("button");
    delBtn.className = "btn btn-icon btn-danger";
    delBtn.type = "button";
    delBtn.textContent = t("deleteBtn");
    let resetTimer = null;
    delBtn.addEventListener("click", async () => {
      if (delBtn.dataset.confirming !== "1") {
        delBtn.dataset.confirming = "1";
        delBtn.classList.add("confirming");
        delBtn.textContent = t("confirmDeleteBtn");
        resetTimer = setTimeout(() => {
          delBtn.dataset.confirming = "";
          delBtn.classList.remove("confirming");
          delBtn.textContent = t("deleteBtn");
        }, 2800);
        return;
      }
      if (resetTimer) clearTimeout(resetTimer);
      const res = await callApi("delete_course", c.courseNo);
      if (res.ok) {
        state.courses = res.courses;
        renderCourses();
      } else {
        toast(res.error || "delete failed", true);
      }
    });
    actions.append(editBtn, delBtn);

    meta.append(leftMeta, actions);
    body.append(top, no, meta);
    card.append(bar, body);
    list.appendChild(card);
  }
}

function renderControls() {
  const busy = state.selectionRunning || !!state.scheduledAt;
  const hasMatchedId = state.courses.some((c) => !!c.courseId);
  const scheduleMode = $("scheduleToggle").checked && !state.selectionRunning;

  $("loginBtn").disabled = state.loginRunning || state.selectionRunning;
  $("loginBtn").textContent = state.loginRunning ? t("loginRunningBtn") : t("loginBtn");

  $("fetchIdsBtn").disabled = state.fetchingCourses || state.selectionRunning || !state.loggedIn;
  $("fetchIdsBtn").textContent = state.fetchingCourses ? t("fetchingIdsBtn") : t("fetchIdsBtn");
  $("fetchIdsBtn").title = !state.loggedIn ? t("needLoginHint") : "";

  $("startBtn").textContent = scheduleMode ? t("scheduleStartBtn") : t("startBtn");
  if (scheduleMode) {
    $("startBtn").disabled = busy;
    $("startBtn").title = "";
  } else {
    $("startBtn").disabled = busy || !state.loggedIn || !hasMatchedId;
    $("startBtn").title = !state.loggedIn
      ? t("needLoginHint")
      : (!hasMatchedId ? t("needCourseIdHint") : "");
  }

  $("stopBtn").disabled = !busy;
  $("sumSucceeded").textContent = String(state.summary?.succeeded || 0);
  $("sumFailed").textContent = String(state.summary?.failed || 0);

  const showCountdown = !!state.scheduledAt;
  $("countdownPill").style.display = showCountdown ? "inline-flex" : "none";
  if (showCountdown) {
    $("scheduleToggle").checked = true;
    updateCountdown();
  }
  const scheduleChecked = $("scheduleToggle").checked;
  $("scheduleBar").classList.toggle("active", scheduleChecked);
  $("scheduleToggle").disabled = busy;
  $("scheduleTimeInput").disabled = !scheduleChecked || busy;
}

function updateCountdown() {
  if (!state.scheduledAt) return;
  const targetMs = new Date(state.scheduledAt).getTime();
  const diffSec = Math.max(0, Math.floor((targetMs - Date.now()) / 1000));
  const h = String(Math.floor(diffSec / 3600)).padStart(2, "0");
  const m = String(Math.floor((diffSec % 3600) / 60)).padStart(2, "0");
  const s = String(diffSec % 60).padStart(2, "0");
  $("countdownPill").textContent = `${h}:${m}:${s}`;
}

function matchesLogFilter(entry) {
  if (state.logFilter === "ALL") return true;
  if (state.logFilter === "COMPE") return entry.level === "COMPE";
  if (state.logFilter === "WARN") return entry.level === "WARN" || entry.level === "WARNING";
  if (state.logFilter === "ERROR") {
    return entry.level === "ERROR" || entry.level === "CRITI" || entry.level === "CRITICAL";
  }
  return true;
}

function appendLogLine(entry, scroll = true) {
  if (!matchesLogFilter(entry)) return;
  const consoleEl = $("logConsole");
  const wasNearBottom = consoleEl.scrollHeight - consoleEl.scrollTop - consoleEl.clientHeight <= 28;
  const line = document.createElement("div");
  line.className = "log-line";

  const timeText = (entry.timestamp || "").split(" ").pop() || entry.timestamp || "";
  const meta = document.createElement("span");
  meta.className = "log-meta";
  meta.textContent = `[${timeText}] ${entry.logger || "TeaPicK"} > `;

  const level = document.createElement("span");
  level.className = `log-level ${entry.level || "INFO"}`;
  level.textContent = String(entry.level || "INFO").padEnd(5, " ");

  const msg = document.createTextNode(` | ${entry.message || ""}`);
  line.append(meta, level, msg);
  consoleEl.appendChild(line);

  while (consoleEl.childElementCount > 400) {
    consoleEl.firstChild.remove();
  }
  if (scroll && wasNearBottom) {
    consoleEl.scrollTop = consoleEl.scrollHeight;
  }
}

function renderAllLogs() {
  const consoleEl = $("logConsole");
  consoleEl.innerHTML = "";
  for (const entry of state.logs) {
    appendLogLine(entry, false);
  }
  consoleEl.scrollTop = consoleEl.scrollHeight;
}

function renderDirs() {
  const container = $("dirsList");
  container.innerHTML = "";
  const paths = state.about?.paths || {};
  for (const [kind, fullPath] of Object.entries(paths)) {
    const row = document.createElement("div");
    row.className = "path-row";
    const info = document.createElement("div");
    info.style.minWidth = "0";
    info.style.display = "flex";
    info.style.flexDirection = "column";
    info.style.gap = "2px";
    const label = document.createElement("strong");
    const dirKey = `dir_${kind}`;
    label.textContent = I18N[state.lang]?.[dirKey] || kind;
    const pathEl = document.createElement("span");
    pathEl.className = "path-text";
    pathEl.textContent = fullPath;
    pathEl.title = fullPath;
    info.append(label, pathEl);

    const openBtn = document.createElement("button");
    openBtn.className = "btn btn-sm";
    openBtn.type = "button";
    openBtn.textContent = t("openDirBtn");
    openBtn.addEventListener("click", () => callApi("open_directory", kind));
    row.append(info, openBtn);
    container.appendChild(row);
  }
}

function renderAbout() {
  if (!state.about) return;
  $("versionPill").textContent = `${state.about.version} ${state.about.codename}`;
  $("aboutVersion").textContent = `v${state.about.version}`;
  $("aboutCodename").textContent = state.about.codename;
  $("aboutLicense").textContent = state.about.license;
  $("aboutPython").textContent = state.about.pythonVersion;
  const wv = state.about.webview2;
  $("aboutWebView2").textContent = wv?.version || (wv?.available ? "OK" : "Unavailable");
  renderDirs();
}

function switchModalTab(tab, animate = true) {
  const activeTab = ["manual", "batch", "pool"].includes(tab) ? tab : "manual";
  document.querySelectorAll(".modal-tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.modalTab === activeTab);
  });
  $("modalTabManual").classList.toggle("active", activeTab === "manual");
  $("modalTabBatch").classList.toggle("active", activeTab === "batch");
  $("modalTabPool").classList.toggle("active", activeTab === "pool");
  syncModalTabIndicator(animate);
}

function openCourseModal(course = null) {
  state.editingCourseNo = course ? course.courseNo : null;
  $("modalTitle").textContent = course ? t("modalEditTitle") : t("modalAddTitle");
  $("modalCourseName").value = course?.courseName || "";
  $("modalCourseNo").value = course?.courseNo || "";
  $("modalGroupId").value = course?.groupId || "";
  $("batchCoursesInput").value = "";
  $("poolSearchInput").value = "";
  $("poolResults").innerHTML = "";
  switchModalTab("manual", false);
  $("courseModal").classList.add("open");
  requestAnimationFrame(() => {
    syncModalTabIndicator(false);
    $("modalCourseName").focus();
  });
}

function closeCourseModal() {
  state.editingCourseNo = null;
  $("courseModal").classList.remove("open");
}

function localizedText(mapOrText) {
  if (typeof mapOrText === "string") return mapOrText;
  if (!mapOrText) return "";
  return mapOrText[state.lang] || mapOrText["zh-CN"] || mapOrText.en || "";
}

function createChangeTag(type) {
  const tag = document.createElement("span");
  const normalized = type === "fix" || type === "improve" ? type : "feat";
  tag.className = `change-tag ${normalized}`;
  const key = normalized === "fix" ? "tagFix" : normalized === "improve" ? "tagImprove" : "tagFeat";
  tag.textContent = t(key);
  return tag;
}

function renderChangelogList() {
  const container = $("changelogList");
  if (!container) return;
  container.innerHTML = "";
  const curVersion = state.about?.version || "";

  for (const entry of CHANGELOG) {
    const isCurrent = !!curVersion && entry.version === curVersion;
    const card = document.createElement("article");
    card.className = `changelog-card${isCurrent ? " current" : ""}`;

    const head = document.createElement("div");
    head.className = "changelog-head";
    const group = document.createElement("div");
    group.className = "changelog-ver-group";
    const ver = document.createElement("span");
    ver.className = "changelog-ver";
    ver.textContent = `v${entry.version}`;
    const code = document.createElement("span");
    code.className = "changelog-codename";
    code.textContent = entry.codename;
    group.append(ver, code);
    if (isCurrent) {
      const badge = document.createElement("span");
      badge.className = "changelog-current-badge";
      badge.textContent = t("changelogCurrent");
      group.appendChild(badge);
    }

    const date = document.createElement("span");
    date.className = "changelog-date";
    date.textContent = entry.date;
    head.append(group, date);

    const summary = document.createElement("div");
    summary.className = "changelog-summary";
    summary.textContent = localizedText(entry.title);

    const list = document.createElement("ul");
    list.className = "changelog-items";
    for (const ch of entry.changes || []) {
      const li = document.createElement("li");
      li.className = "changelog-item";
      const txt = document.createElement("span");
      txt.textContent = localizedText(ch.text);
      li.append(createChangeTag(ch.type), txt);
      list.appendChild(li);
    }

    card.append(head, summary, list);
    container.appendChild(card);
  }
}

function renderWhatsNew() {
  const container = $("whatsNewContent");
  if (!container) return;
  container.innerHTML = "";
  const curVersion = state.about?.version || CHANGELOG[0]?.version || "";
  const entry = CHANGELOG.find((e) => e.version === curVersion) || CHANGELOG[0];
  if (!entry) return;

  const hero = document.createElement("div");
  hero.className = "whats-new-hero";
  const icon = document.createElement("img");
  icon.src = "assets/icon.png";
  icon.alt = "TeaPicK";
  icon.className = "whats-new-icon";

  const heroText = document.createElement("div");
  heroText.className = "whats-new-hero-text";
  const heroVer = document.createElement("div");
  heroVer.className = "whats-new-hero-ver";
  heroVer.textContent = `TeaPicK v${entry.version} · ${entry.codename}`;
  const heroSub = document.createElement("div");
  heroSub.className = "whats-new-hero-sub";
  heroSub.textContent = state.lastSeenVersion
    ? t("whatsNewUpgradeFrom")
        .replace("{prev}", state.lastSeenVersion)
        .replace("{curr}", entry.version)
    : t("whatsNewFirstLaunch").replace("{curr}", entry.version);
  heroText.append(heroVer, heroSub);
  hero.append(icon, heroText);

  const card = document.createElement("div");
  card.className = "changelog-card current";
  const summary = document.createElement("div");
  summary.className = "changelog-summary";
  summary.textContent = localizedText(entry.title);
  const list = document.createElement("ul");
  list.className = "changelog-items";
  for (const ch of entry.changes || []) {
    const li = document.createElement("li");
    li.className = "changelog-item";
    const txt = document.createElement("span");
    txt.textContent = localizedText(ch.text);
    li.append(createChangeTag(ch.type), txt);
    list.appendChild(li);
  }
  card.append(summary, list);

  container.append(hero, card);
}

function openChangelogModal() {
  renderChangelogList();
  $("changelogModal")?.classList.add("open");
}

function closeChangelogModal() {
  $("changelogModal")?.classList.remove("open");
}

function openWhatsNewModal() {
  renderWhatsNew();
  $("whatsNewModal")?.classList.add("open");
}

async function closeWhatsNewModal(acknowledge = true) {
  $("whatsNewModal")?.classList.remove("open");
  if (acknowledge && state.showWhatsNew) {
    state.showWhatsNew = false;
    const curVersion = state.about?.version || "";
    const res = await callApi("acknowledge_version", curVersion);
    if (res?.ok) {
      state.lastSeenVersion = res.lastSeenVersion || curVersion;
    }
  }
}

async function runPoolSearch() {
  const kw = $("poolSearchInput").value.trim();
  const res = await callApi("search_course_pool", kw, 50);
  const box = $("poolResults");
  box.innerHTML = "";
  if (!res.ok) {
    toast(res.error || "search failed", true);
    return;
  }
  if (!res.poolLoaded) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = t("poolEmpty");
    box.appendChild(empty);
    return;
  }
  if (!res.items.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = t("poolNoMatch");
    box.appendChild(empty);
    return;
  }

  for (const item of res.items) {
    const row = document.createElement("div");
    row.className = "pool-item";

    const info = document.createElement("div");
    info.className = "pool-item-info";
    const name = document.createElement("div");
    name.className = "pool-item-name";
    name.textContent = item.name || item.no;
    const sub = document.createElement("div");
    sub.className = "pool-item-sub";
    sub.textContent = `${item.no} · ${item.teachers || "-"} · #${item.id}`;
    info.append(name, sub);

    const controls = document.createElement("div");
    controls.className = "pool-item-controls";
    let groupSelect = null;
    if (Array.isArray(item.schLessonGroups) && item.schLessonGroups.length > 0) {
      groupSelect = document.createElement("select");
      groupSelect.className = "select";
      groupSelect.style.height = "28px";
      groupSelect.style.width = "105px";
      groupSelect.style.fontSize = "11px";
      for (const g of item.schLessonGroups) {
        const opt = document.createElement("option");
        opt.value = String(g.id);
        opt.textContent = `#${g.indexNo ?? ""} (${g.id})`;
        groupSelect.appendChild(opt);
      }
      controls.appendChild(groupSelect);
    }

    const addBtn = document.createElement("button");
    addBtn.className = "btn btn-sm btn-primary";
    addBtn.type = "button";
    addBtn.textContent = t("joinBtn");
    addBtn.addEventListener("click", async () => {
      const gid = groupSelect ? groupSelect.value : null;
      const saved = await callApi("add_or_update_course", item.name, item.no, gid);
      if (saved.ok) {
        state.courses = saved.courses;
        renderCourses();
        toast(`+ ${item.name}`);
      } else {
        toast(saved.error || "save failed", true);
      }
    });
    controls.appendChild(addBtn);

    row.append(info, controls);
    box.appendChild(row);
  }
}

function triggerJelly(el, className = "jelly-bounce") {
  if (!el || el.disabled) return;
  el.classList.remove(className);
  void el.offsetWidth;
  el.classList.add(className);
  el.addEventListener("animationend", () => el.classList.remove(className), { once: true });
}

function renderTaskBanner(payload) {
  const banner = $("taskBanner");
  if (!payload) {
    banner.hidden = true;
    return;
  }
  const status = payload.status || "running";
  banner.hidden = false;
  banner.dataset.status = status;

  $("taskBannerLabel").textContent = payload.label || "";
  $("taskBannerDetail").textContent = payload.detail || "";
  $("taskBannerSpinner").hidden = status !== "running";
  $("taskBannerDone").hidden = status !== "done";

  const fill = $("taskBannerFill");
  if (payload.percent == null) {
    $("taskBannerPct").textContent = "...";
    fill.classList.add("indeterminate");
  } else {
    const pct = Math.max(0, Math.min(100, Number(payload.percent) || 0));
    $("taskBannerPct").textContent = `${Math.round(pct)}%`;
    fill.classList.remove("indeterminate");
    fill.style.width = `${pct}%`;
  }
}

function bindEvents() {
  document.addEventListener("change", (e) => {
    if (e.target.matches('.toggle input[type="checkbox"]')) {
      triggerJelly(e.target, "jelly-check-bounce");
    }
  });

  $("navWorkbench").addEventListener("click", () => switchPage("workbench"));
  $("navSettings").addEventListener("click", () => switchPage("settings"));

  $("winMinBtn").addEventListener("click", () => {
    setWindowAnim("crt-off");
    callApi("window_minimize");
  });
  $("winMaxBtn").addEventListener("click", async () => {
    const res = await callApi("window_toggle_maximize");
    if (res?.ok && typeof res.maximized === "boolean") {
      syncWindowMaximized(res.maximized);
    }
  });
  $("winCloseBtn").addEventListener("click", () => {
    setWindowAnim("crt-off");
    callApi("window_close");
  });

  const isInteractiveTopbarTarget = (target) =>
    !!target.closest("button, input, select, a, .nav-switch, .win-controls");

  $("appTopbar").addEventListener("mousedown", (e) => {
    if (e.button !== 0 || isInteractiveTopbarTarget(e.target)) return;
    e.preventDefault();
    callApi("window_start_drag");
  });
  $("appTopbar").addEventListener("dblclick", async (e) => {
    if (isInteractiveTopbarTarget(e.target)) return;
    const res = await callApi("window_toggle_maximize");
    if (res?.ok && typeof res.maximized === "boolean") {
      syncWindowMaximized(res.maximized);
    }
  });

  const appShell = document.querySelector(".app-shell");
  if (appShell) {
    appShell.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || e.target !== appShell || e.clientY > 66) return;
      e.preventDefault();
      callApi("window_start_drag");
    });
    appShell.addEventListener("dblclick", async (e) => {
      if (e.target !== appShell || e.clientY > 66) return;
      const res = await callApi("window_toggle_maximize");
      if (res?.ok && typeof res.maximized === "boolean") {
        syncWindowMaximized(res.maximized);
      }
    });
  }

  document.querySelectorAll(".resize-handle").forEach((handle) => {
    handle.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      callApi("window_start_resize", handle.dataset.resize);
    });
  });

  onEvent("teapick:window_state", (payload) => {
    if (payload && typeof payload.maximized === "boolean") {
      syncWindowMaximized(payload.maximized);
    }
  });
  onEvent("teapick:window_anim", (payload) => {
    if (payload && payload.phase) {
      setWindowAnim(payload.phase);
    }
  });

  $("themeLightBtn").addEventListener("click", () => switchThemeAnimated("light", $("themeLightOrb")));
  $("themeDarkBtn").addEventListener("click", () => switchThemeAnimated("dark", $("themeDarkOrb")));
  $("langZhBtn").addEventListener("click", () => applyLang("zh-CN"));
  $("langEnBtn").addEventListener("click", () => applyLang("en"));

  $("addCourseBtn").addEventListener("click", () => openCourseModal(null));
  $("modalCloseBtn").addEventListener("click", closeCourseModal);
  $("courseModal").addEventListener("click", (e) => {
    if (e.target === $("courseModal")) closeCourseModal();
  });

  $("openChangelogBtn").addEventListener("click", openChangelogModal);
  $("changelogCloseBtn").addEventListener("click", closeChangelogModal);
  $("changelogModal").addEventListener("click", (e) => {
    if (e.target === $("changelogModal")) closeChangelogModal();
  });

  $("whatsNewCloseBtn").addEventListener("click", () => closeWhatsNewModal(true));
  $("whatsNewOkBtn").addEventListener("click", () => closeWhatsNewModal(true));
  $("whatsNewHistoryBtn").addEventListener("click", async () => {
    await closeWhatsNewModal(true);
    openChangelogModal();
  });
  $("whatsNewModal").addEventListener("click", (e) => {
    if (e.target === $("whatsNewModal")) closeWhatsNewModal(true);
  });

  document.querySelectorAll(".modal-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchModalTab(btn.dataset.modalTab));
  });

  $("batchImportBtn").addEventListener("click", async () => {
    const raw = $("batchCoursesInput").value;
    const res = await callApi("import_courses_text", raw);
    if (res.ok) {
      state.courses = res.courses;
      renderCourses();
      const msg = t("batchImportSuccess")
        .replace("{added}", String(res.added ?? 0))
        .replace("{updated}", String(res.updated ?? 0));
      toast(msg);
      $("batchCoursesInput").value = "";
      closeCourseModal();
    } else {
      toast(res.error || "import failed", true);
    }
  });

  $("modalSaveBtn").addEventListener("click", async () => {
    const res = await callApi(
      "add_or_update_course",
      $("modalCourseName").value,
      $("modalCourseNo").value,
      $("modalGroupId").value || null,
      state.editingCourseNo
    );
    if (res.ok) {
      state.courses = res.courses;
      renderCourses();
      closeCourseModal();
    } else {
      toast(res.error || "save failed", true);
    }
  });

  ["modalCourseName", "modalCourseNo", "modalGroupId"].forEach((id) => {
    $(id).addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        $("modalSaveBtn").click();
      }
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if ($("whatsNewModal")?.classList.contains("open")) {
      closeWhatsNewModal(true);
    } else if ($("changelogModal")?.classList.contains("open")) {
      closeChangelogModal();
    } else if ($("courseModal")?.classList.contains("open")) {
      closeCourseModal();
    }
  });

  $("poolSearchBtn").addEventListener("click", runPoolSearch);
  $("poolSearchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") runPoolSearch();
  });

  $("refreshCoursesBtn").addEventListener("click", async () => {
    const res = await callApi("get_courses");
    if (res.ok) {
      state.courses = res.courses;
      renderCourses();
    }
  });

  $("profileIdInput").addEventListener("change", async () => {
    const val = $("profileIdInput").value.trim();
    if (!val) return;
    const res = await callApi("save_profile_id", val);
    if (res.ok) {
      toast(`profileId = ${res.profile}`);
    } else {
      toast(res.error || "save failed", true);
    }
  });

  $("intervalDecBtn").addEventListener("click", () => stepInterval(-INTERVAL_STEP));
  $("intervalIncBtn").addEventListener("click", () => stepInterval(INTERVAL_STEP));
  $("intervalInput").addEventListener("input", () => {
    const input = $("intervalInput");
    const sanitized = sanitizeDecimalText(input.value);
    if (input.value !== sanitized) {
      input.value = sanitized;
    }
    updateIntervalButtons();
  });
  $("intervalInput").addEventListener("blur", () => getEffectiveInterval());
  $("intervalInput").addEventListener("keydown", (e) => {
    if (e.key === "ArrowUp") {
      e.preventDefault();
      stepInterval(INTERVAL_STEP);
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      stepInterval(-INTERVAL_STEP);
    } else if (e.key === "Enter") {
      getEffectiveInterval();
      e.target.blur();
    }
  });

  $("browserSelect").addEventListener("change", () => {
    localStorage.setItem("teapick.browser", $("browserSelect").value);
  });
  $("stopPermanentToggle").addEventListener("change", () => {
    localStorage.setItem("teapick.stopPermanent", String($("stopPermanentToggle").checked));
  });
  $("keepBrowserToggle").addEventListener("change", () => {
    localStorage.setItem("teapick.keepBrowser", String($("keepBrowserToggle").checked));
  });

  $("scheduleToggle").addEventListener("change", () => {
    renderControls();
  });

  $("loginBtn").addEventListener("click", async () => {
    const res = await callApi(
      "start_login",
      $("browserSelect").value,
      $("keepBrowserToggle").checked,
      true
    );
    if (!res.ok) toast(res.error || "login failed", true);
  });

  $("checkSessionBtn").addEventListener("click", async () => {
    const res = await callApi("check_session");
    if (!res.ok) {
      toast(res.error || "check failed", true);
      return;
    }
    state.loggedIn = !!res.loggedIn;
    state.sessionValid = !!res.valid;
    renderSessionPill();
  });

  $("fetchIdsBtn").addEventListener("click", async () => {
    const res = await callApi("fetch_course_ids");
    if (!res.ok) toast(res.error || "fetch failed", true);
  });

  $("startBtn").addEventListener("click", async () => {
    const interval = getEffectiveInterval();
    const stopPerm = $("stopPermanentToggle").checked;
    if ($("scheduleToggle").checked) {
      const targetIso = $("scheduleTimeInput").value;
      if (!targetIso) {
        toast(t("chooseScheduleTime"), true);
        return;
      }
      const res = await callApi("schedule_selection", targetIso, interval, stopPerm);
      if (!res.ok) toast(res.error || "schedule failed", true);
      return;
    }
    const res = await callApi("start_selection", interval, stopPerm);
    if (!res.ok) toast(res.error || "start failed", true);
  });

  $("stopBtn").addEventListener("click", async () => {
    await callApi("stop_selection");
  });

  $("clearLogBtn").addEventListener("click", () => {
    state.logs = [];
    $("logConsole").innerHTML = "";
  });

  $("openLogsBtn").addEventListener("click", () => callApi("open_directory", "logs"));

  document.querySelectorAll(".filter-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.logFilter = btn.dataset.filter;
      renderAllLogs();
    });
  });

  $("saveSiteBtn").addEventListener("click", async () => {
    const res = await callApi("save_website_config", {
      loginURL: $("cfgLoginUrl").value,
      courseDataURL: $("cfgDataUrl").value,
      courseSelectURL: $("cfgSelectUrl").value,
    });
    if (res.ok) {
      toast(t("siteSaved"));
    } else {
      toast(res.error || "save failed", true);
    }
  });

  $("closeBrowserBtn").addEventListener("click", async () => {
    await callApi("close_browser");
    toast(t("browserClosed"));
  });

  $("taskBannerCloseBtn").addEventListener("click", async () => {
    $("taskBanner").hidden = true;
    await callApi("dismiss_task_progress");
  });

  // Backend push events
  onEvent("teapick:task_progress", (payload) => {
    renderTaskBanner(payload);
  });

  onEvent("teapick:log", (entry) => {
    state.logs.push(entry);
    if (state.logs.length > 400) state.logs.shift();
    appendLogLine(entry, true);
  });

  onEvent("teapick:login_state", (payload) => {
    state.loginRunning = !!payload.running;
    if (typeof payload.loggedIn === "boolean") state.loggedIn = payload.loggedIn;
    if (typeof payload.sessionValid === "boolean") state.sessionValid = payload.sessionValid;
    if (payload.detectedProfileId) {
      $("profileIdInput").value = payload.detectedProfileId;
    }
    if (payload.error) toast(payload.error, true);
    renderSessionPill();
    renderControls();
  });

  onEvent("teapick:course_progress", (payload) => {
    state.fetchingCourses = !!payload.running;
    if (payload.error) toast(payload.error, true);
    renderControls();
  });

  onEvent("teapick:courses_updated", (payload) => {
    if (Array.isArray(payload.courses)) {
      state.courses = payload.courses;
      renderCourses();
    }
  });

  onEvent("teapick:course_status", (payload) => {
    const course = state.courses.find((c) => c.courseNo === payload.courseNo);
    if (course) {
      course.status = payload.status;
      course.detail = payload.detail || "";
      renderCourses();
    }
  });

  onEvent("teapick:selection_state", (payload) => {
    state.selectionRunning = !!payload.running;
    state.scheduledAt = payload.scheduledAt || null;
    if (payload.summary) state.summary = payload.summary;
    if (payload.error) toast(payload.error, true);
    renderControls();
  });
}

async function init() {
  applyTheme(state.theme);
  applyLang(state.lang);
  bindEvents();

  const defaultTime = new Date(Date.now() + 10 * 60 * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  $("scheduleTimeInput").value =
    `${defaultTime.getFullYear()}-${pad(defaultTime.getMonth() + 1)}-${pad(defaultTime.getDate())}` +
    `T${pad(defaultTime.getHours())}:${pad(defaultTime.getMinutes())}:00`;

  state.countdownTimer = setInterval(updateCountdown, 1000);

  const res = await callApi("get_initial_state");
  if (!res.ok) {
    toast(res.error || "init failed", true);
    return;
  }
  const d = res.data;
  $("profileIdInput").value = d.websiteConfig?.profile || "";
  $("cfgLoginUrl").value = d.websiteConfig?.loginurl || "";
  $("cfgDataUrl").value = d.websiteConfig?.coursedataurl || "";
  $("cfgSelectUrl").value = d.websiteConfig?.courseselecturl || "";

  state.courses = d.courses || [];
  state.loggedIn = !!d.loggedIn;
  state.sessionValid = d.sessionValid;
  state.loginRunning = !!d.loginRunning;
  state.fetchingCourses = !!d.fetchingCourses;
  state.selectionRunning = !!d.selectionRunning;
  state.scheduledAt = d.scheduledAt || null;
  state.summary = d.summary || { succeeded: 0, failed: 0 };
  state.logs = d.recentLogs || [];
  state.about = d.about || null;
  state.lastSeenVersion = d.lastSeenVersion || "";
  state.showWhatsNew = !!d.showWhatsNew;

  window.addEventListener("resize", () => {
    syncNavIndicator(false);
    syncModalTabIndicator(false);
  });
  document.fonts?.ready?.then(() => {
    syncNavIndicator(false);
    syncModalTabIndicator(false);
  });
  requestAnimationFrame(() => syncNavIndicator(false));

  const savedInterval = parseIntervalRaw(localStorage.getItem("teapick.interval"));
  if (savedInterval !== null) {
    setIntervalValue(savedInterval);
  }
  const savedBrowser = localStorage.getItem("teapick.browser");
  if (savedBrowser === "chrome" || savedBrowser === "edge") {
    $("browserSelect").value = savedBrowser;
  }
  const savedStopPerm = localStorage.getItem("teapick.stopPermanent");
  if (savedStopPerm !== null) {
    $("stopPermanentToggle").checked = savedStopPerm === "true";
  }
  const savedKeepBrowser = localStorage.getItem("teapick.keepBrowser");
  if (savedKeepBrowser !== null) {
    $("keepBrowserToggle").checked = savedKeepBrowser === "true";
  }

  $("pageWorkbench").inert = false;
  $("pageSettings").inert = true;
  $("pageWorkbench").setAttribute("aria-hidden", "false");
  $("pageSettings").setAttribute("aria-hidden", "true");

  syncWindowMaximized(!!d.maximized);
  callApi("window_set_theme", state.theme);
  renderAbout();
  renderChangelogList();
  renderWhatsNew();
  if (d.taskProgress) {
    renderTaskBanner(d.taskProgress);
  }
  renderSessionPill();
  renderCourses();
  renderControls();
  updateIntervalButtons();
  renderAllLogs();
  if (state.showWhatsNew) {
    requestAnimationFrame(() => openWhatsNewModal());
  }
}

init();
