# Cloudflare Workers AI: the models' confirmed contract, and a fallback

Worker B, research only, 27 Nov 2026 (revised after the coordinator's update the same day).

**Sources:**
- Cloudflare's docs, model schemas and pricing pages.
- The owner's Neuron Clairic lab on `main`: `docs/experiments/clairic-lab/` (`harness/cf_models.py`, `harness/smoke.py`, `harness/set_*.py`, `LOG.md`, `results/S4.md`). The lab made real calls, 20–22 Nov.

- **Live calls from this repo, 27 Nov 2026:** Clef-flash, Clef, and Clairic-flash, plus two calls in the spec's wrong shape. The owner made a new Workers AI token, which is kept in the git-ignored `.env`; I never printed it. Total spend is under 3,000 input tokens, inside the free allocation. There has been no deploy.

## Verdict

1. **Models:** all four exist. Clef-flash, Clef and Clairic-flash **answered live calls on 27 Nov**, and the owner's lab had already called Clairic. **The spec's payloads are rejected, as tested live:**
   - Clairic `"options"` returns HTTP 422 "unknown options".
   - Clef `"options"` returns HTTP 400.

   The fixes are `enum` for Clairic and `criteria` for Clef.
2. **System 1:** Clairic for the sell-indication intake, Clef-flash for the 30-buyer fan-out. The fallback is Claude Haiku 5.5 with structured outputs.

## 1. Request and response contract

**Endpoint:** `POST https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/run/@cf/cloudflare/<model>` with `Authorization: Bearer {CLOUDFLARE_API_TOKEN}`.

- **Model selector:** the body repeats a short `model` value: `clairic`, `clairic-flash`, `clef` or `clef-flash` (lab: `cf_models.SELECTOR`; docs: [clef input schema](https://developers.cloudflare.com/ai/models/@cf/cloudflare/clef/schema-input.json)).
- **REST envelope:** all three live calls came back as `{result, success, errors, messages}`. On error, `success` is `false` and `errors[]` holds `{code, message}`. The binding returns the bare object. Keep the lab's `_unwrap`, which handles both.

### Live results, 27 Nov 2026

The test input was a synthetic SpaceX sell indication and buyer.

| Model | HTTP / latency | What came back |
|---|---|---|
| Clef-flash | 200, 1.4 s | `price_fit` → `in_range` (p 0.41; confidence 0.09). `readiness` score 2.68 (p 0.76 on "active mandate"). `issuer_interest` noul 0.93. 478 input tokens, 0 output |
| Clef | 200, 0.6 s | `in_range` (p 0.88; confidence 0.72). Score 2.87. Noul 0.98. 478 input tokens |
| Clairic-flash, spec §4.2 intake fields with `enum` | 200, 9.5 s | All 7 fields correct: SpaceX, 112, 13500, common, true, 250000, 2026-12-15. **Spans on `text`, `number` and `enum` fields:** `pps` → `"$112"`, `quantity` → `"13,500"`. Booleans had `span: null`. `usage`: 70 state tokens, 975 schema tokens, 1,465 input, 28 output, **7 passes**. `model: "clairic-flash"` |
| Clairic-flash with the spec's `"options"` | **422** | `field share_type: unknown options ['options']` (code 3030) |
| Clef-flash with `"options"` | **400** | code 5006 "Bad input" |

**What the live calls showed:**

- **Use Clef, not Clef-flash, on price.** Clef-flash was unsure on `price_fit` (confidence 0.09), while Clef was clear (0.72). Clef-flash costs 6× less, so route its low-confidence answers to Clef or to the confidence gate.
- **`p_null` is high on obvious text.** Clairic gave `issuer` a `p_null` of 0.38 even though "SpaceX" is in the text, so don't gate text fields on `p_null` alone.
- **Clairic `usage` includes `output_tokens` (28)**, which are not billed.

| | Clairic / Clairic-flash | Clef / Clef-flash |
|---|---|---|
| Confirmed by | **Live calls** (lab + 27 Nov) and [docs](https://developers.cloudflare.com/ai/models/%40cf/cloudflare/clairic/) | **Live calls** (27 Nov) and [docs](https://developers.cloudflare.com/ai/models/%40cf/cloudflare/clef-flash/) |
| Request | `{model, state: str, fields: {name: {type, instructions?, …}}, reference_date?, options?: {return_state_text}}` | `{model, state: str or JSON object, questions: {id: {type, instructions, criteria}}}`, 1–64 questions |
| Typed parts | `enum` fields take `"enum": [...]` (lab `set_said_pieces.py`); also `text`, `number`, `date`, `duration`, `boolean`, `list` with `items`, and `object` with `properties` | `noul` (`criteria: {true, false}` optional); `choice`: `criteria` maps option → description (2–255 options); `score`: `criteria` is an array of 2–10 levels, lowest first |
| Response | `answers.<f>.{value, p_null, confidence, span, guess}`; lists carry `spans`, `confidences`, `property_spans`; also `truncated`, `state_text`, `usage.{input_tokens, passes}` | `noul` → `{noul: P(yes)}`; `choice` → `{choice, probabilities, confidence}`; `score` → `{score, legend, probabilities, confidence}`; `usage.{input_tokens, output_tokens}` |
| Context / price | 65,536 tokens; $0.10/M (Clairic goes to $0.24 on 1 Dec) | Clef-flash 24,576 tokens, $0.038/M; Clef 65,536 tokens, $0.24/M ([pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)) |

**What the lab measured:**

- **Spans are real.** On all 454 grader hits, `value == state[span]` (`results/S4.md`).
- **A null is not a reliable "absent".** Clairic gave a span for 62% of points the grader marked missing, and `p_null` overlaps between groups. Gate on `value` *and* `p_null`, and keep the deterministic gate as the judge.
- **Confidence did separate errors** on dates: 12 of 16 answers under 0.5 were wrong (`LOG.md` S2).
- **Clairic reads well but calculates badly.** Have it read `pps` and `quantity`, and do the arithmetic in Python. The spec's rule holds, but its source was not Cloudflare "engineering notes".
- **Cost is mostly schema plus passes.** A 37-token message cost 2,176 input tokens on 27B and 7,070 on Flash (9 passes). Flash was *not* cheaper per call, so use few `text` fields.
- **Long inputs can fail:** HTTP 408 and 57 s per syllabus. The lab's timeout is 90 s.
- **The free daily allocation** resets at 00:00 UTC.

**Where spec §4.2 differs:**

| # | Spec §4.2 | Correct |
|---|---|---|
| 1 | Clairic enum `"options": [...]` | `"enum": [...]` (unknown keys are rejected) |
| 2 | Clef choice `"options": [...]` | `"criteria": {"direct_ok": "…", …}` |
| 3 | Clef score levels inside `instructions` | `"criteria": ["paused", "dormant", "passive", "active", "urgent"]` |
| 4 | `p(true) > 0.25` | `answers.x.noul > 0.25`; `noul` has no `confidence` |
| 5 | Reads `["result"]["answers"]` | Correct over REST (seen live). Also check `success` |
| 6 | "Calibrated probabilities" | "Model probabilities". Cloudflare trains *for* calibration ([Clef post](https://blog.cloudflare.com/clef-decision-models/)) but publishes no metric. Measure it on the eval |
| 7 | Spans on text fields | Live calls returned spans on `text`, `number` and `enum` fields. Booleans returned `null` and dates returned no span |
| 8 | Billed on input tokens only | True, but each `text` field re-bills the whole `state` (`usage.passes`) |
| 9 | Workers AI is "Clarity's actual deployment platform" | **NOT FOUND.** The repo's notes say only "Deploys use Cloudflare" |
| 10 | Clef-flash fan-out "~1–2 s" | One live REST call took 1.4 s end to end (Clef took 0.6 s), so 30 calls at 10 at a time is roughly 3–5 s. Measure it in the app |

## 2. Fallback for System 1

The fallback is **Claude Haiku 5.5** (`claude-haiku-5-5`, $0.10/M in, $0.50/M out, [pricing](https://platform.claude.com/docs/en/about-claude/pricing)) with [structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs). It loses `p_null`, per-option probabilities and spans. The cheap replacements:

- **Spans:** ask for verbatim quotes and find their offsets in code (Neuron's `highlights.locate_spans` does exactly this).
- **Confidence:** run twice and measure agreement, and label it "agreement", never "probability".

The other route is Workers AI [JSON Mode](https://developers.cloudflare.com/workers-ai/features/json-mode/) on Llama 3.1 8B or 3.3 70B. Its logprob request parameter is unconfirmed, so it adds nothing over Haiku.

## Unconfirmed

- Calibration (one live example: Clef-flash's confidence was low exactly where Clef disagreed in strength).
- The 300-per-minute limit for these models.
- Whether the Agent SDK runs in Cloudflare Containers.
- Static export with `cacheComponents`.
