# Spec: A privacy tick on "Add your event"

- Status: draft
- Date: 2026-12-29

## Goal

A con reads in two sentences what happens to its data. It agrees with a tick
before it sends the form. We can show later that it agreed, and when.

## What changes

```mermaid
flowchart LR
    subgraph Before
      A[Fill in the form] --> B[Send]
    end
    subgraph After
      C[Fill in the form] --> D[Read the notice,<br/>set the tick] --> E[Send] --> F[We save the time<br/>of the tick]
    end
```

- The form has a last part, "Your data": the notice and a tick, "I agree".
- The tick starts empty.
- When the tick is empty, the form does not send. It says so at the tick.
- When a request arrives without the tick, the server refuses it.
- The server saves the time as `agreed_at` with the request.

## What does not change

- The tick "Keep my email for news about my event" stays optional and separate.
- Requests from before have no `agreed_at`. They stay valid.
- A change to an event does not ask again.
- The page behind `/privacy` is not part of this work.

## Questions for the maintainer

| Question | My proposal | Answer |
|---|---|---|
| Can we use the text from the Furvaria form? | No. It says "stored on our mail server" and "not passed to any other third parties". Our requests are in our database, and other services send our emails and run the site. The new text says that. | |

## How we know that it works

- `tests/test_applications.py`: refused without the tick, saved with the time.
- `/add-event` on a computer and a phone, English and German, light and dark.

## Pull requests

1. This spec and the tick, in one pull request, because it is small.
