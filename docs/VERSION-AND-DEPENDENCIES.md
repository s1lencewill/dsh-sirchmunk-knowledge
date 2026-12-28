# Version and dependencies

**Version:** `0.1.6` — *Windows personal knowledge-base Q&A, based on Sirchmunk, no embedding-model
branch, verifiable provenance.* See [release validation](RELEASE-VALIDATION.md) for the checks applied to each archive.
Original code is Apache-2.0 (LICENSE and NOTICE). Third-party components retain their own terms.

## What is in the package

| Path | What it is | Runtime-required |
|---|---|---|
| `lib/index.js`, `lib/*.js` | the built DSH plugin (host half) | yes |
| `lib/browser.js` | the built browser bundle (source card) | yes |
| `ui/source-card.js` | the hand-written source of the browser bundle | for review |
| `engine/*.py` | the local knowledge service and its worker | yes |
| `engine/requirements.in`, `engine/requirements-win-py313.lock` | the pinned Python set (97 distributions) | yes |
| `cordis.patch.yml` | the DSH bundle patch that inserts the plugin | yes |
| `RELEASE-MANIFEST.json` | exact file list, hashes, dependency metadata and source provenance; integrity, not a signature | yes |
| `trial/*.mjs` | `install` / `doctor` / `start` / `stop` | yes |
| `tools/rga/` | the AGPL patch applied to rga, and its build notes | for the runtime step |
| `samples/` | the self-made synthetic sample library | yes (default library) |
| `docs/QUICKSTART.md`, `docs/LIMITATIONS.md`, `docs/RUNTIME-BUILD.md`, this file | user documentation | yes |
| `THIRD-PARTY-NOTICES.md`, `LICENSE`, `NOTICE`, `VERSION` | licence inventory, original-code license, attribution, and the contents note | yes |

**Not in the package, on purpose:** the container runtime (it carries an AGPL-licensed modified `rga.exe` and
the GPL packages `igraph` and `leidenalg` — see `THIRD-PARTY-NOTICES.md`), any credential, any session log,
any `.local/` development data, the development `.venv`, and the test suite.

## Runtime requirements

| Component | Version | Provided by |
|---|---|---|
| Windows | 10/11 with AppContainer support | the user |
| Node.js | ≥ 24 | the user |
| DSH (`@deepseek-ai/dsh`) | 0.2.x from `0.2.2-rc.1`, 0.3.x from `0.3.0-rc.1`, or 0.4.x from `0.4.0-rc.1` | the user |
| Python | Windows x64 CPython **3.12.x or 3.13.x** | the user |
| Python packages | the pinned lock (97 distributions, `sirchmunk==0.1.0` among them) | the user, from the lock |
| Model provider | any OpenAI-compatible route DSH is configured for | the user's credential store |

The desktop app bundles its own DSH runtime. Check that runtime and the Web CLI separately.
Both SDK peers accept `>=0.2.2-rc.1 <0.3.0-0 || >=0.3.0-rc.1 <0.4.0-0 || >=0.4.0-rc.1 <0.5.0-0`. The 0.3 and 0.4 lines each start at their first release candidate. The build uses SDK `0.4.0-rc.1`.
`scripts/build-identity.mjs` checks the installed build SDK against the declared range.
`trial/host-dependencies.mjs` checks the selected host before binding any peers.
`tests/version-range.test.mjs` compares these checks with the host's SemVer prerelease rules.

## Package contents, checked against the runtime

Every file the running system reads is inside the package. There is no dependency on the directory the
package was built in: `engine/service.py` resolves its own project root from its own location, the DSH profile
points at the instance's `app/` directory through a junction that is created at install time, and the
instance's own `data/` holds the runtime and the libraries. `doctor` checks this list by presence:

- protocol text — compiled into `lib/index.js`, so it cannot be "missing" separately;
- browser card — `lib/browser.js`, declared as `exports["./client"].default`;
- service modules — `engine/service.py` plus its siblings;
- configuration template — `cordis.patch.yml`, copied and rewritten per instance;
- build patch — `tools/rga/cache-path-fallback.patch`, needed only by the runtime step.

## Third-party components

See `THIRD-PARTY-NOTICES.md` for the full inventory (component, version, source, licence, evidence path) and
for the obligations that attach to each copyleft component. Summary of the licences among the 96 pinned
Python distributions: 35 MIT, 25 BSD-3-Clause, 15 Apache-2.0, 2 BSD-2-Clause, and one each of MIT-0,
MIT-CMU, ISC, PSF-2.0, MPL-2.0, MPL-2.0 AND MIT, and several dual/multi expressions — plus three components
that need a decision before any redistribution:

| Component | Version | Licence | Where it ends up |
|---|---|---|---|
| `rga` (ripgrep-all), with a local patch | 0.10.9 | **AGPL-3.0-or-later** | container runtime only (not shipped) |
| `igraph` | 1.0.0 | **GPL v2** | container runtime only (not shipped) |
| `leidenalg` | 0.12.0 | **GPL-3.0-or-later** | container runtime only (not shipped) |
| `kreuzberg` | 5.0.0rc3 | **Elastic-2.0 (ELv2, not open source)** | pruned from the runtime today; would enter it if the DocumentExtractor path were re-enabled |

`kreuzberg` is the latent one: its code is pruned now, so it is not conveyed, but re-enabling that path puts
an ELv2 dependency back into the bundle.

## Build and verification

The package ships built artifacts. To rebuild from source: `npm run build` (TypeScript + the browser bundle)
and `npm run verify:all` (the full offline gate). Neither is needed to run the trial.
