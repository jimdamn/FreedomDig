# Candidate sources (none is usable until confirmed in audit/access_manifest.json)

Non-public portals and enclaves (CCW/VRDC, Do Not Pay) cannot be queried by agents. The human runs those queries and exports only suppressed aggregates to `inputs/`.

| id | Source | Access | Notes |
|---|---|---|---|
| usaspending | USAspending.gov API (DATA Act obligations, outlays, awards, subawards) | public | api.usaspending.gov; reporting lag for latest FY |
| sam_awards | SAM.gov Contract Awards API (replaced FPDS) | public, API key | api.sam.gov |
| sam_entity | SAM.gov entity registrations, exclusions, subaward data (FSRS retired Mar 2025) | public, API key | api.sam.gov |
| fiscaldata | Treasury Fiscal Data API | public | api.fiscaldata.treasury.gov |
| fac | Federal Audit Clearinghouse API | public, API key | api.fac.gov |
| paymentaccuracy | PaymentAccuracy.gov | public | improper payment rates (REPORTED) |
| donotpay | Do Not Pay | non-public | human-run only |
| leie | HHS-OIG LEIE | public | oig.hhs.gov downloadable file |
| cms_lists | CMS Revoked Providers, Preclusion List, Medicare Opt-Out | public | data.cms.gov |
| cms_cert_perm | CMS CERT (Medicare FFS) and PERM (Medicaid) reports | public | base rates, REPORTED context only |
| cms_puf | CMS public use files: Provider Utilization and Payment, Part D prescribers, Open Payments | public | data.cms.gov, openpaymentsdata.cms.gov |
| cms_ccw | CMS claims and T-MSIS/TAF via CCW/VRDC | non-public | DUA required; human-run |
| dod_budget | DoD budget justification books | public | comptroller.defense.gov |
| gao_weapons | GAO Weapon Systems Annual Assessment (SARs ended after FY2023, 10 U.S.C. § 4351) | public | gao.gov |
| dodig | DoD-IG reports and compendium of open recommendations | public | dodig.mil |
| dod_fs_audit | DoD financial statement audit results | public | |
| gao | GAO High-Risk List, duplication reports, open recommendations, GAO-15-593SP, GAO-24-105833 | public | gao.gov |
| oversight | Oversight.gov | public | all OIG reports |
| hhsoig | HHS-OIG Semiannual Reports, Strike Force takedowns | public | |
| doj | DOJ False Claims Act statistics and press releases | public | justice.gov |
| prac | PandemicOversight.gov; SBA OIG; PPP/EIDL loan-level data | public | |
| cbo | CBO | public | cbo.gov |
| opencorporates | OpenCorporates; state corporate registries | public, API key | |
| irs990 | IRS Form 990 e-file data | public | |
| edgar | SEC EDGAR | public | data.sec.gov (needs descriptive User-Agent) |
| fec | FEC API | public, API key | api.open.fec.gov; pass 2 only |
| lda | LDA lobbying disclosures | public | lda.gov API; pass 2 only |
| inputs | Files the human places in `inputs/` | as labeled | hash into sources.csv before use |
