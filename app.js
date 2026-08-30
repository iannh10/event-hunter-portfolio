let events = window.__EVENT_HUNTER_EVENTS__ || [];
const snapshotSummary = window.__EVENT_HUNTER_SUMMARY__ || {};

const state = { query: "", region: "all", type: "all", targeting: "all", sort: "date", view: "events", eventPage: 0 };
const eventPageSize = 20;
const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value).replace(/[&<>'"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#039;", '"': "&quot;" }[char]));

function initTargetingFilter() {
  let filter = $("#profile-filter");
  if (!filter) {
    const sortLabel = $("#sort-filter")?.closest("label");
    if (!sortLabel) return;
    const filterLabel = document.createElement("label");
    filterLabel.className = "sort-inline";
    filterLabel.innerHTML = 'Filter <select id="profile-filter" aria-label="Filter events by profile or industry"><option value="all">All events</option></select>';
    sortLabel.parentElement.insertBefore(filterLabel, sortLabel);
    filter = $("#profile-filter");
  }
  if (!filter) return;
  const profiles = snapshotSummary.targeting_profiles || [];
  const profileGroup = document.createElement("optgroup");
  profileGroup.label = "Targeting profiles";
  profiles.forEach((profile) => {
    const option = document.createElement("option");
    option.value = "profile:" + profile.name;
    option.textContent = profile.name;
    profileGroup.appendChild(option);
  });
  if (profileGroup.children.length) filter.appendChild(profileGroup);
  const industries = [...new Set(events.map((event) => event.industry).filter(Boolean))].sort();
  const industryGroup = document.createElement("optgroup");
  industryGroup.label = "Industries";
  industries.forEach((industry) => {
    const option = document.createElement("option");
    option.value = "industry:" + industry;
    option.textContent = industry;
    industryGroup.appendChild(option);
  });
  if (industryGroup.children.length) filter.appendChild(industryGroup);
  filter.addEventListener("change", (event) => {
    state.targeting = event.target.value;
    state.eventPage = 0;
    renderEvents();
  });
}

function updateSnapshotSummary() {
  const rawEventCount = snapshotSummary.last_scan_event_count ?? snapshotSummary.events_calendar_rows;
  const parsedEventCount = Number(rawEventCount);
  const eventCount = Number.isFinite(parsedEventCount) ? parsedEventCount : events.length;
  const lastScan = snapshotSummary.last_scan_display || "Not recorded";
  $("#agent-status-detail").textContent = `Last scan: ${lastScan} · ${eventCount} event${eventCount === 1 ? "" : "s"} found`;
}

const themeToggle = $("#theme-toggle");
const themeToggleLabel = $("#theme-toggle-label");
function setTheme(theme, persist = true) {
  document.documentElement.dataset.theme = theme;
  const dark = theme === "dark";
  themeToggle.checked = dark;
  themeToggleLabel.textContent = dark ? "Light Mode" : "Dark Mode";
  if (persist) {
    try { localStorage.setItem("event-hunter-theme", theme); } catch (_) { /* Storage may be unavailable in file previews. */ }
  }
}
let savedTheme = null;
try { savedTheme = localStorage.getItem("event-hunter-theme"); } catch (_) { /* Use the system preference. */ }
const preferredTheme = "dark";
setTheme(savedTheme === "dark" || savedTheme === "light" ? savedTheme : preferredTheme, false);
themeToggle.addEventListener("change", () => setTheme(themeToggle.checked ? "dark" : "light"));

const monthNames = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
function currentMonthCursor() {
  const today = new Date();
  return new Date(today.getFullYear(), today.getMonth(), 1);
}
let calendarCursor = currentMonthCursor();

function eventStartDate(event) {
  const match = event.date.match(/([A-Za-z]{3})\s+(\d{1,2}).*?(\d{4})/);
  if (!match) return null;
  const month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].indexOf(match[1]);
  return month < 0 ? null : new Date(Number(match[3]), month, Number(match[2]));
}

function renderEvents() {
  let visible = events.filter((event) => {
    const haystack = [event.name, event.type, event.location, event.region, ...event.speakers.flatMap((speaker) => [speaker.name, speaker.role])].join(" ").toLowerCase();
    const matchesQuery = haystack.includes(state.query.toLowerCase());
    const matchesTargeting = state.targeting === "all"
      || (state.targeting.startsWith("industry:") && event.industry === state.targeting.slice("industry:".length))
      || (state.targeting.startsWith("profile:") && (event.profileNames || []).includes(state.targeting.slice("profile:".length)));
    return matchesQuery && matchesTargeting && (state.region === "all" || event.region === state.region) && (state.type === "all" || event.type === state.type);
  });
  if (state.sort === "name") visible.sort((a, b) => a.name.localeCompare(b.name));
  if (state.sort === "date") visible.sort((a, b) => {
    const aDate = eventStartDate(a);
    const bDate = eventStartDate(b);
    if (aDate && bDate) return aDate - bDate || a.name.localeCompare(b.name);
    if (aDate) return -1;
    if (bDate) return 1;
    return a.name.localeCompare(b.name);
  });
  const pageCount = Math.max(1, Math.ceil(visible.length / eventPageSize));
  state.eventPage = Math.min(state.eventPage, pageCount - 1);
  const pageStart = state.eventPage * eventPageSize;
  const pageEvents = visible.slice(pageStart, pageStart + eventPageSize);
  $("#result-count").textContent = `${visible.length} result${visible.length === 1 ? "" : "s"}`;
  $("#heading-count").textContent = `${visible.length} result${visible.length === 1 ? "" : "s"}`;
  $("#events-nav-count").textContent = visible.length;
  $("#events-page").textContent = visible.length ? `${pageStart + 1}–${Math.min(pageStart + eventPageSize, visible.length)} of ${visible.length}` : "0 of 0";
  $("#events-prev").disabled = state.eventPage === 0;
  $("#events-next").disabled = state.eventPage >= pageCount - 1;
  const databaseEventCount = Number(snapshotSummary.total_event_rows ?? events.length);
  const databaseIsEmpty = Number.isFinite(databaseEventCount) && databaseEventCount === 0;
  $("#empty-state-title").textContent = databaseIsEmpty
    ? "No events yet — run a scan to populate the index."
    : "No events found";
  $("#empty-state-copy").textContent = databaseIsEmpty ? "" : "Try a different search or clear your filters.";
  $("#empty-state").hidden = visible.length !== 0;
  $("#event-table-body").innerHTML = pageEvents.map((event, index) => eventRow(event, pageStart + index + 1)).join("");
  $("#event-table-body").querySelectorAll("[data-event-id]").forEach((element) => element.addEventListener("click", (event) => {
    if (event.target.closest("a, .favorite-button, .feedback")) return;
    openDrawer(Number(element.dataset.eventId));
  }));
  $("#event-table-body").querySelectorAll(".favorite-button").forEach((button) => button.addEventListener("click", (event) => {
    event.stopPropagation();
    const selected = events.find((item) => item.id === Number(button.dataset.favorite));
    selected.shortlisted = !selected.shortlisted;
    renderEvents(); renderShortlist(); showToast(selected.shortlisted ? "Added to your shortlist" : "Removed from your shortlist");
  }));
}

function eventRow(event, rank = 1) {
  const tierClass = rank <= 7 ? "tier-top" : rank <= 14 ? "tier-mid" : "tier-low";
  const speakerCount = Number(event.speakerCount) || (event.speakers || []).length;
  const speakerSummary = event.speakerSummary || `${speakerCount} speakers`;
  const eventUrl = event.website && event.website !== "#" ? event.website : "";
  const eventLink = eventUrl
    ? `<a class="event-action" href="${escapeHtml(eventUrl)}" target="_blank" rel="noreferrer">Event page ↗</a>`
    : `<span class="event-action event-link-disabled">Event page unavailable</span>`;
  return `<article class="event-row ${tierClass}" data-event-id="${event.id}" role="listitem"><div class="event-rank-block"><span class="event-rank">${rank}</span><button class="favorite-button ${event.shortlisted ? "active" : ""}" data-favorite="${event.id}" type="button" aria-label="${event.shortlisted ? "Remove from shortlist" : "Add to shortlist"}">${event.shortlisted ? "★" : "☆"}</button></div><div class="event-main"><div class="event-kicker"><span class="source-badge">Event database</span><span>${escapeHtml(event.type)}</span></div><h3 class="event-title">${escapeHtml(event.name)}</h3><div class="event-facts"><span>${escapeHtml(event.date)}</span><span>${escapeHtml(event.city || event.location || "Location not listed")}</span><span>${escapeHtml(speakerSummary)}</span></div><p class="event-detail"><span class="status-dot"></span>Verified ${escapeHtml(event.verified)}</p></div>${eventLink}</article>`;
}

function renderShortlist() {
  const shortlist = events.filter((event) => event.shortlisted).slice(0, 3);
  const legacyShortlist = $("#shortlist-list");
  if (legacyShortlist) {
    legacyShortlist.innerHTML = shortlist.map((event) => `<button class="shortlist-item" data-shortlist-id="${event.id}" type="button"><span class="event-logo">${event.logo}</span><span class="shortlist-copy"><strong>${escapeHtml(event.name)}</strong><small>${event.date} · ${event.location}</small></span></button>`).join("");
    legacyShortlist.querySelectorAll("[data-shortlist-id]").forEach((item) => item.addEventListener("click", () => openDrawer(Number(item.dataset.shortlistId))));
  }
  renderShortlistView();
}

function compactEventMarkup(event) {
  return `<button class="compact-event" data-event-id="${event.id}" type="button"><span class="event-logo">${event.logo}</span><span class="compact-event-copy"><strong>${escapeHtml(event.name)}</strong><small>${event.date} · ${event.location}</small></span><span class="compact-event-speakers">${escapeHtml(event.speakerSummary || `${event.speakerCount} speakers`)}</span><span class="compact-event-arrow">→</span></button>`;
}

function renderShortlistView() {
  const shortlist = events.filter((event) => event.shortlisted);
  $("#shortlist-count").textContent = `${shortlist.length} event${shortlist.length === 1 ? "" : "s"}`;
  $("#shortlist-view-list").innerHTML = shortlist.length ? shortlist.map(compactEventMarkup).join("") : `<div class="empty-state"><strong>Your shortlist is empty</strong><p>Add an event from the Events view to see it here.</p></div>`;
  $("#shortlist-view-list").querySelectorAll("[data-event-id]").forEach((item) => item.addEventListener("click", () => openDrawer(Number(item.dataset.eventId))));
}

function renderCalendar() {
  const year = calendarCursor.getFullYear();
  const month = calendarCursor.getMonth();
  const today = new Date();
  $("#calendar-month").textContent = `${monthNames[month]} ${year}`;
  const firstDay = new Date(year, month, 1).getDay();
  const dayCount = new Date(year, month + 1, 0).getDate();
  const dayLabels = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const cells = dayLabels.map((day) => `<div class="calendar-weekday">${day}</div>`);
  for (let index = 0; index < firstDay + dayCount; index += 1) {
    if (index < firstDay) { cells.push(`<div class="calendar-day muted-day"></div>`); continue; }
    const day = index - firstDay + 1;
    const dayEvents = events.filter((event) => {
      const date = eventStartDate(event);
      return date && date.getFullYear() === year && date.getMonth() === month && date.getDate() === day;
    });
    const isToday = today.getFullYear() === year && today.getMonth() === month && today.getDate() === day;
    cells.push(`<div class="calendar-day${isToday ? " today-day" : ""}"><span class="calendar-date"${isToday ? ' aria-current="date"' : ""}>${day}</span>${dayEvents.map((event) => `<button class="calendar-event" data-event-id="${event.id}" type="button">${escapeHtml(event.name)}</button>`).join("")}</div>`);
  }
  $("#calendar-grid").innerHTML = cells.join("");
  $("#calendar-grid").querySelectorAll("[data-event-id]").forEach((item) => item.addEventListener("click", () => openDrawer(Number(item.dataset.eventId))));
  const monthEvents = events.filter((event) => { const date = eventStartDate(event); return date && date.getFullYear() === year && date.getMonth() === month; }).sort((a, b) => eventStartDate(a) - eventStartDate(b));
  $("#calendar-agenda-list").innerHTML = monthEvents.length ? monthEvents.map(compactEventMarkup).join("") : `<div class="empty-state"><strong>No events scheduled</strong><p>Try another month.</p></div>`;
  $("#calendar-agenda-list").querySelectorAll("[data-event-id]").forEach((item) => item.addEventListener("click", () => openDrawer(Number(item.dataset.eventId))));
}

function openDrawer(id) {
  const event = events.find((item) => item.id === id);
  const speakers = event.speakers.map((speaker) => `<div class="speaker-card"><span class="speaker-avatar">${speaker.initials}</span><div><strong>${escapeHtml(speaker.name)}</strong><small>${escapeHtml(speaker.role)}</small></div><a href="https://www.linkedin.com" target="_blank" rel="noreferrer" aria-label="View speaker profile">↗</a></div>`).join("");
  $("#drawer-content").innerHTML = `<div class="drawer-hero"><span class="event-logo">${event.logo}</span><div><h2 id="drawer-title">${escapeHtml(event.name)}</h2><p>${event.date} · ${event.location}</p></div></div><div class="drawer-actions"><a href="${event.website}" target="_blank" rel="noreferrer">Visit event website ↗</a><button id="drawer-shortlist" type="button">${event.shortlisted ? "★ Shortlisted" : "☆ Add to shortlist"}</button></div><section class="detail-section"><h3>Why it’s on your radar</h3><p class="detail-copy">${escapeHtml(event.description)}</p></section><section class="detail-section"><h3>Event information</h3><div class="detail-grid"><div><span>Audience</span><strong>${escapeHtml(event.audience)}</strong></div><div><span>Estimated size</span><strong>${event.size}</strong></div><div><span>Event type</span><strong>${event.type}</strong></div><div><span>Sponsorship</span><strong>${event.sponsorship}</strong></div></div></section><section class="detail-section"><h3>Speaker lineup · ${event.speakerCount} confirmed</h3><div class="speaker-cards">${speakers}</div></section><section class="detail-section"><h3>Source</h3><a class="source-link" href="${event.website}" target="_blank" rel="noreferrer">${event.website.replace("https://", "").replace("www.", "").split("/")[0]} ↗</a><p class="detail-copy" style="margin-top:7px">Last verified ${event.verified}</p></section>`;
  const speakerSection = Array.from(document.querySelectorAll(".detail-section")).find((section) => section.querySelector("h3")?.textContent.startsWith("Speaker lineup"));
  if (speakerSection) {
    speakerSection.querySelector("h3").textContent = event.speakerSummary || `${event.speakerCount} speakers`;
    if (!event.speakers.length) {
      speakerSection.querySelector(".speaker-cards").outerHTML = event.speakerSummary === "Speaker list not yet published"
        ? `<p class="detail-copy">Speaker list not yet published.</p>`
        : `<p class="detail-copy">0 speakers parsed from the published source.</p>`;
    }
  }
  $("#drawer-shortlist").addEventListener("click", () => { event.shortlisted = !event.shortlisted; renderEvents(); renderShortlist(); openDrawer(event.id); showToast(event.shortlisted ? "Added to your shortlist" : "Removed from your shortlist"); });
  $("#drawer-backdrop").hidden = false; $("#event-drawer").classList.add("open"); $("#event-drawer").setAttribute("aria-hidden", "false");
}

function closeDrawer() { $("#event-drawer").classList.remove("open"); $("#event-drawer").setAttribute("aria-hidden", "true"); setTimeout(() => { $("#drawer-backdrop").hidden = true; }, 280); }
let toastTimer;
function showToast(message) { const toast = $("#toast"); toast.textContent = message; toast.classList.add("show"); clearTimeout(toastTimer); toastTimer = setTimeout(() => toast.classList.remove("show"), 2500); }

async function downloadWorkbook() {
  const button = $("#export-button");
  const label = $("#export-label");
  const status = $("#export-status");
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  label.textContent = "Preparing Excel…";
  status.hidden = true;
  status.classList.remove("success");
  try {
    const response = await fetch("/download/workbook", { credentials: "same-origin" });
    if (!response.ok) {
      const detail = (await response.text()).trim();
      throw new Error(detail || `Download failed (HTTP ${response.status})`);
    }
    const workbook = await response.blob();
    if (!workbook.size) throw new Error("The server returned an empty workbook.");
    const url = URL.createObjectURL(workbook);
    const link = document.createElement("a");
    link.href = url;
    link.download = "Event_Hunter.xlsx";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    status.textContent = "Excel download ready.";
    status.classList.add("success");
    status.hidden = false;
  } catch (error) {
    status.textContent = `Could not download Excel: ${error.message}`;
    status.hidden = false;
    showToast(status.textContent);
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
    label.textContent = "Download Excel";
  }
}

let activeScanJobId = null;
let scanPollTimer = null;
let scanReloadTimer = null;
const scanButton = $("#manual-scan-link");
const scanStatus = $("#scan-status");

function showScanStatus(message, kind = "") {
  scanStatus.textContent = message;
  scanStatus.classList.remove("success", "error");
  if (kind) scanStatus.classList.add(kind);
  scanStatus.hidden = !message;
}

function setScanButton(label, disabled) {
  scanButton.textContent = label;
  scanButton.disabled = disabled;
  scanButton.setAttribute("aria-busy", disabled ? "true" : "false");
}

async function readJsonResponse(response) {
  const body = await response.text();
  let payload = {};
  try { payload = body ? JSON.parse(body) : {}; } catch (_) { /* Use the response text below. */ }
  if (!response.ok) {
    throw new Error(payload.error_description || payload.error || body || `Request failed (HTTP ${response.status})`);
  }
  return payload;
}

async function pollScanStatus() {
  if (!activeScanJobId) return;
  try {
    const response = await fetch(`/scan/status/${encodeURIComponent(activeScanJobId)}`, { credentials: "same-origin" });
    const status = await readJsonResponse(response);
    if (status.status === "running") {
      showScanStatus("Scanning… This can take several minutes.");
      scanPollTimer = window.setTimeout(pollScanStatus, 10000);
      return;
    }
    if (status.status === "complete") {
      const count = Number(status.events_found) || 0;
      showScanStatus(`Scan complete · ${count} event${count === 1 ? "" : "s"} found`, "success");
      activeScanJobId = null;
      setScanButton("Run a scan manually ↗", false);
      scanReloadTimer = window.setTimeout(() => window.location.reload(), 1200);
      return;
    }
    if (status.status === "failed" || status.status === "not_found") {
      throw new Error(status.error || (status.status === "not_found" ? "Scan job was not found." : "Scan failed."));
    }
    scanPollTimer = window.setTimeout(pollScanStatus, 10000);
  } catch (error) {
    activeScanJobId = null;
    showScanStatus(`Scan failed: ${error.message}`, "error");
    setScanButton("Run a scan manually ↗", false);
  }
}

async function startDashboardScan() {
  if (activeScanJobId) return;
  window.clearTimeout(scanReloadTimer);
  setScanButton("Scanning…", true);
  showScanStatus("Starting scan…");
  try {
    const response = await fetch("/scan/start", { method: "POST", credentials: "same-origin" });
    const payload = await readJsonResponse(response);
    if (!payload.job_id) throw new Error("The server did not return a scan job ID.");
    activeScanJobId = payload.job_id;
    await pollScanStatus();
  } catch (error) {
    activeScanJobId = null;
    showScanStatus(`Scan failed: ${error.message}`, "error");
    setScanButton("Run a scan manually ↗", false);
  }
}

$("#search-input").addEventListener("input", (event) => { state.query = event.target.value.trim(); state.eventPage = 0; renderEvents(); });
$("#sort-filter").addEventListener("change", (event) => { state.sort = event.target.value; state.eventPage = 0; renderEvents(); });
$("#events-prev").addEventListener("click", () => { if (state.eventPage > 0) { state.eventPage -= 1; renderEvents(); } });
$("#events-next").addEventListener("click", () => { state.eventPage += 1; renderEvents(); });
$("#close-drawer").addEventListener("click", closeDrawer); $("#drawer-backdrop").addEventListener("click", closeDrawer); document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeDrawer(); });

function setView(view) {
  state.view = view;
  document.querySelectorAll(".view-panel").forEach((panel) => { panel.hidden = panel.id !== `${view}-view`; });
  document.querySelectorAll(".main-nav [data-view]").forEach((item) => item.classList.toggle("active", item.dataset.view === view));
  if (view === "shortlist") renderShortlistView();
  if (view === "calendar") {
    calendarCursor = currentMonthCursor();
    renderCalendar();
  }
}

document.querySelectorAll(".main-nav [data-view]").forEach((item) => item.addEventListener("click", (event) => { event.preventDefault(); setView(item.dataset.view); }));
document.querySelectorAll('a[href="#shortlist"]').forEach((item) => item.addEventListener("click", (event) => { event.preventDefault(); setView("shortlist"); }));
$("#calendar-prev").addEventListener("click", () => { calendarCursor = new Date(calendarCursor.getFullYear(), calendarCursor.getMonth() - 1, 1); renderCalendar(); });
$("#calendar-next").addEventListener("click", () => { calendarCursor = new Date(calendarCursor.getFullYear(), calendarCursor.getMonth() + 1, 1); renderCalendar(); });
$("#calendar-today").addEventListener("click", () => { calendarCursor = currentMonthCursor(); renderCalendar(); });
$("#shortlist-export").addEventListener("click", () => showToast("Use Download Excel for the full workbook"));

$("#export-button").addEventListener("click", downloadWorkbook);
scanButton.addEventListener("click", startDashboardScan);
initTargetingFilter();
updateSnapshotSummary();
renderEvents(); renderShortlist();
