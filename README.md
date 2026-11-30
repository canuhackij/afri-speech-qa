# AfriSpeech QA

AfriSpeech QA is a small command-line utility for checking speech transcription annotations before they enter a training or evaluation dataset. It validates JSONL structure, language tags, transcript text, speaker labels, and segment timestamps. It uses only Python's standard library and does not read or upload audio.

The included examples are synthetic, short, and intended only to demonstrate the schema. They are not recordings, a language corpus, or claims about model performance.

## Quick start

Requires Python 3.10 or later.

```bash
python afri_speech_qa.py sample_data/annotations.jsonl
```

Read from standard input:

```bash
cat annotations.jsonl | python afri_speech_qa.py - --json
```

The command returns exit code `0` when there are no errors, `1` when it finds annotation errors, and `2` when it cannot read the input. Warnings do not fail the audit.

## Input format

Each non-empty line is one audio annotation record:

```json
{"audio_id":"clip-001","language":"en-NG","duration_seconds":4.2,"segments":[{"start":0.12,"end":1.35,"text":"Sample words.","speaker_id":"speaker-1"}]}
```

`audio_id`, `language`, `duration_seconds`, and `segments` are required. Each segment requires `start`, `end`, and non-empty `text`; `speaker_id` is optional. Times are seconds from the start of the recording. Language tags use a compact BCP 47 style such as `en-NG`, `ha-NG`, `yo-NG`, or `ig-NG`.

## Checks

- Parses each non-empty line as a JSON object and reports invalid JSON with its line number.
- Requires a non-empty audio ID, a plausible language tag, positive finite duration, and a segment array.
- Checks finite timestamps, non-negative starts, positive segment duration, and segment bounds against audio duration.
- Flags empty transcript text, malformed speaker IDs, unsorted segments, large adjacent overlaps, and duplicate audio IDs.
- Produces readable terminal output or a stable JSON report for another data pipeline.

Small timestamp overlaps are common around turn boundaries. The default tolerance is `0.08` seconds and can be changed with `--overlap-tolerance`.

## Scope and limits

This tool checks structural consistency. It cannot determine whether a transcript is accurate, whether a language label is correct, or whether an annotation follows a project's transcription policy. Those checks require qualified human review and task-specific guidance. No model, audio codec, or network access is used.

This initial version was built with AI assistance. Review the implementation and adapt the checks to the annotation guidelines for any real dataset before relying on its results.

## License

MIT. See [LICENSE](LICENSE).

