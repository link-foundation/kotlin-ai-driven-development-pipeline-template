# Run the pipeline from a Kotlin subdirectory

1. Keep the actual Gradle project in `kotlin/`, including its wrapper,
   settings, locks and verification metadata. A coordinating Gradle build can
   include existing Kotlin projects when relocation would disrupt consumers.
2. Copy [kotlin-quality.yml](../.github/workflows/kotlin-quality.yml) to the
   repository-root `.github/workflows/` directory. Put the template's
   `scripts/` and pipeline tests under `kotlin/`, then adapt the
   [caller](../examples/monorepo/kotlin.yml).
3. Override `fast-tasks` and `test-tasks` to match the enabled Gradle targets.
   Add exact paths for included builds outside `kotlin/`, shared build inputs,
   and fixture directories to `additional-paths`. Paths are relative to the
   repository root, one per line.
4. Require the caller's **quality / Pipeline Status** check. Keep native, iOS,
   Android, Wasm or other target jobs that need a different SDK or runner in the
   caller and include them in the repository's required checks.

Unrelated changes leave the terminal Kotlin status green and skip Gradle.
Changing the Kotlin project, a shared input or a workflow runs the relevant jobs.
Set `versioning: true` if this project uses the template's root-level
`version=MAJOR.MINOR.PATCH` and its own `.changeset/` directory. Set
`build-docker: true` with the repository-root
[download action](../.github/actions/download-artifact/action.yml) installed at
`.github/actions/download-artifact/action.yml` and only when the project has a compatible `stageRuntime`
task and Dockerfile. The reusable workflow uses read permissions. Keep
publishing in the parent repository's release workflow and share its writer
concurrency group across all languages.

For UI, the existing Kotlin parser, renderer and Compose example are published
from separate source directories. The coordinating `./kotlin` build should
preserve their public coordinates and tests, including the shared parser,
renderer, design token and case-study fixtures. Keep the existing Android and
iOS runners while moving their entry points.

For aggregate tasks such as `allTests`, set `test-report-directories` to one
project-relative path per line, for example `build/test-results/jvmTest` and
`build/test-results/jsNodeTest`. For individual tasks the workflow infers
these paths, including module prefixes. It removes previous TEST XML before
running Gradle, requires a non-skipped test and no failures or errors per
directory, and uploads diagnostics even on failure. Keep publishing out of
`fast-tasks` and `test-tasks`. Only pre-task plugin lookup failures get one
second attempt against repo1. The Kotlin multiplatform plugin resolves
directly to the implementation at the requested version on both attempts.

Grant the quality caller `actions: read` to verify previous runs. On PR
synchronization, only additions under repository-root `dev/log/` can reuse a
successful build of the previous head on the same PR, base and workflow.
The base must already be included and the tested merge must match the new
head. Metadata checks, commit scanning and documentation checks retain the
full comparison. Missing history or API errors select normal checks.

To enable automatic runner recovery in a different repository, install
the recovery workflow and script on the default branch at their original
paths and adapt both workflow names and the script's path allowlist.
The listener never executes the candidate commit. It can request up to two
reruns of failed jobs for confirmed hosted capacity failures. A failed gate
remains failed until the required checks actually pass.
