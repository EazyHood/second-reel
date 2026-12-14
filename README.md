# Second Reel

A midnight cinema agent with two ways to pick the next film. The cinema, programme and visitors are fictional. The model calls and Sentry captures are real.

[Open the box office](https://eazyhood.github.io/second-reel/) · [Watch the 48-second film](https://eazyhood.github.io/second-reel/run.mp4) · [Compare two traces](https://eazyhood.github.io/second-reel/#traces)

Start with the island mystery. The first policy has two suggestions and uses both on films the visitor cannot attend. The second checks all the connections, chooses among the four options left and checks the winner again. The original version gives up after two failed attempts. The revised version can also say that no option exists.

## Three quick checks

1. **Compare both runs.** Open the tag scores on a model call. Each number is a raw next-token logit. The first maximum wins. These values describe only the current prompt and shortlist.
2. **Try the one-minute test.** A 01:31 bus leaves just enough time for a single film. Change it to 01:30. There should be no recommendation and no model call in the second policy.
3. **See a wrong first choice.** With every screening available, a request for a radio mystery still gets a jazz documentary. Both pass the timetable check.

The page needs no account or network service after its files have loaded. It does not send telemetry. There is no ticket purchase. To serve it locally, run `python -m http.server 8080 --bind 127.0.0.1 --directory docs` from this folder and open [localhost](http://127.0.0.1:8080/).

## Quick reproduction without weights

Use Python 3.12 in an empty virtual environment. Node 22 or newer runs the independent browser checks, with no npm dependencies.

```sh
python -m pip install sentry-sdk==3.1.0
python -m unittest -v
python -m projector.audit
node --test test_web.mjs
```

The audit uses the real SDK with a recording transport. It replays the 96 cases and validates 460 spans in memory. A fresh span ID and time on every run are expected. It checks attributes, parentage, stops, choices, token counts and aggregates against the published records. The JavaScript tests check the same 96 executions and every cyclic shortlist. They also test the two policies on 44,928 custom visits, including equality at the door and the bus stop.

## Generate new scores with Qwen

The pinned model is [Qwen/Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca), Apache 2.0. The weights are outside the repo. Allow about 1.5 GB for them, plus the Python environment.

```sh
python -m pip install -r requirements.txt
hf download Qwen/Qwen3-0.6B --revision c1899de289a04d12100db370d81485cdf75e47ca --include config.json generation_config.json tokenizer_config.json tokenizer.json model.safetensors --local-dir weights
python -m projector.run weights --case quiet-island
python -m projector.run weights --quiet --output main.json
python -m projector.run weights --alternate --quiet --output rephrased.json
python -m projector.fold weights main.json --output scores.json
```

Use new output filenames for a rerun. The CLI loads local safetensors, refuses custom model code, and uses BF16 with CUDA or float32 on CPU. For CUDA, use the appropriate [PyTorch installation](https://pytorch.org/get-started/locally/) for 2.9.1. The published benchmark used CUDA, SDPA and BF16. Precision, device and other processes can change choices and timing. `fold` checks every decision against the supplied run before writing a table. Keep it in a separate file if you want to preserve the published reference.

### Optional tracing to your own Sentry project

Set the environment variable `SENTRY_DSN` locally through your secret manager, then add `--send` to a run. Without that switch even an existing DSN in the environment does not enable sending. Only use the synthetic cases. Do not paste any credentials into code, a public article or a bug report.

```sh
python -m projector.run weights --case quiet-island --send
```

Find the two `invoke_agent Second Reel` roots in Sentry's Traces view under environment `festival-fixtures`. Match on `reel.case`, then compare `reel.policy`. Each CLI invocation of the agent gets its own propagation context and a fresh trace. Instrumented operations are `invoke_agent`, `chat` and `execute_tool`. Messages, default integrations, automatic sessions and error events are disabled. An allowlist in [telemetry.py](projector/telemetry.py) filters span attributes. The public capture uses only trace prefixes in the data table and screenshots of synthetic spans. It needs no access to a private Sentry workspace.

## The experiment

[programme](projector/program.py) · [agent](projector/agent.py) · [model](projector/model.py) · [recording](docs/data/festival.json) · [browser policy](docs/matinee.js)

Eight routes crossed with six fixed requests gave 48 visitors. Each had the same order for both policies, rotated between cases. Propose first ranks films, rejects an impossible pick and tries once more. Check first filters the list before ranking. Each uses a single constrained token per call. The model sees a request and editorial tags. It cannot issue a ticket or override access requirements. With zero or one film the policy needs no ranking. All times use one fixed offset and an explicit date. The step-free walk applies to the trip to the next room, and the exit-to-bus duration is accessible in every fixture.

| Feasible options | Visits | Propose first calls | Check first calls | Propose first tokens | Check first tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| None | 6 | 12 | 0 | 576 | 0 |
| One | 18 | 33 | 0 | 1,585 | 0 |
| More than one | 24 | 32 | 24 | 1,560 | 1,092 |

| Across all 48 | Propose first | Check first |
| --- | ---: | ---: |
| Tickets on viable visits | 24 of 42 | 42 of 42 |
| Failed final checks | 53 | 0 |
| Intended film when available | 19 of 20 | 19 of 20 |
| Input / output tokens | 3,644 / 77 | 1,068 / 24 |
| Median wall time | 243.488 ms | 54.300 ms |
| 95th percentile | 383.046 ms | 205.399 ms |
| Inference provider charge | $0 | $0 |

Each timed run includes local tracing overhead. Three warm-up calls precede the benchmark, policy order alternates, the timer is a monotonic clock around the full run and p95 uses nearest rank. These figures come from a single warm run under normal laptop load. Sentry's measured spans start slightly later and end slightly earlier. The two very short tools can share a display timestamp. The code reads the programme first, even if the viewer renders their labels in another order.

The second policy's reachability is guaranteed by construction. It uses the same eligibility test twice. The intended film is the corresponding fixture film for each request in [programme order](projector/program.py). These are hand-labelled tests. There is no evidence of viewer satisfaction. With six different phrasings held back during prompt design, the first and second variants picked the intended film in 16 and 17 of 20 eligible cases respectively. The two ticket totals were 28 and 42. That separate run stayed offline.

### How the web demo works

Every request can be paired with each cyclic ordering of each subset of at least two films. With six films that is 186 distinct lists. [fold.py](projector/fold.py) stores the input length and raw tag logits for all 1,116 combinations, including lists the default routes never use. The timing and access rules execute in JavaScript, including on schedules you edit. Ranking uses the saved logits and the same maximum and tie rule as Python. Each of the 101 original calls was checked. Custom runs carry no measured latency or trace identifier. The packaged data is under 125 KB before compression.

### Credits

Built by EazyHood with OpenAI Codex assistance for the Sentry Agent Tracing Challenge. The fictional programme, poster series, original music and demonstration are part of this project. Screenshots show Sentry's interface. Third-party names and marks belong to their respective owners. The local Archivo, Barlow Condensed, DM Serif Display and IBM Plex Mono web fonts are distributed with their [font licenses](docs/fonts/). No model weights or visitor data are included.
