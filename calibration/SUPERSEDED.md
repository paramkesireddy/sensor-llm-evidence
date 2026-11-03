# Superseded calibration set

`sample_50.jsonl`, `worksheet.md` and `answers_TEMPLATE.txt` (commit e94d63c; HAR-3cls
Mistral-7B only) are SUPERSEDED by the 60-reply set stratified across both Mistral-7B
confirmatory runs (HAR-3cls + HAR-2cls): `sample_60.jsonl`, `worksheet_60.md`,
`answers_TEMPLATE_60.txt`. Reason: 9–28% first-vs-parsed divergence in HAR-2cls made a
3-cls-only sample unrepresentative. No labels had been recorded on the 50-set when it was
superseded, so nothing carries over. The 50-set files are kept unmodified, except a
one-line banner at the top of `worksheet.md`; do not label them.
