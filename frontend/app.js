let events = window.__EVENT_HUNTER_EVENTS__ || [];
const snapshotSummary = window.__EVENT_HUNTER_SUMMARY__ || {};

const state = { query: "", quick: "all", region: "all", type: "all", sort: "date", range: "since_last_sync", view: "events", eventPage: 0 };
const eventPageSize = 20;
const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value).replace(/[&<>'"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#039;", '"': "&quot;" }[char]));

function updateSnapshotSummary() {
  const eventCount = Number(snapshotSummary.events_calendar_rows) || events.length;
  const speakerCount = Number(snapshotSummary.active_speakers) || 0;
  const exhibitorCount = Number(snapshotSummary.active_exhibitors) || 0;
  $("#agent-status-detail").textContent = `Upcoming U.S. events · ${eventCount} Events Calendar rows logged`;
  $("#workbook-event-count").textContent = eventCount;
  $("#workbook-speaker-count").textContent = speakerCount;
  $("#workbook-exhibitor-count").textContent = exhibitorCount;
}

const themeToggle = $("#theme-toggle");
const themeToggleLabel = $("#theme-toggle-label");
function setTheme(theme, persist = true) {
  document.documentElement.dataset.theme = theme;
  const dark = theme === "dark";
  themeToggle.checked = dark;
  themeToggleLabel.textContent = dark ? "Light Mode" : "Dark Mode";
  if (persist) {
    try { localStorage.setItem("eventscout-theme", theme); } catch (_) { /* Storage may be unavailable in file previews. */ }
  }
}
let savedTheme = null;
try { savedTheme = localStorage.getItem("eventscout-theme"); } catch (_) { /* Use the system preference. */ }
const preferredTheme = "dark";
setTheme(savedTheme === "dark" || savedTheme === "light" ? savedTheme : preferredTheme, false);
themeToggle.addEventListener("change", () => setTheme(themeToggle.checked ? "dark" : "light"));

const planningStart = currentMonthCursor();
const monthNames = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const rangeDays = { "30d": 30, "90d": 90, "6m": 183, "12m": 365 };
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

function matchesEventRange(event) {
  if (["since_last_sync", "all"].includes(state.range)) return true;
  const eventDate = eventStartDate(event);
  const days = rangeDays[state.range];
  if (!eventDate || !days) return true;
  const end = new Date(planningStart);
  end.setDate(end.getDate() + days);
  return eventDate >= planningStart && eventDate <= end;
}

function renderEvents() {
  let visible = events.filter((event) => {
    const haystack = [event.name, event.type, event.location, event.region, ...event.speakers.flatMap((speaker) => [speaker.name, speaker.role])].join(" ").toLowerCase();
    const matchesQuery = haystack.includes(state.query.toLowerCase());
    const matchesQuick = state.quick === "all" || (state.quick === "shortlist" && event.shortlisted) || (state.quick === "upcoming" && ["Aug", "Sep", "Oct", "Nov"].includes(event.month));
    const matchesRange = matchesEventRange(event);
    return matchesQuery && matchesQuick && matchesRange && (state.region === "all" || event.region === state.region) && (state.type === "all" || event.type === state.type);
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
  $("#empty-state p").textContent = state.range === "since_last_sync" || state.range === "all" ? "Try a different search or clear your filters." : "No events fall within this event range.";
  $("#empty-state").hidden = visible.length !== 0;
  $("#event-table-body").innerHTML = pageEvents.map((event, index) => eventRow(event, pageStart + index + 1)).join("");
  $("#event-table-body").querySelectorAll("[data-event-id]").forEach((element) => element.addEventListener("click", (event) => {
    if (event.target.closest(".favorite-button, .feedback")) return;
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
  return `<article class="event-row ${tierClass}" data-event-id="${event.id}" role="listitem"><div class="event-rank-block"><span class="event-rank">${rank}</span><button class="favorite-button ${event.shortlisted ? "active" : ""}" data-favorite="${event.id}" type="button" aria-label="${event.shortlisted ? "Remove from shortlist" : "Add to shortlist"}">${event.shortlisted ? "★" : "☆"}</button></div><div class="event-main"><div class="event-kicker"><span class="source-badge">Event database</span><span>${escapeHtml(event.type)}</span></div><h3 class="event-title">${escapeHtml(event.name)}</h3><p class="event-subtitle">${escapeHtml(event.date)} · ${escapeHtml(event.location)}</p><p class="event-detail"><span class="status-dot"></span>${speakerCount} speakers · Verified ${escapeHtml(event.verified)}</p></div><button class="event-action" type="button">Open event ↗</button></article>`;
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
  return `<button class="compact-event" data-event-id="${event.id}" type="button"><span class="event-logo">${event.logo}</span><span class="compact-event-copy"><strong>${escapeHtml(event.name)}</strong><small>${event.date} · ${event.location}</small></span><span class="compact-event-speakers">${event.speakerCount} speakers</span><span class="compact-event-arrow">→</span></button>`;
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
  $("#drawer-shortlist").addEventListener("click", () => { event.shortlisted = !event.shortlisted; renderEvents(); renderShortlist(); openDrawer(event.id); showToast(event.shortlisted ? "Added to your shortlist" : "Removed from your shortlist"); });
  $("#drawer-backdrop").hidden = false; $("#event-drawer").classList.add("open"); $("#event-drawer").setAttribute("aria-hidden", "false");
}

function closeDrawer() { $("#event-drawer").classList.remove("open"); $("#event-drawer").setAttribute("aria-hidden", "true"); setTimeout(() => { $("#drawer-backdrop").hidden = true; }, 280); }
let toastTimer;
function showToast(message) { const toast = $("#toast"); toast.textContent = message; toast.classList.add("show"); clearTimeout(toastTimer); toastTimer = setTimeout(() => toast.classList.remove("show"), 2500); }

$("#search-input").addEventListener("input", (event) => { state.query = event.target.value.trim(); state.eventPage = 0; renderEvents(); });
document.querySelectorAll(".filter-chip").forEach((button) => button.addEventListener("click", () => { document.querySelectorAll(".filter-chip").forEach((item) => item.classList.remove("active")); const selected = button.dataset.filter === state.quick ? "all" : button.dataset.filter; state.quick = selected; state.eventPage = 0; document.querySelector(`.filter-chip[data-filter="${selected}"]`).classList.add("active"); renderEvents(); }));
$("#sort-filter").addEventListener("change", (event) => { state.sort = event.target.value; state.eventPage = 0; renderEvents(); });
$("#range-filter").addEventListener("change", (event) => {
  state.range = event.target.value;
  state.eventPage = 0;
  const label = event.target.options[event.target.selectedIndex].text;
  renderEvents();
  showToast(`Showing events for: ${label}`);
});
$("#events-prev").addEventListener("click", () => { if (state.eventPage > 0) { state.eventPage -= 1; renderEvents(); } });
$("#events-next").addEventListener("click", () => { state.eventPage += 1; renderEvents(); });
$("#close-drawer").addEventListener("click", closeDrawer); $("#drawer-backdrop").addEventListener("click", closeDrawer); document.addEventListener("keydown", (event) => { if (event.key === "Escape") { closeDrawer(); closeResearchRun(); } });

function setView(view) {
  state.view = view;
  document.querySelectorAll(".view-panel").forEach((panel) => { panel.hidden = panel.id !== `${view}-view`; });
  document.querySelectorAll(".main-nav [data-view]").forEach((item) => item.classList.toggle("active", item.dataset.view === view));
  $(".breadcrumb strong").textContent = view === "shortlist" ? "Shortlist" : view.charAt(0).toUpperCase() + view.slice(1);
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
$("#shortlist-export").addEventListener("click", () => showToast("Run export_xlsx.py to create the full workbook"));

let runTimers = [];
function clearRunTimers() { runTimers.forEach((timer) => clearTimeout(timer)); runTimers = []; }
function closeResearchRun() { clearRunTimers(); $("#run-backdrop").hidden = true; $(".run-panel").classList.remove("finished"); }
function resetResearchRun(query) {
  clearRunTimers();
  $(".run-panel").classList.remove("finished");
  $("#run-query").textContent = query;
  const rangeSelect = $("#range-filter");
  $("#run-range").textContent = `Event range: ${rangeSelect.options[rangeSelect.selectedIndex].text}`;
  $("#run-footer-status").textContent = "Preparing the local UI preview...";
  $("#cancel-run").textContent = "Cancel";
  document.querySelectorAll(".run-step").forEach((step) => { step.classList.remove("active", "complete"); step.querySelector(".step-state").textContent = "Waiting"; });
}
function startDemoResearch() {
  const query = $("#brief-input").value.trim() || "Upcoming U.S. events and public speaker lineups";
  resetResearchRun(query);
  $("#run-backdrop").hidden = false;
  const steps = Array.from(document.querySelectorAll(".run-step"));
  const stepNames = ["Reviewing event records...", "Reading event details...", "Reviewing speaker data...", "Organizing the local view..."];
  steps.forEach((step, index) => {
    runTimers.push(setTimeout(() => {
      if (index > 0) { steps[index - 1].classList.remove("active"); steps[index - 1].classList.add("complete"); steps[index - 1].querySelector(".step-state").textContent = "Done"; }
      step.classList.add("active"); step.querySelector(".step-state").textContent = "Running"; $("#run-footer-status").textContent = stepNames[index];
    }, index * 900));
  });
  runTimers.push(setTimeout(() => {
    const lastStep = steps[steps.length - 1];
    lastStep.classList.remove("active"); lastStep.classList.add("complete"); lastStep.querySelector(".step-state").textContent = "Done";
    const speakerTotal = events.reduce((sum, event) => sum + event.speakerCount, 0);
    $(".run-panel").classList.add("finished"); $("#run-footer-status").textContent = `Preview complete: ${events.length} events and ${speakerTotal} speakers.`; $("#cancel-run").textContent = "View results";
    $("#agent-status-title").textContent = "Snapshot ready"; $("#agent-status-detail").textContent = `${events.length} events · read-only local view`;
    showToast(`${events.length} events are ready in the static UI`);
    runTimers.push(setTimeout(closeResearchRun, 1300));
  }, steps.length * 900 + 650));
}
$("#run-agent").addEventListener("click", startDemoResearch);
$("#cancel-run").addEventListener("click", closeResearchRun);
$("#export-button").addEventListener("click", () => showToast("Run export_xlsx.py for the full evidence workbook"));
updateSnapshotSummary();
renderEvents(); renderShortlist();
