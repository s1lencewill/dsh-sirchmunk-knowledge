# Changelog

## 0.1.6

- Support DSH 0.4.x from 0.4.0-rc.1 and retain the existing 0.2.x and 0.3.x host ranges.
- Write the title model in the auxiliary slot for 0.4 trial profiles while preserving legacy host settings.
- Register the two knowledge message source types through the DSH 0.4 type entry point.

## 0.1.5

- Restore the citation and reading position when returning from extended reading in the source panel.
- Make long excerpts easier to read with persistent controls and clearer source details.
- Simplify PDF selection and batch previews in the knowledge library.

## 0.1.4

- Add support for standard Windows x64 CPython 3.12 alongside 3.13 using the shared dependency lock. The AppContainer build now selects the matching DuckDB binary for both standalone Python and Conda.
- Check the interpreter and runtime before installation and startup. Switching Python versions keeps the previous runtime for rollback.
- Rebuild the AppContainer runtime when upgrading, including on Python 3.13. Pass the matching interpreter and runtime together to the installer.

## 0.1.3

- Support DSH 0.3.x starting with 0.3.0-rc.1, including the bundled desktop host. Keep compatibility with DSH 0.2.x from 0.2.2-rc.1.
- Fix the library list in the service status command. It now verifies the installed build and runtime, sends the matching build ID, and reports when a workspace query fails.
- Upgrade the plugin and its knowledge service together, then restart the active hosts. Existing libraries and settings are preserved.

## 0.1.2

- Open a document from a post-search title lead with **读取此文**. The source panel shows the verified text and location. Reading another window uses the local read service. Revisiting an open window adds no search or model request.
- Show neighbouring text around verified first hits and use same-document passages to distinguish measured reactions from control experiments. Unread titles are kept separate from answer citations.

## 0.1.1

- Show progress, completion time, and actionable errors when checking a MinerU provider. The cloud check reports whether a token is configured. Token validity is confirmed by an actual request.
- Supplement retrieval with verified local excerpts when indexed evidence is incomplete or a DEEP worker exits without a result. Preserve the underlying failure when no local excerpt matches, and honor cancellation.

## 0.1.0

- Select the session library before sending the first message. Browse documents from the knowledge library and inspect excerpts and verified PDF pages beside the answer.
- Build a local library from Markdown and PDF. For selected PDFs, preview compatible existing results or opt in to MinerU enhancement. The interface shows the available backend, result provenance and upload scope.
- Preserve fallback retrieval from locally located primary-source passages when the engine's candidate set is incomplete. Retrieval and answer quality still depend on coverage and evidence.
- Fix the reproduced DEEP worker failure in which a large ReAct observation hit the 64 KiB request gate and the error handler failed before writing the result. DEEP now fits whole observation lines within the existing gate. A request that cannot fit retains a structured rejection.
- Keep the staged runtime and plugin build identities checked during install and upgrade. The runtime is prepared separately from the pinned source and tool paths.

## 0.1.0-alpha.4 — preparation (2026-10-10)

Cumulative review snapshot: query lifecycle recovery and cancellation, v4 closing context, source/answer citation contracts, source workspace reliability and layout, manual auto-open preference, library onboarding and per-library catalogues, library selection/defaults and previewed updates. No clean Windows or full retrieval-quality claim. The snapshot derives from an allowlisted working tree, not a previously published alpha.3 package.
