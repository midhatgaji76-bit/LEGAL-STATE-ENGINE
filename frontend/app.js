const API="";
const byId=id=>document.getElementById(id);
const form=byId("assessmentForm");
const submitButton=byId("submitButton");
let lastCompanyName="";
const RULE3_QUESTIONS = [
  ["notice_is_independent", "Can the notice be understood independently of other information made available by the business?"],
  ["notice_uses_clear_plain_language", "Is the notice written in clear and plain language?"],
  ["notice_gives_fair_account", "Does the notice fairly explain the details needed for specific and informed consent?"],
  ["personal_data_itemised", "Does the notice provide an itemised description of the personal data?"],
  ["purposes_specified", "Does the notice specify each purpose for which personal data is processed?"],
  ["goods_services_or_uses_described", "Does the notice specifically describe the goods or services provided, or uses enabled, by the processing?"],
  ["website_or_app_link_provided", "Does the notice provide the particular link to access the business's website or app, or both, as applicable?"],
  ["other_means_described", "Does the notice describe any other available means for withdrawing consent, exercising rights or making a complaint?"],
  ["consent_withdrawal_method_explained", "Does the notice explain how the Data Principal can withdraw consent?"],
  ["withdrawal_ease_comparable", "Is withdrawing consent as easy as giving consent?"],
  ["rights_exercise_method_explained", "Does the notice explain how the Data Principal can exercise their rights under the Act?"],
  ["board_complaint_method_explained", "Does the notice explain how the Data Principal can make a complaint to the Data Protection Board?"]
];

function buildRule3Questions(){
  const container=byId("rule3QuestionList");
  container.replaceChildren();
  RULE3_QUESTIONS.forEach(([key,label],index)=>{
    const field=addText(container,"div","","field");
    addText(field,"label",`${index+1}. ${label}`);
    const choices=addText(field,"div","","choices");
    [["true","Yes"],["false","No"],["unknown","Don't know"]].forEach(([value,text])=>{
      const wrapper=addText(choices,"div","","choice");
      const input=document.createElement("input");
      input.type="radio";input.name=key;input.value=value;input.id=`${key}_${value}`;
      const choiceLabel=addText(wrapper,"label",text);
      choiceLabel.htmlFor=input.id;
      wrapper.prepend(input);
    });
  });
}
buildRule3Questions();

function updateAssessmentMode(){
  const isRule3=byId("provision").value==="DPDP-RULE-3";
  byId("rule3Questions").classList.toggle("hidden",!isRule3);
  byId("demoNotice").classList.toggle("hidden",isRule3);
  byId("provisionHint").textContent=isRule3
    ? "Answer the twelve preliminary notice checklist questions below."
    : "The demonstration scenario shows the assessment workflow. It is not a DPDP legal test.";
  document.querySelectorAll('input[name="personalData"]').forEach(input=>{
    input.required=!isRule3 && input.value!=="unknown";
  });
}

function showMessage(id,message){const el=byId(id);el.textContent=message;el.style.display="block";}
function hideMessage(id){byId(id).style.display="none";}
function addText(parent,tag,value,className){const el=document.createElement(tag);el.textContent=value??"";if(className)el.className=className;parent.appendChild(el);return el;}
function pretty(value){if(value===null||value===undefined||value==="")return "Not available";if(Array.isArray(value))return value.length?value.map(pretty).join(", "):"None reported";if(typeof value==="object")return "Details recorded";return String(value).replaceAll("_"," ");}
function stateMeaning(state,data){
  if(state==="TRUE")return "The configured demonstration condition was met. This is a software demonstration result, not a verified legal conclusion or confirmation that your business is compliant.";
  if(state==="FALSE")return "The configured demonstration condition was not met. This does not mean your business has no obligations under other laws or legal provisions.";
  if(data&&data.reason)return data.reason;
  return "There is not enough verified information to reach a reliable conclusion. The system has kept the result as UNKNOWN rather than guessing.";
}
async function getJson(url,options={}){const response=await fetch(API+url,options);let data;try{data=await response.json();}catch{throw new Error("The server returned an unreadable response.");}if(!response.ok){const detail=data.detail;throw new Error(typeof detail==="string"?detail:"The request could not be completed.");}return data;}
async function checkApi(){try{await getJson("/health");byId("apiStatus").className="connection online";byId("apiStatusText").textContent="System connected";}catch{byId("apiStatus").className="connection offline";byId("apiStatusText").textContent="System offline";}}
function renderMissing(items){
  const box=byId("missingFacts");box.replaceChildren();
  if(!Array.isArray(items)||!items.length){addText(box,"p","No unanswered checklist information was reported.","empty");return;}
  const labels=Object.fromEntries(RULE3_QUESTIONS.map(([key,label])=>[key,label]));
  labels.processes_personal_data="Whether your business processes personal data";
  const ul=addText(box,"ul","");
  items.forEach(item=>addText(ul,"li",labels[item]||String(item).replaceAll("_"," ")));
}
function renderRule3Checklist(data){
  const box=byId("rule3Results");box.replaceChildren();
  if(data.provision_id!=="DPDP-RULE-3"||!Array.isArray(data.checklist)){
    addText(box,"p","This report does not contain a Rule 3 checklist.","empty");
    return;
  }
  const summary=data.checklist_summary||{};
  addText(box,"p",`Checklist status: ${pretty(data.checklist_status)} · ${summary.reported_present??0} reported present · ${summary.reported_missing??0} reported missing · ${summary.unknown??0} unknown`);
  data.checklist.forEach(item=>{
    const row=addText(box,"div","","source-detail");
    const heading=addText(row,"div",item.requirement);
    heading.style.fontWeight="750";
    addText(row,"small",`${item.legal_reference||"Rule 3"} · Gazette page ${item.source_page||"not specified"}`);
    const status=addText(row,"p",pretty(item.status));
    status.style.marginBottom="0";
    addText(row,"p",item.explanation||"");
  });
}
function evidenceCard(box,title,description,extra){
  const block=addText(box,"div","","report-section");addText(block,"strong",title);addText(block,"p",description);if(extra)addText(block,"p",extra);
}
function renderEvidence(items){
  const box=byId("evidenceList");box.replaceChildren();
  if(!Array.isArray(items)||!items.length){addText(box,"p","No additional explanation was returned for this report.","empty");return;}
  items.forEach(item=>{
    if(!item||typeof item!=="object"||Array.isArray(item))return;
    switch(item.type){
      case "LEGAL_RULE_RECORD":
        evidenceCard(box,"Area reviewed",item.title||"A rule record was located.","The stored legal version is "+pretty(item.legal_version)+". Source review: "+pretty(item.verification_status)+".");
        break;
      case "COMPANY_FACTS":{
        const facts=item.facts||{};const answer=facts.processes_personal_data===true?"You told us that your business processes personal data.":facts.processes_personal_data===false?"You told us that your business does not process personal data.":"You told us that you are not sure whether your business processes personal data.";
        evidenceCard(box,"Your business information",answer,"Your business name and business type identify this report; they are not treated as legal conclusions.");break;
      }
      case "SOURCE_RECORD_CHECK":{
        const issues=Array.isArray(item.issues)?item.issues:[];
        evidenceCard(box,"Legal source review",item.result==="VERIFIED"?"The required human-review confirmations have been recorded.":"The legal source has not completed the required review checks.",issues.length?"Still to review: "+issues.map(x=>String(x).replaceAll("_"," ")).join("; "):"No outstanding record-check issues were reported.");break;
      }
      case "DATE_CHECK":
        evidenceCard(box,"Assessment date",item.result==="WITHIN_CONFIGURED_INTERVAL"?"The assessment date falls within the dates currently stored in the rule record.":item.result==="OUTSIDE_CONFIGURED_INTERVAL"?"The assessment date falls outside the dates currently stored in the rule record.":"The available legal record does not contain enough date information to check the effective period.","Stored dates still need confirmation against the official legal notification.");break;
      case "SOURCE_COMMENCEMENT_CHECK":
      case "COMMENCEMENT_CHECK":
        evidenceCard(box,"Commencement", "Recorded status: "+pretty(item.result)+".",item.reason||"The system checked the commencement information available in its legal records.");break;
      case "VERIFICATION_CHECK":
        evidenceCard(box,"Human legal review","A definitive legal result is blocked until the required source checks and human legal review are complete.",item.reason||"The software does not independently verify legal accuracy.");break;
      case "APPLICABILITY_CONDITION":
        evidenceCard(box,"Business condition","The system compared your answer with the condition configured for this demonstration scenario.","This configured condition is not, by itself, proof of a verified DPDP legal obligation.");break;
      case "RULE_LOOKUP":
        evidenceCard(box,"Legal rule lookup","No matching legal-rule record was found.","The provision needs to be added or reviewed before an assessment can be made.");break;
      case "LEGACY_COMMENCEMENT_INPUT":
        break;
      default:
        break;
    }
  });
  if(!box.children.length)addText(box,"p","No additional business-facing explanation is available.","empty");
}
function updateResult(data,request={},companyName=lastCompanyName){
  const state=String(data.legal_state||"UNKNOWN").toUpperCase();
  byId("resultState").textContent=state;byId("resultState").className="result-state state-"+state;
  byId("resultBadge").textContent=state;byId("resultBadge").className="tag "+state;
  const meaning=stateMeaning(state,data);
  byId("resultNote").textContent=meaning;byId("meaningResult").textContent=meaning;
  byId("companyResult").textContent=companyName||"Not supplied";
  byId("dateResult").textContent=pretty(data.assessment_date||request.assessment_date);
  byId("provisionResult").textContent=pretty(data.title||data.provision_id||request.provision_id);
  const sourceStatus=data.evidence?.legal_source_verification_status||data.verification_status;
  byId("verificationResult").textContent=pretty(sourceStatus);
  const commencement=data.commencement||{};
  byId("commencementResult").textContent=commencement.reason
    ? `${pretty(commencement.commencement_status)} — ${commencement.reason}`
    : pretty(data.commencement_status);
  byId("actionResult").textContent=pretty(data.potential_actions||data.potential_action||data.recommended_action);
  renderMissing(data.missing_information||data.missing_facts);
  renderRule3Checklist(data);
  renderEvidence(Array.isArray(data.evidence)?data.evidence:[]);
  if(data.provision_id==="DPDP-RULE-3"){
    const box=byId("evidenceList");box.replaceChildren();
    evidenceCard(box,"Legal source review",`Source status: ${pretty(sourceStatus)}.`,"The system has not independently verified the legal source or legal interpretation.");
    evidenceCard(box,"Commencement",pretty(commencement.commencement_status),commencement.reason||"Commencement remains undetermined.");
    (data.limitations||[]).forEach(item=>evidenceCard(box,"Assessment limitation",item));
  }
}
function makeTag(status){const span=document.createElement("span");const value=String(status||"UNKNOWN").toUpperCase();span.className="tag "+value;span.textContent=value.replaceAll("_"," ");return span;}
async function loadSources(){
  hideMessage("sourceMessage");byId("sourceCards").replaceChildren();
  try{
    const data=await getJson("/sources");const sources=Array.isArray(data.sources)?data.sources:[];
    byId("sourceCount").textContent=data.count??sources.length;byId("verifiedCount").textContent=data.verified_count??0;
    byId("unverifiedCount").textContent=(data.unverified_count??0)+(data.needs_review_count??0);
    if(!sources.length){addText(byId("sourceCards"),"div","No legal sources are currently registered.","empty");return;}
    sources.forEach(source=>{
      const card=addText(byId("sourceCards"),"article","","source-card");
      addText(card,"h3",source.title||source.source_id||"Legal source");
      addText(card,"p","Official reference: "+pretty(source.notification_reference));
      addText(card,"p","Notification date: "+pretty(source.notification_date));
      const row=addText(card,"p","Source review: ");row.appendChild(makeTag(source.verification_status));
      addText(card,"p","Human review: "+pretty((source.human_review||{}).status));
      const button=addText(card,"button","View source information","btn secondary");button.type="button";button.addEventListener("click",()=>loadSourceDetails(source.source_id));
    });
  }catch(error){byId("sourceCount").textContent="—";byId("verifiedCount").textContent="—";byId("unverifiedCount").textContent="—";addText(byId("sourceCards"),"div","The source library could not be loaded.","empty");showMessage("sourceMessage","Source library error: "+error.message);}
}
async function loadSourceDetails(sourceId){
  try{
    const source=await getJson("/sources/"+encodeURIComponent(sourceId));const box=byId("sourceDetails");box.replaceChildren();
    const card=addText(box,"div","","source-detail");addText(card,"h3",source.title||source.source_id||"Legal source");
    const fields=[["Official reference",source.notification_reference],["Notification date",source.notification_date],["Confirmed publication date",source.publication_date],["Recorded electronic publication",source.recorded_electronic_publication_date],["Source review",source.verification_status],["Document recorded",source.document_file]];
    fields.forEach(([label,value])=>addText(card,"p",label+": "+pretty(value)));
    const review=source.human_review||{};addText(card,"p","Human review: "+pretty(review.status));
    if(review.reviewer)addText(card,"p","Reviewer: "+pretty(review.reviewer));
    const schedules=Array.isArray(source.commencement_schedule)?source.commencement_schedule:[];
    if(schedules.length){addText(card,"h3","Recorded commencement schedule");schedules.forEach(item=>addText(card,"p",pretty(item.trigger)+" · Provisions: "+pretty(item.provisions)));}
    addText(card,"p","A VERIFIED status records reviewer confirmations. It does not mean the software independently establishes legal accuracy.");
  }catch(error){showMessage("sourceMessage","Could not load source information: "+error.message);}
}
async function loadHistory(){
  hideMessage("historyMessage");const table=byId("historyTable");table.replaceChildren();
  try{
    const data=await getJson("/assessments");const records=Array.isArray(data.assessments)?data.assessments:[];renderOverviewHistory(records);
    byId("assessmentCount").textContent=data.count??records.length;byId("historyCount").textContent="Saved reports: "+(data.count??records.length);
    if(!records.length){const row=table.insertRow();const cell=row.insertCell();cell.colSpan=6;cell.textContent="No reports have been saved yet.";return;}
    records.forEach(record=>{
      const row=table.insertRow();const req=record.request||{};const result=record.result||{};const facts=req.company_facts||{};
      row.insertCell().textContent=facts.company_name||"Business assessment";
      row.insertCell().textContent=result.title||req.provision_id||"Assessment";
      row.insertCell().textContent=req.assessment_date||result.assessment_date||"—";
      row.insertCell().appendChild(makeTag(result.legal_state));
      row.insertCell().textContent=result.verification_status||"Not recorded";
      const action=row.insertCell();const button=addText(action,"button","Open report","view-btn");button.addEventListener("click",()=>viewAssessment(record));
      const remove=addText(action,"button","Delete","view-btn");remove.addEventListener("click",async()=>{if(!confirm("Delete this saved assessment?"))return;try{await getJson("/assessments/"+encodeURIComponent(record.assessment_id),{method:"DELETE"});await loadHistory();}catch(error){showMessage("historyMessage",error.message);}});
    });
  }catch(error){byId("assessmentCount").textContent="—";byId("historyCount").textContent="Could not load saved reports.";showMessage("historyMessage","Report history error: "+error.message);const row=table.insertRow();const cell=row.insertCell();cell.colSpan=6;cell.textContent="Saved reports could not be loaded.";}
}
function viewAssessment(record){
  const request=record.request||{};const facts=request.company_facts||{};lastCompanyName=facts.company_name||"Previous assessment";
  updateResult(record.result||{},request,lastCompanyName);
  byId("assessment").scrollIntoView({behavior:"smooth"});showMessage("successMessage","Previous report opened. This is a saved result, not a new assessment.");
}
byId("refreshSources").addEventListener("click",loadSources);byId("refreshHistory").addEventListener("click",loadHistory);
byId("provision").addEventListener("change",updateAssessmentMode);
document.querySelectorAll(".nav a").forEach(link=>link.addEventListener("click",()=>{document.querySelectorAll(".nav a").forEach(item=>item.classList.remove("active"));link.classList.add("active");}));
const now=new Date();byId("assessmentDate").value=[now.getFullYear(),String(now.getMonth()+1).padStart(2,"0"),String(now.getDate()).padStart(2,"0")].join("-");
updateAssessmentMode();



