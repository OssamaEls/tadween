# Costs and hardware

Measured in November and December 2026. Prices change: check before you rely on them.

## Cloud model (writes the text)

| | Price | Note |
|---|---|---|
| Gemini Hydrogen, batch (used here) | about **$0.25 per hour of audio** | 56 audios, 27.7 hours, $7.01 |
| Gemini Hydrogen, direct | about double | `method = "single"` |
| Qwen 3.8 Omni Flash, direct | about $0.02 to $0.05 per hour of audio | lower quality |

At our recent rate (about 64 hours of audio a month), Gemini batch costs about **$16 a month**.

The free Gemini key did not work for this service. On 2026-12-01 it refused batch jobs, and 7 of 7 direct calls failed with "high demand".

## Local model (supplies the time marks)

There is **one**: Cohere Transcribe Arabic 07-2026 (2 billion parameters, Apache 2.0 licence, 4.1 GB download).

It is optional. Without it, lessons are still posted, but without time marks.

Measured on a Ryzen AI Max+ 395 (32 threads), on one 9-minute audio:

| | Time per hour of audio | Memory used |
|---|---|---|
| Its built-in GPU | about 45 seconds | 5.6 GB GPU memory, plus 5.2 GB RAM |
| CPU only | about 1 min 45 s | 6.1 GB RAM |

**Suggested minimum (our estimate):**

- **GPU:** 8 GB of memory, NVIDIA or AMD. If it runs out, lower `speech.batch`.
- **CPU only:** 16 GB of RAM. An older CPU will be slower. Even 20 times slower, it would take about 35 minutes per hour of audio.

## If your computer is too weak

1. **Turn the local model off.** Free, but no time marks.
2. **Run everything on a rented CPU server with 16 GB of RAM.** Simplest, because the service needs a computer that is always on anyway.
3. **Rent a GPU by the second.** The code does not include this: you would add a remote call in `asr_worker` in `scripts/watch.py`.

Option 3, estimated for 64 hours of audio (about 130 audios) a month. We have not run the model on these cards, so we assume they are 1 to 5 times slower than our GPU, plus one minute of billed start-up per audio.

| Card on Modal | Price per hour | Estimate per month |
|---|---|---|
| T4 | $0.59 | $2 to $4 |
| L4 | $0.80 | $2 to $5 |
| A10 | $1.10 | $3 to $7 |

[Modal's pages](https://modal.com/pricing) disagreed slightly. These are the higher prices. CPU and RAM are billed on top.

Cohere also rents its own hosting. [One outside article](https://ecorpit.com/cohere-transcribe-no-per-minute-price-model-vault-hour-instance-2026/) reports $3.75 per hour per server. We did not confirm it, and it would be far too expensive for a server left on all month.
