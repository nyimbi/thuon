# gh-wzhang35-task-trace-readme

- title: task-trace README (local task-scoped Codex capture)
- publisher: wzhang35
- url: https://github.com/wzhang35/task-trace
- raw_sha256: c5afa644464322214820eca361a4211d356bf31966dac1b02988f12eb2daa6cc

## Passage 1
- locator: "Quick start: a two-turn synthetic study"

> ```sh python3 task_trace.py attach \ --workspace /tmp/task-trace-demo/workspace \ /tmp/task-trace-demo/protocol.txt --label "Protocol supplied before turn 2" cp /tmp/task-trace-demo/protocol.txt /tmp/task-trace-demo/workspace/protocol.txt python3 task_trace.py run \ --workspace /tmp/task-trace-demo/workspace \ --resume SESSION_ID_FROM_FIRST_RUN \ --prompt-file /tmp/task-trace-demo/turn2.txt python3 task_trace.py finish --workspace /tmp/task-trace-demo/workspace python3 task_trace.py check --workspace /tmp/task-trace-demo/workspace ```

## Passage 2
- locator: "Quick start: a two-turn synthetic study"

> ```sh python3 examples/make_demo.py /tmp/task-trace-demo python3 task_trace.py start \ --workspace /tmp/task-trace-demo/workspace \ --store /tmp/task-trace-demo/archive \ --title "Synthetic study: aggregation and standardization" python3 task_trace.py run \ --workspace /tmp/task-trace-demo/workspace \ --prompt-file /tmp/task-trace-demo/turn1.txt ```

## Claim

task-trace is a local collector binding a Codex task workspace to a private archive of questions, tool records, file versions and coverage gaps.

## Stop

Covers only what the passages above state; pricing, maintenance cadence and completeness beyond the quoted text are not established by this source.
