// Rule 3 workflow. All user and document content is inserted as text.
let activeAssessmentId = null;

function showFindings(result, id, documentAnalysis) {
  byId("reportEmpty").hidden = true;
  byId("reportContent").hidden = false;
  updateResult(result, {}, lastCompanyName);
  navigate("report");
  const box = byId("findingsList");
  box.replaceChildren();
  const counts = {TRUE: 0, FALSE: 0, UNKNOWN: 0};
  for (const finding of result.findings || []) counts[finding.reported_state]++;
  for (const [state, suffix] of [["TRUE", "Yes"], ["FALSE", "No"], ["UNKNOWN", "Unknown"]]) {
    byId("answer" + suffix).textContent = counts[state];
    byId("bar" + suffix).style.flexGrow = counts[state];
  }
  if (documentAnalysis) {
    addText(box, "p", "Notice: " + documentAnalysis.metadata.filename +
      " · " + documentAnalysis.metadata.type + " · " + documentAnalysis.metadata.size_bytes + " bytes");
  }
  addText(box, "p", result.disclaimer || "Keyword match ≠ legal compliance. Missing keyword ≠ non-compliance. Preliminary results require qualified human legal review.");
  for (const finding of result.findings || []) {
    const card = addText(box, "article", "", "source-detail");
    const disclosure = addText(card, "details", "");
    const heading = addText(disclosure, "summary", finding.reference + " · " + finding.requirement);
    heading.className = "finding-heading";
    addText(disclosure, "p", "Legal state: " + finding.legal_state + " · Applicability: " +
      finding.applicability_state + " · Reported answer: " + finding.reported_state);
    addText(disclosure, "p", finding.reasoning);
    addText(disclosure, "strong", "Keyword leads");
    if (!finding.evidence.length) addText(disclosure, "p", "No keyword lead found. Review manually.");
    for (const match of finding.evidence) {
      addText(disclosure, "p", (match.page ? "Page " + match.page + " · " : "") + match.excerpt);
    }
    const list = addText(disclosure, "ul", "");
    finding.missing_information.forEach(item => addText(list, "li", item));
    addText(disclosure, "strong", "Required review actions");
    const actions = addText(disclosure, "ul", "");
    finding.actions.forEach(item => addText(actions, "li", item));
  }
  byId("actionResult").textContent = "Review the required actions for each finding below with a qualified legal reviewer.";
  const download = byId("downloadReport");
  download.href = "/assessments/" + encodeURIComponent(id) + "/report";
  download.classList.remove("hidden");
}

async function uploadNotice(id, file) {
  const body = new FormData();
  body.append("assessment_id", id);
  body.append("file", file);
  return getJson("/documents/analyze-rule3", {method: "POST", body});
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  hideMessage("errorMessage");
  hideMessage("successMessage");
  const file = byId("noticeFile").files[0];
  if (!file || file.size > 10 * 1024 * 1024 || !/\.(pdf|docx|txt)$/i.test(file.name)) {
    showMessage("errorMessage", "Choose a PDF, DOCX or TXT notice up to 10 MB.");
    return;
  }
  if (RULE3_QUESTIONS.some(([key]) => !document.querySelector('input[name="' + key + '"]:checked'))) {
    showMessage("errorMessage", "Answer all 12 questions. Choose Don't know when unsure.");
    return;
  }
  const facts = {
    company_name: byId("companyName").value.trim(),
    business_type: byId("businessType").value,
    website: byId("website").value.trim(),
    personal_data_context: byId("dataContext").value.trim()
  };
  RULE3_QUESTIONS.forEach(([key]) => {
    const value = document.querySelector('input[name="' + key + '"]:checked').value;
    facts[key] = value === "unknown" ? null : value === "true";
  });
  submitButton.disabled = true;
  submitButton.textContent = "Reviewing notice…";
  let createdId = null;
  try {
    const result = await getJson("/assess", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({provision_id: "DPDP-RULE-3", assessment_date: byId("assessmentDate").value, company_facts: facts})});
    createdId = result.assessment_id;
    const analyzed = await uploadNotice(createdId, file);
    activeAssessmentId = createdId;
    lastCompanyName = facts.company_name;
    showFindings(analyzed.result, createdId, analyzed.document_analysis);
    toast("Your report is saved in this browser session.");
    await loadHistory();
  } catch (error) {
    // Remove incomplete records created by this submission.
    if (createdId) {
      try { await getJson("/assessments/" + encodeURIComponent(createdId), {method: "DELETE"}); } catch {}
      await loadHistory();
    }
    showMessage("errorMessage", "Assessment could not be completed. " + error.message);
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Generate business impact report →";
  }
});

viewAssessment = async function(record) {
  try {
    const saved = await getJson("/assessments/" + encodeURIComponent(record.assessment_id));
    const req = saved.request;
    const facts = req.company_facts;
    activeAssessmentId = saved.assessment_id;
    lastCompanyName = facts.company_name || "Previous assessment";
    byId("companyName").value = facts.company_name || "";
    byId("businessType").value = facts.business_type || "";
    byId("website").value = facts.website || "";
    byId("dataContext").value = facts.personal_data_context || "";
    byId("assessmentDate").value = req.assessment_date;
    byId("noticeFile").value = "";
    RULE3_QUESTIONS.forEach(([key]) => {
      const value = facts[key] === true ? "true" : facts[key] === false ? "false" : "unknown";
      const input = byId(key + "_" + value);
      if (input) input.checked = true;
    });
    showFindings(saved.result, saved.assessment_id, saved.document_analysis);

    toast("Saved assessment opened.");
  } catch (error) {
    showMessage("historyMessage", "Could not open the report. " + error.message);
  }
};

