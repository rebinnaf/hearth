# hearth — instructions for Claude

Start every session by reading `markdowns/status.md` top to bottom (then `markdowns/reference/environment.md` for instance restore). STATUS says where we are and exactly what's next; update it before ending a session. The full doc map is `markdowns/README.md`. Repo conventions (event-manager randomization, config dataclasses, tmux + terminate discipline) are in STATUS's "Conventions" section and `CONTRIBUTING.md`.

## Cloud instance utilization — never waste a running instance

The GPU instance bills by the hour (~$0.75/h) whether it works or idles. When an instance is up:

1. **Finishing the current milestone does NOT mean the instance work is done.** Check the active plan docs (`markdowns/milestones/dataset-generation/`, STATUS "Next") for the next milestone. If it — or any prerequisite of it that exists to be built (a classifier, a config, a script) — can be advanced now, build the prerequisite and keep the instance busy rather than leaving it idle. Dataset generation, gauntlet runs, audits of NFS datasets, and batch regeneration are all standing candidates for spare instance time.
2. **Interleave**: instance-bound jobs (recording, conversion, gates) should run in the background while local prerequisite work happens in parallel — never serialize Mac work while the GPU sits idle, and never let the GPU sit idle while only Mac work remains if a plan item needs the GPU.
3. **When genuinely nothing planned remains that needs the GPU**: run the pre-terminate checklist (kill tmux/processes, re-rsync `~/.cache/ov`, `~/.cache/nvidia`, `~/.nv` to `/lambda/nfs/hearth/instance-state/`, archive session logs there) and then TERMINATE — via the Lambda API if a key is available (check `~/.config/lambda/api_key`), otherwise flag the user loudly and immediately, stating the idle cost per hour.
4. Note instance time and spend in the active task's report at session end.
