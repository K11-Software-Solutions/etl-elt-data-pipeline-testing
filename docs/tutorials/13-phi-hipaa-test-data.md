# 13 · PHI and HIPAA-aware test data

> **Goal:** test a healthcare pipeline without exposing real patient data, and add privacy checks to your test plan.
>
> This chapter is practical QA guidance, not legal advice. Your company's privacy and compliance team decides the rules.

## What PHI is

In the US, **HIPAA** protects **PHI** (protected health information): health information that can be linked to a person. The HIPAA "Safe Harbor" de-identification method lists 18 kinds of identifiers that must be removed, including names, addresses smaller than a state, dates (except the year) directly related to a person such as birth or service dates, phone numbers, email addresses, Social Security numbers, **medical record numbers, health plan beneficiary numbers**, account numbers and full-face photos.

A claims file is full of PHI: member ids, dates of service, diagnosis and procedure codes, providers, amounts. Treat any copy of production claims data as PHI.

## Rules of thumb for test data

1. **Prefer synthetic data.** Generate it from rules, like `pipeline/generate_data.py`. It has the right *shape* (formats, distributions, edge cases) and no real people. That is all this repo uses: ids are sequence numbers, and there are no names, birth dates, addresses or diagnosis codes.
2. **If you must start from production data**, it must be de-identified or masked by an approved process *before* it reaches a test environment, and test environments must be secured like production if they hold PHI.
3. **Keep relationships when masking.** Replace `member_id` consistently (the same input always gives the same fake id), or your joins and orphan tests stop meaning anything.
4. **Shift dates consistently** (for example every date for a member moved by the same random number of days), so intervals and SCD history still make sense.
5. **Plant edge cases on purpose** (late records, duplicates, bad codes), which production samples rarely contain when you need them.
6. **Minimum necessary:** a test needs columns and shapes, rarely real values.

## Privacy checks to add to the test plan

From the guide's Part B list: *no PHI in logs or notifications*.

| Check | How |
|---|---|
| No PHI in job logs | Search the logs of a test run for member ids, claim ids, dates of birth patterns; fail the build if found |
| Notifications carry counts only | The "load finished" message has counts and run id, never member data |
| Reject files are protected | Rejected rows still contain PHI; check where they go and who can read them |
| Test environment access | Only the people who need it; no PHI copied to laptops or tickets |
| Defects and screenshots | Bug reports use synthetic or masked examples |
| Dashboard row-level security | A user sees only their organisation's data |

In this repo, the pipeline's printed output contains only counts, and `load_audit` contains only counts and file names. A simple automated check you could add: run the pipeline, capture its output, and assert that no string matching `M\d{7}` (a member id) appears.

## On AWS, briefly

AWS offers a **Business Associate Addendum (BAA)**; only HIPAA-eligible services may hold PHI under it, and the customer is still responsible for configuring them securely. Typical controls a tester can check: S3 buckets encrypted and not public, KMS keys, IAM least privilege, CloudTrail enabled, and no PHI in CloudWatch logs.

## In an interview

> "For test data I start from synthetic data generated with a fixed seed, so runs are repeatable and there's no PHI. When we need production-like volume or patterns, we use data that has been de-identified by an approved process, with consistent masking so keys still join. And privacy is part of the test plan: I check logs, notifications and reject files for PHI, and test row-level security on the dashboards."

**Previous:** [12 · Mapping to AWS](12-aws-mapping.md) · **Next:** [14 · CI with GitHub Actions](14-ci-github-actions.md)
