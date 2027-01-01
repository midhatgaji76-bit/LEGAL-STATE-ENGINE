const views = Array.from(document.querySelectorAll(".view"));
const pageNames = new Map(views.map(view => [view.id, view.dataset.title]));

function showPage() {
  const requested = location.hash.slice(1) || "dashboard";
  const page = pageNames.has(requested) ? requested : "dashboard";
  views.forEach(view => { view.hidden = view.id !== page; });
  document.querySelectorAll(".nav a").forEach(link => {
    const active = link.getAttribute("href") === "#" + page;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  byId("currentPage").textContent = pageNames.get(page);
  document.title = pageNames.get(page) + " · Legal State Engine";
  window.scrollTo({top: 0, behavior: "instant"});
}

function navigate(page) {
  if (location.hash === "#" + page) showPage();
  else location.hash = page;
}

function renderOverviewHistory(records) {
  const box = byId("recentReports");
  box.replaceChildren();
  if (!records.length) {
    addText(box, "p", "No reports in this session yet.");
    const start = addText(box, "a", "Create your first assessment →", "text-link");
    start.href = "#assessment";
    return;
  }
  records.slice(0, 4).forEach(record => {
    const row = addText(box, "div", "", "recent-row");
    const details = addText(row, "div", "");
    addText(details, "b", record.request?.company_facts?.company_name || "Business assessment");
    addText(details, "small", record.request?.assessment_date || "Date unavailable");
    const open = addText(row, "button", "Open", "view-btn");
    open.type = "button";
    open.addEventListener("click", () => viewAssessment(record));
  });
}

function toast(message) {
  const element = byId("toast");
  element.textContent = message;
  element.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { element.hidden = true; }, 4500);
}

window.addEventListener("hashchange", showPage);
showPage();
document.addEventListener("DOMContentLoaded", async () => {
  await checkApi();
  await Promise.all([loadSources(), loadHistory()]);
});
