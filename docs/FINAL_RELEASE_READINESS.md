# RogueTrace V1.2: final release readiness

Checked on 27 December 2026. Statuses: **Complete** (checked, with the evidence named), **Pending** (a step remains), **Blocked** (needs the owner's rights), **Not applicable**.

> All reported results are simulated. No real OLT, ONU or production PON network was used.

**In short:** the code on `main` is tested and passes. The release waits for three steps by the owner: merge PR 7, push the two tags, publish the release.

## 1. Code version and commit

| Item | Status | Evidence |
|---|---|---|
| Version number 1.2.0 | Complete | `pyproject.toml` |
| V1.2 code on `main` | Complete | PR 6 merged as `252165072c45f92439bcf56c9f81046018bde536` |
| Finalization (documents, demo, one dashboard caption, workflow) | Pending | [PR 7](https://github.com/kethanareddytukiakula/RogueTrace/pull/7), not merged |
| Method, settings and results unchanged since PR 6 | Complete | No difference under `results/` or in the method's code |

## 2. Branches and tags

| Item | Status | Evidence |
|---|---|---|
| Finalization branch | Complete | `docs/roguetrace-v1.2-finalization`, from `main` at `2521650` |
| Tag `v1.0.0` at `05b3cd9` | Blocked | No tag exists on GitHub. The commit is the merge of PR 1. The push from the work environment was refused (HTTP 403) |
| Tag `v1.2.0` | Pending | Must point at the merge commit of PR 7, which does not exist yet |
| GitHub release V1.2.0 | Pending | Needs the tag. Title and notes are ready |

The default branch on GitHub is not `main`, and `main` has no branch protection. Choose `main` explicitly.

## 3. Test results

| Run | Status | Result |
|---|---|---|
| Full suite on `main` (`2521650`), local | Complete | 389 collected: 381 passed, 8 skipped, 0 failed |
| Full suite on the finalization branch, local | Complete | 402 collected: 394 passed, 8 skipped, 0 failed |
| Lint or type checks | Not applicable | None are configured. An informal `ruff` pass (rules F, E9) reported 12 minor findings such as unused imports; `compileall` passed |
| Report tables, alarm study and figures rebuilt from committed data | Complete | Identical to the committed files, byte for byte |
| First seed of the "same limits" study run again | Complete | All 140 trials identical to the committed rows |
| `results/v1.0` untouched | Complete | SHA-256 values equal those at `05b3cd9` |

Local environment: Linux, Python 3.13.18, NumPy 2.5.5, SciPy 1.18.1, pytest 9.2.0. Command: `pytest`, split by test file into four parallel parts.
The 8 skipped cases ask how a fault obeys commands where that has no meaning.

## 4. GitHub Actions

| Item | Status | Evidence |
|---|---|---|
| Run on `main` | Complete | [Run 52068128040](https://github.com/kethanareddytukiakula/RogueTrace/actions/runs/52068128040), commit `2521650`, success on Ubuntu and Windows with Python 3.11 and 3.13. Each job: 379 passed, 8 skipped, 2 run separately |
| Two exact V1.0 rows, information only | Complete | Both pass on Ubuntu. **On Windows both fail with 3.11 and one fails with 3.13.** V1.0 depends on rounding; the owner decided that this does not block |
| Run on PR 7 | Pending | See the checks on [PR 7](https://github.com/kethanareddytukiakula/RogueTrace/pull/7/checks) |
| Run on `main` after PR 7 | Pending | Starts by itself on the merge, because PR 7 adds pushes to `main` as a trigger |

The run on `main` was started by hand, since the workflow ran only for pull requests until now. The run of PR 6 tested its feature branch and is not counted here.

## 5. Documentation

| Item | Status | Evidence |
|---|---|---|
| README | Complete | Local links and diagrams checked. Linux commands run by hand; installation commands also run by the workflow on both systems |
| Technical report, source | Complete | `docs/report/REPORT.md`; numbers compared with `results/v1.2/` |
| Technical report, PDF | Complete | `docs/report/RogueTrace_V1.2_Final_Technical_Report.pdf`, 23 pages, every page looked at |
| Release notes, changelog, status | Complete | `docs/RELEASE_NOTES_v1.2.0.md`, `docs/CHANGELOG.md`, `docs/EXECUTION_STATUS.md` |

## 6. References

| Reference | Status | Finding |
|---|---|---|
| [3] G.984.3 | Complete | Edition 01/2014 with Amendments 1 (03/2020) and 2 (11/2025), in force on the ITU-T page |
| [4] G.987.3 | Complete | Edition 3.0, 05/2025. Annex F confirmed from the table of contents; its text was not read |
| [9] Lindley, [14] Rabiner | Complete | Volume, issue, pages and DOI confirmed with Crossref |
| [15] Dawid | Pending, manual look | Pages 278–292 confirmed by JSTOR and the author's own list. Crossref gives only the first page and the publisher's page could not be opened |
| [10] Chaloner and Verdinelli | Pending, manual look | DOI confirmed. Pages 273–304 could not be confirmed again from an independent record |
| [1], [2], [5]–[8], [11]–[13], [16]–[20] | Complete | Confirmed with ITU-T, patent registers, Crossref, arXiv, PMLR or library records. The flyer [2] carries only a copyright year |

## 7. Dashboard

| Item | Status | Evidence |
|---|---|---|
| Start with `streamlit run roguetrace/dashboard/lab.py` | Complete | Run on Linux in a real browser |
| All five tabs, all studies and scenario groups | Complete | No exception and no page error |
| Batch run, CSV, JSON and log downloads | Complete | Files downloaded and saved |
| True cause hidden by default | Complete | Appears only after *Show the true cause*, or in the experiment table, which is labelled as an evaluation view |
| Six demo cases | Complete | Same results as `demo/expected.json` |
| Opened by hand on Windows | Pending | Automated tests cover it there; nobody has looked at it in a Windows browser |

## 8. Demonstration

Complete. [demo/README.md](../demo/README.md) has the cases, [demo/SCRIPT.md](../demo/SCRIPT.md) the five-minute talk. Check before presenting: `python demo/run_demo.py --check`.
The talk has not been timed with a speaker.

## 9. Experimental summary

Simulated, 1,000 core trials per size. V1.0.1 in brackets.

| | 16 ONUs | 32 ONUs | 64 ONUs |
|---|---|---|---|
| Correct | 78.3% (53.5%) | 75.8% (53.4%) | 65.7% (53.0%) |
| Right decision | 71.1% (36.6%) | 66.7% (38.0%) | 55.6% (34.6%) |
| False identification | 0.1% (5.4%) | 0.0% (6.3%) | 0.1% (4.4%) |
| Inconclusive | 21.6% (41.1%) | 24.2% (40.3%) | 34.2% (42.6%) |
| Healthy ONU-seconds lost | 27 (205) | 66 (288) | 67 (313) |
| Seconds to finish | 274 (124) | 322 (122) | 367 (105) |

## 10. Known limitations

- Attackers that watch the tests make it name a wrong ONU in 35%, 56% and 57% of attack cases, more often than V1.0.1.
- Rogues that ignore commands are named in at most 2% of cases in the main study.
- At 128 ONUs it is correct in 51% of cases and finds almost no intermittent rogues.
- It takes 2.2 to 3.5 times as long as V1.0.1.
- One fault at a time, and a simulator that shares many assumptions with the model.

## 11. Production readiness

**Not production-ready.** No real hardware, no recorded traffic, no check against a vendor's OLT and no security review of a deployment. The attack results alone rule out automatic action against a customer.
It is ready to be shown and cited as a simulated research prototype.

## 12. Remaining manual actions

1. **Review and merge PR 7** into `main`, after its checks are green.
2. **Tag V1.0.0** in a clone of the repository:

   ```
   git fetch origin
   git tag -a v1.0.0 05b3cd9 -m "RogueTrace V1.0.0"
   git push origin v1.0.0
   ```

3. **Wait for the run on `main`** in [Actions](https://github.com/kethanareddytukiakula/RogueTrace/actions/workflows/tests.yml) and check that it is green for the merge commit of PR 7.
4. **Tag V1.2.0.** Replace `<merge-commit>` with that commit, shown on the PR 7 page after merging:

   ```
   git fetch origin
   git log -1 --oneline <merge-commit>
   git tag -a v1.2.0 <merge-commit> -m "RogueTrace V1.2.0"
   git push origin v1.2.0
   ```

5. **Publish the release** at [Releases, new](https://github.com/kethanareddytukiakula/RogueTrace/releases/new): choose tag `v1.2.0`, title `RogueTrace V1.2.0: disruption-aware rogue ONU localisation (simulated)`,
   paste [RELEASE_NOTES_v1.2.0.md](RELEASE_NOTES_v1.2.0.md) and attach the PDF.
6. **Look at references 10 and 15** on the publishers' pages.
7. Optional: make `main` the default branch and protect it.

Never move or overwrite a tag that has been pushed.
