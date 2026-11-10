# Saudi HR operational opportunities — research notes

Date: 2026-11-11. Status: **working hypotheses**, written to decide what HRFlow should build next. Nothing
here is a survey result or a ranking of HR workloads, and nothing here is legal advice.

## How to read this document

Every statement is tagged with the kind of evidence behind it:

| Tag | Meaning |
|---|---|
| **[Official]** | Read on a page of the government body concerned during this research. |
| **[Secondary]** | Law-firm notes, payroll-provider help pages, news. Often right, sometimes outdated or contradictory. |
| **[Vendor]** | A software vendor describing its own product (marketing). Shows what is advertised, not what works. |
| **[Hypothesis]** | Our own reasoning about how HR teams work. Not confirmed by any practitioner yet. |
| **[Engineering]** | A design assumption made in HRFlow. |

Limits of this research round: four web searches were planned and three completed (the search tool reached
its usage limit). **No official Mudad or Muqeem page was read**, no practitioner was interviewed, and no real
export file from any platform was examined. Those gaps are listed again under *Validation plan*.

## What was found

### Platforms

* **Qiwa** — the Ministry of Human Resources and Social Development's platform for employer services; the
  HRSD site lists a *Contract Management* service and an *Employee Transfer* service **[Official]**
  ([HRSD contract management](https://hrsd.gov.sa/en/ministry-services/services/https/authqiwasa/ar/sign),
  [HRSD employee transfer](https://www.hrsd.gov.sa/en/ministry-services/services/employee-transfer)).
  Law-firm notes describe employers creating contracts on Qiwa that the employee approves electronically, and
  say contract registration that used to be split between platforms was unified under Qiwa **[Secondary]**
  ([Clyde & Co](https://www.clydeco.com/zh/insights/2023/05/electronic-employment-contracts-through-qiwa),
  [Al Tamimi](https://www.tamimi.com/news/saudi-arabia-latest-development-regarding-electronic-employment-contracts),
  [Ius Laboris](https://iuslaboris.com/insights/electronic-employment-contracts-in-saudi-arabia-what-has-changed/)).
* **GOSI** — the employer FAQ states a maximum contributory wage of SR 45,000 and says the Regulations may
  change it **[Official, possibly outdated]**
  ([GOSI employer FAQ](https://www.gosi.gov.sa/GOSIOnline/FAQ_Employer&locale=en_US)). GOSI publishes a user
  guide for a *Monthly wage update* service that lets an employer update contributors' wages directly or
  through an Excel file **[Official]**
  ([GOSI monthly wage update guide](https://cmsgosi.gosi.gov.sa/sites/en/eServices/Documents/Monthlywageupdateen.pdf)).
  Several payroll-provider pages describe the contributory wage as basic wage plus housing allowance; they
  **disagree** with each other on the minimum wage base and on how housing provided in kind is valued
  **[Secondary, inconsistent]** (for example [Zoho Payroll help](https://www.zoho.com/en-sa/payroll/help/employer/social-security/gosi.html),
  [RemotePass help](https://help.remotepass.com/en/articles/11390159-how-gosi-contribution-is-calculated-in-ksa)).
* **Mudad / wage protection** and **Muqeem** — only vendor and blog descriptions were seen **[Vendor]**. No
  official page was read in this round.

### What vendors already sell

Saudi HR suites advertise direct connections to government platforms: Jisr lists GOSI, Mudad and Muqeem
integrations, with Qiwa shown as upcoming on one of its pages; competitors describe similar coverage and
dispute each other's depth **[Vendor]**
([Jisr integrations](https://jisr.net/en/why-jisr/integration-with-government-systems-and-platforms),
[Jisr Mudad](https://jisr.net/en/mudad-integration),
[Wafeq comparison](https://www.wafeq.com/en-sa/business-hub/for-business/best-hr-management-software-in-saudi-arabia),
[greytHR on Jisr alternatives](https://www.greythr.com/middle-east/alternatives/jisr/)).
Vendor blogs repeat one theme: the salary in the contract, the payroll file and the insurance wage have to
agree, and mismatches cause trouble **[Vendor]**. One blog adds a dated rule about which contracts count for
Saudisation; it was **not verified** and is not relied on here.

**Conclusion for positioning.** Companies that run one of these suites, fully configured, get the
comparison inside the suite. HRFlow's opening is elsewhere **[Hypothesis]**: companies that keep their
employee master and payroll in spreadsheets or in a system without those connections, groups with several
establishments on different tools, and any team that wants to check its own exports without giving a
third-party cloud service access to them. This is a hypothesis about a segment, not a measured market.

## Opportunities

Implementation complexity is relative to the code that exists today. "Built" means built in this branch.

### 1. Reconciling employee records between systems — **built (HRFlow Reconcile)**

| | |
|---|---|
| HR role | HR officer / payroll officer / government-relations officer in a company without a fully integrated suite **[Hypothesis]** |
| Manual workflow today | Download or export a list from each system, paste into one workbook, VLOOKUP by ID, eyeball the differences, keep a side list of what to fix where **[Hypothesis]** |
| Inputs | Employee master, payroll workbook, exports the company is authorised to download |
| Outputs | Differences per employee with each source's value, per-source action lists, corrected copies of company files, unresolved list, decision history |
| Existing alternatives | Integrated suites **[Vendor]**; spreadsheets |
| Offline solution | `Data Reconciliation` in this branch — see `docs/operations/PRODUCT_SPEC.md` |
| Constraints | No official file layout is assumed; the user maps and confirms columns. Pay definitions are compared only when the user gives them the same meaning. |
| Evidence strength | Need: **medium** (vendors sell "integration" as the answer to exactly this mismatch; no practitioner confirmation). Our solution fit: **unverified with real files.** |
| Complexity | Done for the first slice |
| Validation plan | Five HR practitioners run it on their own exports (on their PCs); we collect only: column headers they see, time taken, differences found that mattered, differences that were noise. |

### 2. Follow-up of administrative actions on government platforms — **not built**

| | |
|---|---|
| HR role | Government-relations officer / HR officer **[Hypothesis]** |
| Manual workflow today | A tracking spreadsheet of who needs what (contract to authenticate, record to update, permit to renew) and when **[Hypothesis]** |
| Inputs | The action lists HRFlow already produces; dates from the user's own files (document expiry) |
| Outputs | A dated list per platform with status, evidence reference, next step |
| Existing alternatives | Suites with reminders **[Vendor]**; spreadsheets; the platforms' own notifications |
| Offline solution | Reuse the shared case engine and inbox: an "operation" whose cases are checklist items from user-defined templates |
| Constraints | **No procedure template may be shipped as fact.** Any template describing a platform procedure needs source, effective date, version, scope and last review date, and is marked "needs validation" until someone checks it against the official page. No portal automation, no credentials. |
| Evidence strength | **Low** — plausible, unconfirmed |
| Complexity | Medium (the case engine, follow-up label, due date and inbox exist; templates and checklists do not) |
| Validation plan | Ask the same practitioners what they track today and in what tool; only build if at least three describe a list HRFlow's case model could replace. |

### 3. Onboarding and offboarding checklists — **not built**

| | |
|---|---|
| HR role | HR officer / HR coordinator **[Hypothesis]** |
| Manual workflow today | Checklist documents, e-mail threads, asset spreadsheets **[Hypothesis]** |
| Inputs | Employee record, the company's own checklist |
| Outputs | A per-employee package: what was collected, what is outstanding, handover list |
| Existing alternatives | Every HR suite has onboarding **[Vendor]**; this is the most crowded area |
| Offline solution | Checklist operations on the shared case engine |
| Constraints | No calculation of end-of-service or other entitlements without verified rules and complete inputs; no disabling of accounts; HRFlow records, people act |
| Evidence strength | **Low**, and the differentiation is weakest here |
| Complexity | Medium |
| Validation plan | Lowest priority; revisit only if practitioners ask for it unprompted. |

### 4. Evidence packages for audits and inspections — **not built**

| | |
|---|---|
| HR role | HR manager / compliance officer **[Hypothesis]** |
| Manual workflow today | Collect files from shared folders, build an index by hand **[Hypothesis]** |
| Inputs | Local files the user selects, a required-documents template |
| Outputs | An indexed folder with checksums, a list of what is missing |
| Existing alternatives | Document-management systems; manual folders |
| Offline solution | Reuse the package writer (manifest, checksums, verification) from the closing and reconciliation packages |
| Constraints | No invented evidence, signatures or stamps; no claim that a package proves compliance |
| Evidence strength | **Low** |
| Complexity | Low to medium (the manifest and verification machinery exists) |
| Validation plan | Ask what an inspection request actually listed last time; build a narrow template only from real requests. |

### 5. Payroll and attendance exceptions — **built in 1.2 (Monthly Operations)**

Already delivered and validated on synthetic data (`docs/operations/QA_REPORT.md`, part 1). Its cases now
appear in the shared Operations Inbox next to reconciliation cases.

## Recommended order (to be confirmed by validation)

1. Put **Reconcile** in front of practitioners with their own files (highest evidence, already built).
2. **Follow-up desk** (2) only in the narrow form "track the action lists Reconcile produced" — it reuses
   what exists and needs no procedural claims.
3. **Evidence packages** (4) if inspections come up in the interviews.
4. **Onboarding/offboarding** (3) last.

## Open questions that block any regulatory template

* Current, official wording of what the insurance wage base includes, its minimum and cap, and the in-kind
  housing rule — sources seen disagree. HRFlow therefore ships **no** such rule; the optional comparison
  "registered wage = basic + housing" is the user's own switch, off by default, labelled as theirs.
* What the platforms' export files actually contain (column names, identifier formats, date formats,
  Hijri or Gregorian). Until real, authorised samples are seen, HRFlow uses descriptive source types and
  user-confirmed mappings only.
* Whether practitioners can export full employee lists from each platform at all, and in which format.
