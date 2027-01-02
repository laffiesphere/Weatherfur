# Contributing to Weatherfur

Thanks for wanting to help. Weatherfur is a small volunteer project, so a
little coordination goes a long way.

## Ways to help

- **Talk to us** on [Discord](https://discord.gg/v3QyV8sGsu): questions, ideas, feedback, getting your
  event listed.
- **Report a bug**: [open an issue](https://github.com/laffiesphere/Weatherfur/issues/new/choose).
- **Tell us how the score feels.** If the index said "good" and you were
  melting in suit (or the other way round), that is exactly what tunes it.
  Use the *Score feedback* issue type.
- **Translate**: German and English exist; more languages are welcome! But please don't just shatt jibitee it;
  actually verify it.
- **Code**: see below.

## Before you write code

Open an issue first for anything bigger than a small fix, so we can agree on
the approach before you spend time on it. Look at [ROADMAP.md](ROADMAP.md) and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for what is planned and why. Each area
of the code has its own page in `docs/areas/`.

## Setting up

```bash
git clone https://github.com/laffiesphere/Weatherfur.git && cd Weatherfur
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m app                 # http://localhost:8000
tools/check.sh                # the tests, like CI
```

## Rules of the house

- **Backend**: Python 3.12, FastAPI (`app/`). **Frontend**: plain JavaScript,
  no build step, no framework (`static/`). Browser code must stay
  **ES2018** (no `?.` or `??`); a test checks it.
- **No third-party requests from the visitor's browser** (no Google Fonts, no
  trackers, no CDNs). Everything is served by the instance itself.
- **Credit every data source.** A new source needs its licence and its credit
  on the page and on `/attributions`.
- **Keep the index honest.** A change to how the score is computed needs a
  reason and a test. The full-suit index is guarded by tests.
- Keep pull requests small and focused, with tests for what they change.
- Write user-facing text in plain words, in English and German if you can.

## Licence

By contributing you agree that your contribution is licensed under the
[MIT licence](LICENSE) of this project.
