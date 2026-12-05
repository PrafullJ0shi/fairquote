# Testnet contribution track

The rules give $255 for the most valuable bug report or testnet analysis, sent as a GitHub
issue in `FairVenue/fairvenue-agent-kit` whose title starts with `[Hackathon bug]` or
`[Hackathon analysis]`, before 12 December 2026, 23:59 UTC. Security-sensitive findings go
privately to security@fairvenue.xyz instead.

Everything below is reproducible from this repository:

```bash
fairquote record --out market.jsonl --every 10    # leave it running
fairquote analyze market.jsonl
```

## Draft 1: `[Hackathon analysis] The resting BTCUSDC book trails the mark by seconds; levels sit up to 45 bps through it`

**What I measured.** Public `POST /api/v1/info {"type":"native_market"}` snapshots every 10 s
(numbers below from the first sample; the issue will carry the full recording window).

| Measure | Value |
| --- | --- |
| Median best bid/ask spread | 9.3 bps |
| Book mid minus mark, 10th / 50th / 90th percentile | −22.4 / 0.2 / +18.2 bps |
| Largest gap between book mid and mark | 45.3 bps |
| Snapshots with a resting level more than 12 bps through the mark | 12 of 42 |
| Mark move per 10 s, standard deviation | 16.6 bps |
| Correlation, mark move then next book move | 0.52 |
| Correlation, book move then next mark move | 0.15 |
| Distinct last-trade ids over the window | 1 (no trades) |

**Why it matters for the hackathon.** Because the book trails the mark, a bot can take resting
levels that are already through the mark and book an immediate mark-to-market gain. During the
scoring days that rewards latency against the operator's own quotes rather than strategy, and the
top-taker-volume prize could go to whoever polls fastest.

**Suggestion.** Re-centre the operator quotes on each mark update (or widen them while the mark
is moving), or publish the quoting rule so every entrant has the same information.

## Bugs found during live testing

Add each one here with: exact SDK version and commit, the call, what was expected, what
happened, and the journal line (journals hold no keys or signatures).
