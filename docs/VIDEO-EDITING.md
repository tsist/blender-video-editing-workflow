# Video editing distribution

Use Python 3.12+ and Blender 5.3.0 for this release. Batch editing uses the public blenderctl v0.64.0 and production package `1.0.0` on Windows Blender 5.3.0. See [batch editing](BATCH-EDITING.md) and [validation](VALIDATION.md). The source and extension packages contain code and documentation.

Set `BLENDERCTL_ROOT` to this source checkout when installing a skill or template archive separately. `BLENDERCTL_PYTHON` selects the Python used by `blenderctl.ps1`; `--blender` selects Blender; `BLENDER_PATH` below is only a shell variable passed explicitly. A template compiler checks the full runtime identity, not just the CLI version string.

```powershell
$env:BLENDERCTL_ROOT = (Get-Location).Path
python -B tools/blenderctl/cli.py --version
python -B tools/blenderctl/cli.py video describe
python -B templates/video/cli.py list
python -B templates/video/cli.py schema --kind input
```

The source ZIP is self-contained at the source level: retain the `tools` hierarchy and the schemas. Other workflow adapters need their bundled support modules even if only video is used. Use `scripts/build_release.py` to make this distribution; the generic `project.package` command packages project candidates and is not this workflow release builder.

## Small reproducible example

Run from the source root with a real executable path. The example creates an empty new source and eight 160×90 SDR color frames; no fonts, sound or downloads. Use new output locations and keep the jobs with the candidate.

```powershell
$env:BLENDER_PATH = (Get-Command blender.exe).Source
$exampleDir = [System.IO.Path]::GetFullPath('../video-example-output')
& $env:BLENDER_PATH --background --factory-startup --disable-autoexec --threads 1 --python examples/create_fixture.py -- ../video-example-output/seed.blend
python -B examples/make_input.py --source ../video-example-output/seed.blend --output ../video-example-output/input.json
$inputSha = (Get-FileHash -LiteralPath ../video-example-output/input.json -Algorithm SHA256).Hash.ToLowerInvariant()
python -B templates/video/cli.py compile --template cg-clean --input (Join-Path $exampleDir 'input.json') --expected-input-sha $inputSha --output-dir (Join-Path $exampleDir 'compiled')
python -B tools/blenderctl/cli.py --blender $env:BLENDER_PATH --jobs-dir ../video-example-output/jobs --timeout 120 --compact request ../video-example-output/compiled/request.json
```

Check native exit code, JSON `ok`, job terminal state, report and output bytes. Cold inspection is a separate `video.inspect` request bound to the candidate SHA, complete resources, workflow ID and Scene. `tests/video_smoke.py --blender EXE --output NEW_SHORT_PATH` automates this example plus all-frame pixel checking with an already installed Pillow library.

## Blender extension

Download `video_editing_workflow_addon-0.2.0.zip`, install through Blender's **Install from Disk**, and enable Video Editing Workflow. The installation provides an inspection and editing panel in the Sequencer. The CLI loads the source package pinned to each request.

## Agent skill

Copy `skills/blender-video-editing` (or that folder from the skill ZIP) to your agent's skill directory. Keep all references and scripts together. Set `BLENDERCTL_ROOT` to the matching source root before using its helpers. The standalone skill ZIP does not bundle the full CLI. The skill plans editing, selects candidates, executes within an approved plan, and asks for artistic review of outputs. It does not submit to video-generation services.

## Templates

See [template library](../templates/video/README.md). Four presets support whitebox boards, AI final cuts, CG presentation and readable subtitles; JSON custom presets and explicit batch compilation (1–16 members) are included. The template library supports SEQUENCE/SDR/hard cuts only. Compile produces ordinary `video.run` requests and receipts; it does not run Blender. Consume only completed receipts with no FAILED marker. A valid compile is not proof of media decoding, source dependency closure or artistic quality. Use an explicit licensed font for every text strip; exported SRT includes titles and shot labels.

## Protection and boundaries

Inputs are saved disk snapshots. Work on new candidates, preserve manual/locked/unknown strips, and keep both versions on conflict. Source/resource SHA checks do not observe unsaved GUI state. Do not clear caches or dependencies still referenced by delivered candidates.

Base video workflow supports bounded retiming/freeze/replacement, candidates, original-speed dialogue/music/SFX, volume/fades, subtitle/title editing, basic transforms/color and explicit outputs. Complex effects belong to the compositing workflow. HLG, arbitrary imported VSE continuation, audio time-stretch, nonzero pan and HDR display viewing are not supported. Technical PQ/10-bit paths have limited prior evidence; 4K HDR and long combined loads are not qualified. This template library deliberately rejects HDR. Complex performance and real long-form production remain future validation goals.

The compiler refuses output/custom-library locations inside the protected source root. Place project outputs in a sibling or other explicitly selected external directory. For MP4 or media preparation, identify FFmpeg and FFprobe by their executable paths and SHA-256. Some legacy native report fields still show `addon_version: 0.1-dev`. The shipped `blender_manifest.toml` records the addon version.

### Linux: edit a trusted local movie through a PNG sequence

Use Blender 5.3.0, the Python CLI from this checkout, and an explicit job directory. No PowerShell is required. The supported Linux path is COLOR and PNG IMAGE create, COLOR color updates, IMAGE duration changes, and cold inspection. Use trusted source projects, private working copies and a local filesystem with read leases and inotify. Blender is not an isolation sandbox for untrusted projects.

1. Copy trusted, installed Linux `ffmpeg` and `ffprobe` executables to a private directory on the same supported filesystem. Leave the system installation untouched. Their usual compatible dynamic libraries must already be present. Bind each tool to its absolute path and SHA-256 in an individual descriptor JSON with `file` and `expected_sha256`. Do the same for the input movie.
2. Prepare `media.json` with `clip_id`, the movie `source` descriptor, `fps` as a rational pair (for example `[24,1]`), `color_policy: "SDR_SRGB_ASSERT"` and `audio: "NONE"`. Only local MP4/MOV and silent image-sequence preparation are qualified. Specify a new output directory:
   ```sh
   python3 -B skills/blender-video-editing/scripts/prepare_media.py \
     --source-manifest /absolute/media.json --ffmpeg /absolute/ffmpeg.json \
     --ffprobe /absolute/ffprobe.json --output-dir /private/new-conform
   ```
3. Only consume a passed `media-manifest.json`. Use its `clip_templates` IMAGE entry in the `video.run` create manifest and its `timeline_resources` as the request resources. Keep those PNGs at their declared paths. Do not use the conversion provenance (`resources` in the media manifest) as VSE dependencies. For an existing IMAGE candidate, pass the same resources to a patch or `video.inspect`. To trim, use `{"op":"update","id":"shot","changes":{"duration":7}}`, substituting your clip ID and frame count.
   ```sh
   python3 -B tools/blenderctl/cli.py --blender /absolute/blender \
     --jobs-dir /private/jobs request /absolute/request.json
   ```

The host rejects undeclared, changed, non-PNG or unused media; holds the source and resource leases; and publishes only after independent candidate readback. Missing leases fail closed. Native MOVIE/audio, production batch, render/export, resume, OCIO overrides, budgets, ripple, OTIO, and interactive use remain outside this Linux CLI route.

Replay the real synthetic H.264 movie / 12 PNGs / 10-to-7 frame trim on Linux:
```sh
python3 -B tests/linux_video_image.py --blender /absolute/blender \
  --ffmpeg /absolute/ffmpeg --ffprobe /absolute/ffprobe --output /new/private/png-proof
python3 -B tests/linux_video_color.py --blender /absolute/blender --output /new/private/color-proof
```
